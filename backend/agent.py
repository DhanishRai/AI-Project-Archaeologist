"""Two-agent LangGraph workflow for repository investigation and improvement planning."""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Annotated, Any, Callable, Dict, List, Optional, TypedDict

from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import tool
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages

from backend.config import GEMINI_API_KEY, GEMINI_MODEL, MAX_TOOL_CALLS
from backend.improvement_agent import (
    build_agent2_context_message,
    build_fallback_report,
    run_improvement_agent_turn,
    synthesize_final_report,
)
from backend.prompts import AGENT1_INVESTIGATION_SYSTEM_PROMPT, AGENT1_SUMMARY_PROMPT, AGENT2_IMPROVEMENT_SYSTEM_PROMPT
from backend.schemas import (
    Agent1Findings,
    EvidenceReference,
    InvestigationReport,
    RepositoryMetadata,
    ToolExecutionRecord,
    ToolResult,
)
from backend.tools import (
    analyze_dependencies,
    analyze_git_history,
    check_python_syntax,
    read_repository_file,
    scan_repository,
    search_code,
)

ALLOWED_TOOL_NAMES = frozenset({
    "repository_scanner",
    "file_reader",
    "code_search",
    "git_analyzer",
    "dependency_analyzer",
    "syntax_checker",
})

MAX_TOOL_RESULT_CHARS = 12_000
DEFAULT_MAX_VERIFICATION_CALLS = 3
MAX_CONCURRENT_INVESTIGATIONS = 2
_INVESTIGATION_SEMAPHORE = threading.BoundedSemaphore(MAX_CONCURRENT_INVESTIGATIONS)

_STAGE_BY_TOOL: Dict[str, str] = {
    "repository_scanner": "Understanding project structure",
    "file_reader": "Investigating source files",
    "code_search": "Identifying issues and weaknesses",
    "git_analyzer": "Examining development history",
    "dependency_analyzer": "Examining technologies and dependencies",
    "syntax_checker": "Identifying issues and weaknesses",
}


class AgentState(TypedDict):
    """Shared investigation state across Agent 1 (Investigator) and Agent 2 (Improver)."""

    repository_metadata: Dict[str, Any]
    detected_technologies: List[str]
    repository_structure: Dict[str, Any]
    git_history: Dict[str, Any]
    dependency_info: Dict[str, Any]
    syntax_info: Dict[str, Any]
    agent1_findings: Optional[Agent1Findings]
    messages: Annotated[List[BaseMessage], add_messages]
    improvement_messages: Annotated[List[BaseMessage], add_messages]
    collected_evidence: List[EvidenceReference]
    tool_cache: Dict[str, str]
    tool_execution_history: List[ToolExecutionRecord]
    agent_activity: List[str]
    tool_call_count: int
    max_tool_calls: int
    verification_call_count: int
    max_verification_calls: int
    agent1_status: str
    agent2_status: str
    status: str
    errors: List[str]
    improvement_recommendations: List[str]
    final_report: Optional[InvestigationReport]


def _classify_api_error(exc: Exception) -> str:
    msg = str(exc)
    lower = msg.lower()
    if any(tok in lower for tok in ("404", "not_found", "not found", "no longer available", "not supported for generatecontent")):
        return (
            f"Configured Gemini model '{GEMINI_MODEL}' is unavailable or not found. "
            f"Update GEMINI_MODEL in .env to a supported model. Details: {msg}"
        )
    if any(tok in lower for tok in ("api_key", "api key", "permission", "unauthorized", "401", "403", "invalid argument")):
        return f"Gemini authentication or credential error: {msg}"
    if any(tok in lower for tok in ("429", "quota", "rate limit", "resourceexhausted")):
        return f"Gemini API rate limit or quota exceeded: {msg}"
    return f"Gemini API error: {msg}"


