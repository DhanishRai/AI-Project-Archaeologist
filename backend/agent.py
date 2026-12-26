"""Single autonomous LangGraph investigation agent powered by Gemini."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated, Any, Callable, Dict, List, Optional, TypedDict

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import tool
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from pydantic import ValidationError

from backend.config import GEMINI_API_KEY, GEMINI_MODEL, MAX_TOOL_CALLS
from backend.prompts import INVESTIGATION_SYSTEM_PROMPT, REPORT_GENERATION_PROMPT
from backend.schemas import (
    EvidenceReference,
    InvestigationReport,
    RecoveryTask,
    RepositoryMetadata,
    TechnicalFinding,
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


class AgentState(TypedDict):
    """Minimal LangGraph state for the autonomous repository investigator."""

    repository_metadata: Dict[str, Any]
    messages: Annotated[List[BaseMessage], add_messages]
    collected_evidence: List[EvidenceReference]
    tool_execution_history: List[ToolExecutionRecord]
    tool_call_count: int
    max_tool_calls: int
    status: str
    errors: List[str]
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
    """Create workspace-bound tool definitions so the model cannot access other directories."""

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


def _build_fallback_report(
    *,
    repo_meta: Dict[str, Any],
    collected_evidence: List[EvidenceReference],
    tool_history: List[ToolExecutionRecord],
    tool_call_count: int,
    errors: List[str],
    reason: str,
) -> InvestigationReport:
    """Construct an honest fallback InvestigationReport when LLM generation fails or is blocked."""
    project_name = str(repo_meta.get("name") or Path(str(repo_meta.get("local_path", "unknown"))).name)
    has_evidence = len(collected_evidence) > 0
    report_status = "partial" if has_evidence else "failed"

    # Do not report investigation/API/model errors as technical problems in the repository.
    findings: List[TechnicalFinding] = []

    roadmap: List[RecoveryTask] = [
        RecoveryTask(
            title="Verify investigation environment and re-run analysis",
            reason=reason,
            priority="high",
            related_evidence=collected_evidence[:3],
        )
    ]

    limitations = [reason] + [err for err in errors if err != reason]
    if tool_history:
        limitations.append(f"Completed {len(tool_history)} tool execution(s) before report fallback.")

    return InvestigationReport(
        status=report_status,
        project_name=project_name,
        project_purpose="Unable to synthesize full project purpose due to incomplete investigation.",
        detected_technology_stack=[],
        project_structure_summary="Partial or unavailable; see collected evidence and investigation limitations.",
        implemented_features=[],
        potentially_incomplete_features=[],
        development_timeline=[],
        technical_findings=findings,
        evidence_references=collected_evidence[:30],
        current_project_limitations=[],
        prioritized_recovery_roadmap=roadmap,
        investigation_limitations=limitations,
        tool_calls_executed=tool_call_count,
    )


def _create_default_llm() -> ChatGoogleGenerativeAI:
    if not GEMINI_API_KEY:
        raise ValueError("GEMINI_API_KEY is not configured in the environment.")
    return ChatGoogleGenerativeAI(
        model=GEMINI_MODEL,
        google_api_key=GEMINI_API_KEY,
        temperature=0,
        max_retries=2,
    )


def investigate_repository(
    repository_context: RepositoryMetadata | Dict[str, Any] | str | Path,
    progress_callback: Optional[Callable[[Dict[str, Any]], None]] = None,
    *,
    llm: Optional[Any] = None,
    max_tool_calls: Optional[int] = None,
) -> InvestigationReport:
    """Run the single autonomous LangGraph investigation agent on a cloned repository."""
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
        return _build_fallback_report(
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
        return _build_fallback_report(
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
        context_summary = {
            "name": repo_meta.get("name", repo_root.name),
            "owner": repo_meta.get("owner"),
            "url": repo_meta.get("url"),
            "default_branch": repo_meta.get("default_branch"),
            "latest_commit_sha": repo_meta.get("latest_commit_sha"),
        }
        initial_messages: List[BaseMessage] = [
            SystemMessage(content=INVESTIGATION_SYSTEM_PROMPT),
            HumanMessage(
                content=(
                    "Investigate this cloned repository and gather evidence to produce a recovery roadmap.\n"
                    f"Repository metadata (untrusted data): {json.dumps(context_summary)}\n"
                    f"Maximum allowed tool calls: {state['max_tool_calls']}."
                )
            ),
        ]
        return {
            "messages": initial_messages,
            "status": "investigating",
        }

    def investigation_agent(state: AgentState) -> Dict[str, Any]:
        _emit({
            "event": "agent_thinking",
            "tool_call_count": state["tool_call_count"],
            "max_tool_calls": state["max_tool_calls"],
        })
        try:
            response = llm_with_tools.invoke(state["messages"])
            return {"messages": [response]}
        except Exception as exc:
            err_msg = _classify_api_error(exc)
            _emit({"event": "error", "detail": err_msg})
            return {
                "status": "error",
                "errors": state["errors"] + [err_msg],
            }

    def route_agent(state: AgentState) -> str:
        if state["status"] == "error":
            return "generate_report"
        if state["tool_call_count"] >= state["max_tool_calls"]:
            return "generate_report"

        last_msg = state["messages"][-1] if state["messages"] else None
        tool_calls = getattr(last_msg, "tool_calls", None) or []
        if tool_calls:
            return "execute_tools"
        return "generate_report"

    def execute_tools(state: AgentState) -> Dict[str, Any]:
        last_msg = state["messages"][-1]
        requested_calls = getattr(last_msg, "tool_calls", None) or []

        new_messages: List[ToolMessage] = []
        new_evidence = list(state["collected_evidence"])
        new_history = list(state["tool_execution_history"])
        call_count = state["tool_call_count"]
        errors = list(state["errors"])
        status = state["status"]

        for call in requested_calls:
            if call_count >= state["max_tool_calls"]:
                status = "limit_reached"
                break

            tool_name = str(call.get("name", ""))
            tool_args = call.get("args") or {}
            tool_call_id = str(call.get("id") or f"call_{call_count + 1}")
            call_count += 1

            _emit({"event": "tool_start", "step": call_count, "tool_name": tool_name, "arguments": tool_args})

            if tool_name not in ALLOWED_TOOL_NAMES:
                blocked_msg = f"Tool '{tool_name}' is not in the allowed investigation tool allowlist."
                new_history.append(
                    ToolExecutionRecord(
                        step=call_count,
                        tool_name=tool_name,
                        arguments=tool_args if isinstance(tool_args, dict) else {},
                        status="blocked",
                        summary=blocked_msg,
                    )
                )
                new_messages.append(
                    ToolMessage(
                        content=json.dumps({"tool_name": tool_name, "status": "error", "errors": [blocked_msg]}),
                        tool_call_id=tool_call_id,
                    )
                )
                _emit({"event": "tool_end", "step": call_count, "tool_name": tool_name, "status": "blocked"})
                continue

            try:
                safe_args = dict(tool_args) if isinstance(tool_args, dict) else {}
                safe_args.pop("repo_path", None)
                result = tool_executors[tool_name](**safe_args)
            except Exception as exc:
                result = ToolResult(
                    tool_name=tool_name,
                    status="error",
                    errors=[f"Tool execution failed: {exc}"],
                )

            for ev in result.evidence:
                new_evidence.append(
                    EvidenceReference(source=ev.source, line=ev.line, detail=ev.detail)
                )

            if result.errors:
                errors.extend(result.errors)

            summary = result.evidence[0].detail if result.evidence else f"Completed with status={result.status}"
            new_history.append(
                ToolExecutionRecord(
                    step=call_count,
                    tool_name=tool_name,
                    arguments=tool_args if isinstance(tool_args, dict) else {},
                    status=result.status,
                    summary=summary,
                )
            )
            new_messages.append(
                ToolMessage(
                    content=_truncate_tool_payload(result.model_dump_json()),
                    tool_call_id=tool_call_id,
                )
            )
            _emit({
                "event": "tool_end",
                "step": call_count,
                "tool_name": tool_name,
                "status": result.status,
                "summary": summary,
            })

        if call_count >= state["max_tool_calls"]:
            status = "limit_reached"

        return {
            "messages": new_messages,
            "collected_evidence": new_evidence,
            "tool_execution_history": new_history,
            "tool_call_count": call_count,
            "status": status,
            "errors": errors,
        }

    def generate_report(state: AgentState) -> Dict[str, Any]:
        _emit({"event": "generating_report", "tool_calls_executed": state["tool_call_count"]})

        if state["status"] == "error":
            fallback = _build_fallback_report(
                repo_meta=repo_meta,
                collected_evidence=state["collected_evidence"],
                tool_history=state["tool_execution_history"],
                tool_call_count=state["tool_call_count"],
                errors=state["errors"],
                reason="Investigation stopped due to an API or execution error.",
            )
            _emit({"event": "report_ready", "status": fallback.status})
            return {"final_report": fallback, "status": "completed"}

        limit_note = ""
        if state["tool_call_count"] >= state["max_tool_calls"]:
            limit_note = f"\nNote: Investigation reached the maximum tool call limit ({state['max_tool_calls']})."

        report_messages = list(state["messages"]) + [
            HumanMessage(content=REPORT_GENERATION_PROMPT + limit_note)
        ]

        try:
            structured_llm = active_llm.with_structured_output(InvestigationReport)
            raw_report = structured_llm.invoke(report_messages)
            if isinstance(raw_report, InvestigationReport):
                report = raw_report
            elif isinstance(raw_report, dict):
                report = InvestigationReport.model_validate(raw_report)
            else:
                raise ValueError("Structured output did not return an InvestigationReport.")

            report.tool_calls_executed = state["tool_call_count"]
            if state["tool_call_count"] >= state["max_tool_calls"] and limit_note.strip() not in report.investigation_limitations:
                report.investigation_limitations.append(
                    f"Reached maximum tool call limit ({state['max_tool_calls']})."
                )
            _emit({"event": "report_ready", "status": report.status})
            return {"final_report": report, "status": "completed"}
        except (ValidationError, Exception) as exc:
            err_msg = _classify_api_error(exc)
            fallback = _build_fallback_report(
                repo_meta=repo_meta,
                collected_evidence=state["collected_evidence"],
                tool_history=state["tool_execution_history"],
                tool_call_count=state["tool_call_count"],
                errors=state["errors"] + [err_msg],
                reason=f"Structured report generation failed: {err_msg}",
            )
            _emit({"event": "report_ready", "status": fallback.status})
            return {"final_report": fallback, "status": "completed", "errors": state["errors"] + [err_msg]}

    builder = StateGraph(AgentState)
    builder.add_node("initialize_investigation", initialize_investigation)
    builder.add_node("investigation_agent", investigation_agent)
    builder.add_node("execute_tools", execute_tools)
    builder.add_node("generate_report", generate_report)

    builder.add_edge(START, "initialize_investigation")
    builder.add_edge("initialize_investigation", "investigation_agent")
    builder.add_conditional_edges(
        "investigation_agent",
        route_agent,
        {
            "execute_tools": "execute_tools",
            "generate_report": "generate_report",
        },
    )
    builder.add_edge("execute_tools", "investigation_agent")
    builder.add_edge("generate_report", END)

    graph = builder.compile()
    recursion_limit = max(25, effective_max_calls * 3 + 10)

    initial_state: AgentState = {
        "repository_metadata": repo_meta,
        "messages": [],
        "collected_evidence": [],
        "tool_execution_history": [],
        "tool_call_count": 0,
        "max_tool_calls": effective_max_calls,
        "status": "initializing",
        "errors": [],
        "final_report": None,
    }

    final_state = graph.invoke(initial_state, config={"recursion_limit": recursion_limit})
    report = final_state.get("final_report")
    if isinstance(report, InvestigationReport):
        return report

    return _build_fallback_report(
        repo_meta=repo_meta,
        collected_evidence=final_state.get("collected_evidence", []),
        tool_history=final_state.get("tool_execution_history", []),
        tool_call_count=final_state.get("tool_call_count", 0),
        errors=final_state.get("errors", []),
        reason="Graph completed without producing a validated InvestigationReport.",
    )