def _build_bound_tools(repo_root: Path) -> tuple[List[Any], Dict[str, Callable[..., ToolResult]]]:
    """Create workspace-bound tool definitions so neither agent can access other directories."""

    @tool
    def repository_scanner() -> str:
        """Scan repository directory structure, file counts, languages, frameworks, and key config files."""
        return scan_repository(repo_root).model_dump_json()

    @tool
    def file_reader(relative_path: str, start_line: int = 1, max_lines: int = 250) -> str:
        """Safely read a text file inside the repository by relative path, with line numbers and secret redaction."""
        return read_repository_file(
            repo_root,
            relative_path,
            start_line=start_line,
            max_lines=max_lines,
        ).model_dump_json()

    @tool
    def code_search(
        keywords: Optional[List[str]] = None,
        include_incomplete_indicators: bool = True,
        max_matches: int = 50,
    ) -> str:
        """Search source files for keywords and incomplete-code markers (TODO, FIXME, NotImplementedError, stubs)."""
        return search_code(
            repo_root,
            keywords=keywords,
            include_incomplete_indicators=include_incomplete_indicators,
            max_matches=max_matches,
        ).model_dump_json()

    @tool
    def git_analyzer(max_commits: int = 20) -> str:
        """Inspect Git commit history, dates, messages, frequently modified files, and chronological timeline."""
        return analyze_git_history(repo_root, max_commits=max_commits).model_dump_json()

    @tool
    def dependency_analyzer() -> str:
        """Inspect requirements.txt, pyproject.toml, and package.json for dependencies and manifest issues."""
        return analyze_dependencies(repo_root).model_dump_json()

    @tool
    def syntax_checker() -> str:
        """Statically parse Python source files using AST to detect confirmed syntax errors without executing code."""
        return check_python_syntax(repo_root).model_dump_json()

    tool_list = [
        repository_scanner,
        file_reader,
        code_search,
        git_analyzer,
        dependency_analyzer,
        syntax_checker,
    ]
    executors: Dict[str, Callable[..., ToolResult]] = {
        "repository_scanner": lambda **_kw: scan_repository(repo_root),
        "file_reader": lambda **kw: read_repository_file(repo_root, **kw),
        "code_search": lambda **kw: search_code(repo_root, **kw),
        "git_analyzer": lambda **kw: analyze_git_history(repo_root, **kw),
        "dependency_analyzer": lambda **_kw: analyze_dependencies(repo_root),
        "syntax_checker": lambda **_kw: check_python_syntax(repo_root),
    }
    return tool_list, executors


def _truncate_tool_payload(payload: str, limit: int = MAX_TOOL_RESULT_CHARS) -> str:
    if len(payload) <= limit:
        return payload
    return payload[:limit] + "\n... [tool output truncated to fit context limit]"


def _create_default_llm() -> ChatGoogleGenerativeAI:
    if not GEMINI_API_KEY:
        raise ValueError("GEMINI_API_KEY is not configured in the environment.")
    return ChatGoogleGenerativeAI(
        model=GEMINI_MODEL,
        google_api_key=GEMINI_API_KEY,
        temperature=0,
        max_retries=2,
    )


def _execute_requested_tools(
    *,
    requested_calls: List[Any],
    agent_label: str,
    tool_executors: Dict[str, Callable[..., ToolResult]],
    state: AgentState,
    emit: Callable[[Dict[str, Any]], None],
    is_verification: bool = False,
) -> Dict[str, Any]:
    """Execute allowlisted workspace-bound tools with per-investigation caching and limits."""
    new_messages: List[ToolMessage] = []
    new_evidence = list(state["collected_evidence"])
    new_history = list(state["tool_execution_history"])
    new_cache = dict(state["tool_cache"])
    new_activity = list(state["agent_activity"])
    repo_structure = dict(state["repository_structure"])
    git_history = dict(state["git_history"])
    dependency_info = dict(state["dependency_info"])
    syntax_info = dict(state["syntax_info"])
    detected_tech = list(state["detected_technologies"])
    call_count = state["tool_call_count"]
    verif_count = state["verification_call_count"]
    errors = list(state["errors"])
    status = state["status"]

    for call in requested_calls:
        if call_count >= state["max_tool_calls"]:
            status = "limit_reached"
            break
        if is_verification and verif_count >= state["max_verification_calls"]:
            break

        tool_name = str(call.get("name", ""))
        raw_args = call.get("args") or {}
        safe_args = dict(raw_args) if isinstance(raw_args, dict) else {}
        safe_args.pop("repo_path", None)
        tool_call_id = str(call.get("id") or f"call_{call_count + 1}")

        call_count += 1
        if is_verification:
            verif_count += 1

        if tool_name in _STAGE_BY_TOOL:
            emit({"event": "stage", "stage": _STAGE_BY_TOOL[tool_name], "agent": agent_label})

        emit({
            "event": "tool_start",
            "step": call_count,
            "agent": agent_label,
            "tool_name": tool_name,
            "arguments": safe_args,
        })

        if tool_name not in ALLOWED_TOOL_NAMES:
            blocked_msg = f"Tool '{tool_name}' is not in the allowed investigation tool allowlist."
            new_history.append(
                ToolExecutionRecord(
                    step=call_count,
                    agent=agent_label,
                    tool_name=tool_name,
                    arguments=safe_args,
                    status="blocked",
                    summary=blocked_msg,
                )
            )
            new_activity.append(f"[{agent_label}] Blocked disallowed tool `{tool_name}`.")
            new_messages.append(
                ToolMessage(
                    content=json.dumps({"tool_name": tool_name, "status": "error", "errors": [blocked_msg]}),
                    tool_call_id=tool_call_id,
                )
            )
            emit({
                "event": "tool_end",
                "step": call_count,
                "agent": agent_label,
                "tool_name": tool_name,
                "status": "blocked",
                "summary": blocked_msg,
            })
            continue

        cache_key = f"{tool_name}:{json.dumps(safe_args, sort_keys=True)}"
        if cache_key in new_cache:
            cached_payload = new_cache[cache_key]
            summary = "Returned cached tool result (skipped duplicate execution)."
            new_history.append(
                ToolExecutionRecord(
                    step=call_count,
                    agent=agent_label,
                    tool_name=tool_name,
                    arguments=safe_args,
                    status="cached",
                    summary=summary,
                )
            )
            new_activity.append(f"[{agent_label}] Reused cached `{tool_name}` result.")
            new_messages.append(ToolMessage(content=cached_payload, tool_call_id=tool_call_id))
            emit({
                "event": "tool_end",
                "step": call_count,
                "agent": agent_label,
                "tool_name": tool_name,
                "status": "cached",
                "summary": summary,
            })
            continue

        t_start = time.perf_counter()
        try:
            result = tool_executors[tool_name](**safe_args)
        except Exception as exc:
            result = ToolResult(
                tool_name=tool_name,
                status="error",
                errors=[f"Tool execution failed: {exc}"],
            )
        duration_ms = int((time.perf_counter() - t_start) * 1000)

        if tool_name == "repository_scanner" and result.status == "success":
            repo_structure = dict(result.findings)
            detected_tech = sorted(
                set(detected_tech)
                | set(result.findings.get("primary_languages", []))
                | set(result.findings.get("detected_frameworks", []))
            )
        elif tool_name == "dependency_analyzer" and result.status in {"success", "partial"}:
            dependency_info = dict(result.findings)
            detected_tech = sorted(
                set(detected_tech) | set(result.findings.get("framework_packages", []))
            )
        elif tool_name == "git_analyzer" and result.status in {"success", "partial"}:
            git_history = dict(result.findings)
        elif tool_name == "syntax_checker" and result.status == "success":
            syntax_info = dict(result.findings)

        for ev in result.evidence:
            new_evidence.append(EvidenceReference(source=ev.source, line=ev.line, detail=ev.detail))

        if result.errors:
            errors.extend(result.errors)

        payload = _truncate_tool_payload(result.model_dump_json())
        new_cache[cache_key] = payload
        summary = result.evidence[0].detail if result.evidence else f"Completed with status={result.status}"
        new_history.append(
            ToolExecutionRecord(
                step=call_count,
                agent=agent_label,
                tool_name=tool_name,
                arguments=safe_args,
                status=result.status,
                duration_ms=duration_ms,
                summary=summary,
            )
        )
        new_activity.append(f"[{agent_label}] `{tool_name}` -> {result.status} ({duration_ms} ms): {summary}")
        new_messages.append(ToolMessage(content=payload, tool_call_id=tool_call_id))
        emit({
            "event": "tool_end",
            "step": call_count,
            "agent": agent_label,
            "tool_name": tool_name,
            "status": result.status,
            "duration_ms": duration_ms,
            "summary": summary,
        })

    if call_count >= state["max_tool_calls"]:
        status = "limit_reached"

    return {
        "messages": new_messages if not is_verification else [],
        "improvement_messages": new_messages if is_verification else [],
        "collected_evidence": new_evidence,
        "tool_cache": new_cache,
        "tool_execution_history": new_history,
        "agent_activity": new_activity,
        "repository_structure": repo_structure,
        "git_history": git_history,
        "dependency_info": dependency_info,
        "syntax_info": syntax_info,
        "detected_technologies": detected_tech,
        "tool_call_count": call_count,
        "verification_call_count": verif_count,
        "status": status,
        "errors": errors,
    }


def investigate_repository(
    repository_context: RepositoryMetadata | Dict[str, Any] | str | Path,
    progress_callback: Optional[Callable[[Dict[str, Any]], None]] = None,
    *,
    llm: Optional[Any] = None,
    max_tool_calls: Optional[int] = None,
    max_verification_calls: int = DEFAULT_MAX_VERIFICATION_CALLS,
) -> InvestigationReport:
    """Run the two-agent LangGraph investigation and improvement workflow."""
    if isinstance(repository_context, RepositoryMetadata):
        repo_meta = repository_context.model_dump(mode="json")
        repo_root = Path(repository_context.local_path).resolve()
    elif isinstance(repository_context, dict):
        repo_meta = dict(repository_context)
        repo_root = Path(str(repo_meta.get("local_path", ""))).resolve()
    else:
        repo_root = Path(repository_context).resolve()
        repo_meta = {"name": repo_root.name, "local_path": str(repo_root)}

    effective_max_calls = max_tool_calls if max_tool_calls is not None else MAX_TOOL_CALLS
    if effective_max_calls < 1:
        effective_max_calls = 1

    def _emit(event: Dict[str, Any]) -> None:
        if progress_callback is not None:
            try:
                progress_callback(event)
            except Exception:
                pass

    if not repo_root.exists() or not repo_root.is_dir():
        return build_fallback_report(
            repo_meta=repo_meta,
            collected_evidence=[],
            tool_history=[],
            tool_call_count=0,
            errors=[f"Repository workspace does not exist: {repo_root}"],
            reason="Repository workspace directory is missing or inaccessible.",
        )

    try:
        active_llm = llm if llm is not None else _create_default_llm()
    except Exception as exc:
        err_msg = _classify_api_error(exc)
        return build_fallback_report(
            repo_meta=repo_meta,
            collected_evidence=[],
            tool_history=[],
            tool_call_count=0,
            errors=[err_msg],
            reason=err_msg,
        )

    bound_tools, tool_executors = _build_bound_tools(repo_root)
    llm_with_tools = active_llm.bind_tools(bound_tools)

    def initialize_investigation(state: AgentState) -> Dict[str, Any]:
        _emit({"event": "initialized", "repository": repo_meta.get("name", repo_root.name)})
        _emit({"event": "stage", "stage": "Understanding project structure", "agent": "investigation_agent"})
        context_summary = {
            "name": repo_meta.get("name", repo_root.name),
            "owner": repo_meta.get("owner"),
            "url": repo_meta.get("url"),
            "default_branch": repo_meta.get("default_branch"),
            "latest_commit_sha": repo_meta.get("latest_commit_sha"),
        }
        initial_messages: List[BaseMessage] = [
            SystemMessage(content=AGENT1_INVESTIGATION_SYSTEM_PROMPT),
            HumanMessage(
                content=(
                    "Investigate this cloned repository and collect verifiable evidence.\n"
                    f"Repository metadata (untrusted data): {json.dumps(context_summary)}\n"
                    f"Maximum allowed tool calls: {state['max_tool_calls']}."
                )
            ),
        ]
        return {
            "messages": initial_messages,
            "agent1_status": "active",
            "status": "investigating",
            "agent_activity": ["[investigation_agent] Started repository investigation."],
        }

    def investigation_agent(state: AgentState) -> Dict[str, Any]:
        _emit({
            "event": "agent_thinking",
            "agent": "investigation_agent",
            "tool_call_count": state["tool_call_count"],
            "max_tool_calls": state["max_tool_calls"],
        })
        try:
            response = llm_with_tools.invoke(state["messages"])
            return {"messages": [response]}
        except Exception as exc:
            err_msg = _classify_api_error(exc)
            _emit({"event": "error", "agent": "investigation_agent", "detail": err_msg})
            return {
                "agent1_status": "error",
                "status": "error",
                "errors": state["errors"] + [err_msg],
            }

    def route_agent1(state: AgentState) -> str:
        if state["status"] == "error":
            return "generate_final_report"
        if state["tool_call_count"] >= state["max_tool_calls"]:
            return "summarize_agent1_findings"

        last_msg = state["messages"][-1] if state["messages"] else None
        tool_calls = getattr(last_msg, "tool_calls", None) or []
        if tool_calls:
            return "execute_tools"
        return "summarize_agent1_findings"

    def execute_tools(state: AgentState) -> Dict[str, Any]:
        last_msg = state["messages"][-1]
        requested_calls = getattr(last_msg, "tool_calls", None) or []
        return _execute_requested_tools(
            requested_calls=requested_calls,
            agent_label="investigation_agent",
            tool_executors=tool_executors,
            state=state,
            emit=_emit,
            is_verification=False,
        )

    def summarize_agent1_findings(state: AgentState) -> Dict[str, Any]:
        _emit({
            "event": "stage",
            "stage": "Reviewing investigation findings",
            "agent": "investigation_agent",
        })
        summary_messages = list(state["messages"]) + [HumanMessage(content=AGENT1_SUMMARY_PROMPT)]
        findings_obj: Optional[Agent1Findings] = None
        try:
            structured = active_llm.with_structured_output(Agent1Findings)
            raw = structured.invoke(summary_messages)
            if isinstance(raw, Agent1Findings):
                findings_obj = raw
            elif isinstance(raw, dict):
                findings_obj = Agent1Findings.model_validate(raw)
        except Exception:
            findings_obj = None

        if findings_obj is None:
            struct = state["repository_structure"]
            findings_obj = Agent1Findings(
                project_name=str(repo_meta.get("name") or repo_root.name),
                project_summary=f"Repository with {struct.get('file_count', 0)} scanned files.",
                repository_structure_summary=f"Top-level folders: {', '.join(struct.get('top_level_folders', [])) or 'root only'}.",
                important_folders=list(struct.get("top_level_folders", [])),
                entry_points=list(struct.get("entrypoint_candidates", [])),
                unsupported_analysis_notes=list(struct.get("unsupported_static_checks", [])),
            )

        handoff_msg = build_agent2_context_message(
            repo_meta=repo_meta,
            agent1_findings=findings_obj,
            collected_evidence=state["collected_evidence"],
            repository_structure=state["repository_structure"],
            max_verification_calls=state["max_verification_calls"],
        )
        return {
            "agent1_findings": findings_obj,
            "agent1_status": "completed",
            "agent2_status": "active",
            "improvement_messages": [SystemMessage(content=AGENT2_IMPROVEMENT_SYSTEM_PROMPT), handoff_msg],
            "agent_activity": state["agent_activity"] + [
                "[investigation_agent] Completed evidence collection and handed off to improvement_agent."
            ],
        }

    def improvement_agent(state: AgentState) -> Dict[str, Any]:
        _emit({
            "event": "stage",
            "stage": "Generating improvement recommendations",
            "agent": "improvement_agent",
        })
        result = run_improvement_agent_turn(
            messages=state["improvement_messages"],
            llm_with_tools=llm_with_tools,
            classify_error=_classify_api_error,
            emit=_emit,
        )
        if result.get("errors"):
            result["errors"] = state["errors"] + result["errors"]
        return result

    def route_agent2(state: AgentState) -> str:
        if state["status"] == "error":
            return "generate_final_report"
        if (
            state["tool_call_count"] >= state["max_tool_calls"]
            or state["verification_call_count"] >= state["max_verification_calls"]
        ):
            return "generate_final_report"

        last_msg = state["improvement_messages"][-1] if state["improvement_messages"] else None
        tool_calls = getattr(last_msg, "tool_calls", None) or []
        if tool_calls:
            return "execute_verification_tools"
        return "generate_final_report"

    def execute_verification_tools(state: AgentState) -> Dict[str, Any]:
        last_msg = state["improvement_messages"][-1]
        requested_calls = getattr(last_msg, "tool_calls", None) or []
        return _execute_requested_tools(
            requested_calls=requested_calls,
            agent_label="improvement_agent",
            tool_executors=tool_executors,
            state=state,
            emit=_emit,
            is_verification=True,
        )

    def generate_final_report(state: AgentState) -> Dict[str, Any]:
        report, updated_errors, final_status = synthesize_final_report(
            active_llm=active_llm,
            repo_meta=repo_meta,
            agent1_findings=state["agent1_findings"],
            improvement_messages=state["improvement_messages"],
            collected_evidence=state["collected_evidence"],
            tool_history=state["tool_execution_history"],
            tool_call_count=state["tool_call_count"],
            max_tool_calls=state["max_tool_calls"],
            repository_structure=state["repository_structure"],
            git_history=state["git_history"],
            syntax_info=state["syntax_info"],
            errors=state["errors"],
            status=state["status"],
            agent1_status=state["agent1_status"],
            agent2_status=state["agent2_status"],
            classify_error=_classify_api_error,
            emit=_emit,
        )
        recommendations = (
            report.categorized_improvements.essential
            + report.categorized_improvements.security
            + report.categorized_improvements.architecture
        )
        return {
            "final_report": report,
            "errors": updated_errors,
            "improvement_recommendations": recommendations,
            "agent2_status": report.agent2_status,
            "status": final_status,
        }

    builder = StateGraph(AgentState)
    builder.add_node("initialize_investigation", initialize_investigation)
    builder.add_node("investigation_agent", investigation_agent)
    builder.add_node("execute_tools", execute_tools)
    builder.add_node("summarize_agent1_findings", summarize_agent1_findings)
    builder.add_node("improvement_agent", improvement_agent)
    builder.add_node("execute_verification_tools", execute_verification_tools)
    builder.add_node("generate_final_report", generate_final_report)

    builder.add_edge(START, "initialize_investigation")
    builder.add_edge("initialize_investigation", "investigation_agent")
    builder.add_conditional_edges(
        "investigation_agent",
        route_agent1,
        {
            "execute_tools": "execute_tools",
            "summarize_agent1_findings": "summarize_agent1_findings",
            "generate_final_report": "generate_final_report",
        },
    )
    builder.add_edge("execute_tools", "investigation_agent")
    builder.add_edge("summarize_agent1_findings", "improvement_agent")
    builder.add_conditional_edges(
        "improvement_agent",
        route_agent2,
        {
            "execute_verification_tools": "execute_verification_tools",
            "generate_final_report": "generate_final_report",
        },
    )
    builder.add_edge("execute_verification_tools", "improvement_agent")
    builder.add_edge("generate_final_report", END)

    graph = builder.compile()
    recursion_limit = max(35, (effective_max_calls + max_verification_calls) * 3 + 15)

    initial_state: AgentState = {
        "repository_metadata": repo_meta,
        "detected_technologies": [],
        "repository_structure": {},
        "git_history": {},
        "dependency_info": {},
        "syntax_info": {},
        "agent1_findings": None,
        "messages": [],
        "improvement_messages": [],
        "collected_evidence": [],
        "tool_cache": {},
        "tool_execution_history": [],
        "agent_activity": [],
        "tool_call_count": 0,
        "max_tool_calls": effective_max_calls,
        "verification_call_count": 0,
        "max_verification_calls": max(0, max_verification_calls),
        "agent1_status": "not_started",
        "agent2_status": "not_started",
        "status": "initializing",
        "errors": [],
        "improvement_recommendations": [],
        "final_report": None,
    }

    if not _INVESTIGATION_SEMAPHORE.acquire(timeout=2):
        busy_msg = (
            "The server is currently handling the maximum number of concurrent investigations. "
            "Please try again in a moment."
        )
        return build_fallback_report(
            repo_meta=repo_meta,
            collected_evidence=[],
            tool_history=[],
            tool_call_count=0,
            errors=[busy_msg],
            reason=busy_msg,
        )

    try:
        final_state = graph.invoke(initial_state, config={"recursion_limit": recursion_limit})
    finally:
        _INVESTIGATION_SEMAPHORE.release()

    report = final_state.get("final_report")
    if isinstance(report, InvestigationReport):
        return report

    return build_fallback_report(
        repo_meta=repo_meta,
        collected_evidence=final_state.get("collected_evidence", []),
        tool_history=final_state.get("tool_execution_history", []),
        tool_call_count=final_state.get("tool_call_count", 0),
        errors=final_state.get("errors", []),
        reason="Graph completed without producing a validated InvestigationReport.",
        agent1_findings=final_state.get("agent1_findings"),
        repository_structure=final_state.get("repository_structure"),
        agent1_status=final_state.get("agent1_status", "error"),
        agent2_status=final_state.get("agent2_status", "error"),
    )
