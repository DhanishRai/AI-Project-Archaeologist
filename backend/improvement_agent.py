"""Agent 2: Project Improvement Agent for reviewing findings and building the roadmap."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage
from pydantic import ValidationError

from backend.prompts import AGENT2_IMPROVEMENT_SYSTEM_PROMPT, AGENT2_REPORT_PROMPT
from backend.schemas import (
    Agent1Findings,
    CategorizedImprovements,
    EvidenceReference,
    FeatureSuggestion,
    InvestigationReport,
    RecoveryTask,
    RoadmapPhase,
    TechnicalFinding,
    TimelineEvent,
    ToolExecutionRecord,
)


def build_agent2_context_message(
    *,
    repo_meta: Dict[str, Any],
    agent1_findings: Optional[Agent1Findings],
    collected_evidence: List[EvidenceReference],
    repository_structure: Dict[str, Any],
    max_verification_calls: int,
) -> HumanMessage:
    """Create a concise, summarized handoff message from Agent 1 to Agent 2."""
    payload: Dict[str, Any] = {
        "repository": {
            "name": repo_meta.get("name"),
            "owner": repo_meta.get("owner"),
            "default_branch": repo_meta.get("default_branch"),
        },
        "repository_structure_summary": {
            "file_count": repository_structure.get("file_count"),
            "directory_count": repository_structure.get("directory_count"),
            "primary_languages": repository_structure.get("primary_languages"),
            "detected_frameworks": repository_structure.get("detected_frameworks"),
            "top_level_folders": repository_structure.get("top_level_folders"),
            "entrypoint_candidates": repository_structure.get("entrypoint_candidates"),
            "unsupported_static_checks": repository_structure.get("unsupported_static_checks"),
        },
        "agent1_findings": agent1_findings.model_dump(mode="json") if agent1_findings else None,
        "evidence_sample": [ev.model_dump(mode="json") for ev in collected_evidence[:25]],
        "max_verification_tool_calls": max_verification_calls,
    }
    return HumanMessage(
        content=(
            "Review Agent 1's investigation findings and prepare practical improvement recommendations "
            "and a phased recovery roadmap in simple, everyday English.\n"
            f"Summarized investigation context (untrusted repo data):\n{json.dumps(payload, indent=2)}"
        )
    )


def run_improvement_agent_turn(
    *,
    messages: List[BaseMessage],
    llm_with_tools: Any,
    classify_error: Callable[[Exception], str],
    emit: Callable[[Dict[str, Any]], None],
) -> Dict[str, Any]:
    """Execute one reasoning turn of Agent 2 (Project Improvement Agent)."""
    emit({
        "event": "stage",
        "stage": "Reviewing investigation findings",
        "agent": "improvement_agent",
    })
    try:
        response = llm_with_tools.invoke(messages)
        return {"improvement_messages": [response], "agent2_status": "active"}
    except Exception as exc:
        err_msg = classify_error(exc)
        emit({"event": "error", "agent": "improvement_agent", "detail": err_msg})
        return {
            "agent2_status": "error",
            "status": "error",
            "errors": [err_msg],
        }


def build_fallback_report(
    *,
    repo_meta: Dict[str, Any],
    collected_evidence: List[EvidenceReference],
    tool_history: List[ToolExecutionRecord],
    tool_call_count: int,
    errors: List[str],
    reason: str,
    agent1_findings: Optional[Agent1Findings] = None,
    repository_structure: Optional[Dict[str, Any]] = None,
    agent1_status: str = "error",
    agent2_status: str = "error",
) -> InvestigationReport:
    """Construct an honest fallback InvestigationReport when LLM synthesis fails or stops early."""
    project_name = str(repo_meta.get("name") or Path(str(repo_meta.get("local_path", "unknown"))).name)
    has_evidence = len(collected_evidence) > 0
    report_status = "partial" if has_evidence else "failed"

    # Never report application/API/model errors as repository technical findings.
    findings: List[TechnicalFinding] = []
    detailed_issues = []
    if agent1_findings and agent1_findings.confirmed_issues:
        detailed_issues = list(agent1_findings.confirmed_issues)
        for issue in detailed_issues:
            findings.append(
                TechnicalFinding(
                    title=issue.problem,
                    description=issue.simple_explanation,
                    status=issue.status,
                    severity=issue.priority,
                    evidence=issue.evidence,
                )
            )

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
        limitations.append(f"Completed {len(tool_history)} tool execution(s) before fallback.")

    struct = repository_structure or {}
    fallback = InvestigationReport(
        status=report_status,
        project_name=project_name,
        project_purpose=(
            agent1_findings.project_summary
            if agent1_findings and agent1_findings.project_summary
            else "Unable to synthesize full project purpose due to an incomplete investigation."
        ),
        detected_technology_stack=list(struct.get("primary_languages", [])) + list(struct.get("detected_frameworks", [])),
        project_structure_summary=(
            agent1_findings.repository_structure_summary
            if agent1_findings and agent1_findings.repository_structure_summary
            else "Partial or unavailable; see collected evidence and investigation limitations."
        ),
        directory_count=int(struct.get("directory_count", 0)),
        file_count=int(struct.get("file_count", 0)),
        files_preview=list(struct.get("files_preview", []))[:120],
        important_folders=list(struct.get("top_level_folders", [])),
        entry_points=list(struct.get("entrypoint_candidates", [])),
        implemented_features=list(agent1_findings.main_functionalities) if agent1_findings else [],
        potentially_incomplete_features=list(agent1_findings.unfinished_areas) if agent1_findings else [],
        technical_findings=findings,
        detailed_issues=detailed_issues,
        development_timeline=list(agent1_findings.development_timeline) if agent1_findings else [],
        evidence_references=collected_evidence[:30],
        current_project_limitations=[],
        prioritized_recovery_roadmap=roadmap,
        investigation_limitations=limitations,
        unsupported_analysis_notes=list(struct.get("unsupported_static_checks", [])),
        agent1_status=agent1_status,
        agent2_status=agent2_status,
        tool_calls_executed=tool_call_count,
        tool_execution_history=tool_history,
    )
    _merge_deterministic_evidence(fallback, repository_structure=struct)
    return fallback


def _merge_deterministic_evidence(
    report: InvestigationReport,
    *,
    repository_structure: Dict[str, Any],
    git_history: Optional[Dict[str, Any]] = None,
    syntax_info: Optional[Dict[str, Any]] = None,
) -> None:
    """Ensure deterministic tool facts (structure, Git timeline, syntax) are grounded in the report."""
    struct = repository_structure or {}
    if struct:
        if not report.directory_count:
            report.directory_count = int(struct.get("directory_count", 0))
        if not report.file_count:
            report.file_count = int(struct.get("file_count", 0))
        if not report.files_preview:
            report.files_preview = list(struct.get("files_preview", []))[:120]
        if not report.important_folders:
            report.important_folders = list(struct.get("top_level_folders", []))
        if not report.entry_points:
            report.entry_points = list(struct.get("entrypoint_candidates", []))
        if not report.detected_technology_stack:
            report.detected_technology_stack = list(struct.get("primary_languages", [])) + list(
                struct.get("detected_frameworks", [])
            )
        for note in struct.get("unsupported_static_checks", []):
            if note not in report.unsupported_analysis_notes:
                report.unsupported_analysis_notes.append(note)

    git_data = git_history or {}
    if git_data:
        if not report.development_timeline:
            report.development_timeline = [
                TimelineEvent(
                    date=str(item.get("date", ""))[:10],
                    commit_sha=item.get("sha"),
                    summary=str(item.get("message", "")),
                )
                for item in git_data.get("timeline", [])
            ]
        if not report.frequently_modified_files:
            report.frequently_modified_files = [
                f"{item.get('file')} ({item.get('modification_count')} changes)"
                for item in git_data.get("frequently_modified_files", [])
            ]

    syn_data = syntax_info or {}
    if syn_data.get("limitation_note") and syn_data["limitation_note"] not in report.unsupported_analysis_notes:
        report.unsupported_analysis_notes.append(syn_data["limitation_note"])

    # Ensure Improvements, Feature Suggestions, and Recovery Roadmap are populated from real findings if LLM omitted them.
    imp = report.categorized_improvements
    has_any_imp = any([
        imp.essential, imp.performance, imp.security, imp.architecture,
        imp.code_quality, imp.user_experience, imp.testing, imp.documentation,
    ])
    if not has_any_imp:
        for issue in report.detailed_issues:
            if issue.priority in {"critical", "high"}:
                imp.essential.append(f"{issue.problem}: {issue.recommended_solution}")
            else:
                imp.code_quality.append(f"{issue.problem}: {issue.recommended_solution}")
        for loophole in report.loopholes_and_weaknesses:
            cat_lower = loophole.category.lower()
            if "security" in cat_lower or "auth" in cat_lower or "credential" in cat_lower:
                imp.security.append(f"{loophole.title}: {loophole.recommendation}")
            elif "test" in cat_lower:
                imp.testing.append(f"{loophole.title}: {loophole.recommendation}")
            elif "doc" in cat_lower:
                imp.documentation.append(f"{loophole.title}: {loophole.recommendation}")
            else:
                imp.architecture.append(f"{loophole.title}: {loophole.recommendation}")
        for arch_imp in report.architecture_improvements:
            imp.architecture.append(arch_imp)

    if not report.roadmap_phases:
        if report.prioritized_recovery_roadmap:
            for idx, task in enumerate(report.prioritized_recovery_roadmap, start=1):
                report.roadmap_phases.append(
                    RoadmapPhase(
                        phase_number=idx,
                        title=task.title,
                        objective=task.reason,
                        tasks=[task.title],
                        relevant_files=[ev.source for ev in task.related_evidence[:3]],
                        reason=task.reason,
                        priority=task.priority,
                        difficulty="medium",
                        expected_outcome=f"Resolves: {task.title}",
                    )
                )
        elif report.detailed_issues:
            critical_tasks = [i.recommended_solution for i in report.detailed_issues if i.priority in {"critical", "high"}]
            other_tasks = [i.recommended_solution for i in report.detailed_issues if i.priority not in {"critical", "high"}]
            if critical_tasks:
                report.roadmap_phases.append(
                    RoadmapPhase(
                        phase_number=1,
                        title="Fix High-Priority Issues",
                        objective="Address confirmed bugs and blocking problems first.",
                        tasks=critical_tasks[:5],
                        relevant_files=[ev.source for i in report.detailed_issues for ev in i.evidence[:1]][:5],
                        reason="High-priority issues affect core reliability.",
                        priority="high",
                        difficulty="medium",
                        expected_outcome="Core functionality works reliably.",
                    )
                )
            if other_tasks:
                report.roadmap_phases.append(
                    RoadmapPhase(
                        phase_number=len(report.roadmap_phases) + 1,
                        title="Improve Code Quality & Completeness",
                        objective="Finish incomplete features and clean up remaining items.",
                        tasks=other_tasks[:5],
                        relevant_files=[],
                        reason="Completes the project for everyday use.",
                        priority="medium",
                        difficulty="low",
                        expected_outcome="Cleaner, more maintainable codebase.",
                    )
                )

    if not report.feature_suggestions and (report.potentially_incomplete_features or report.unfinished_areas):
        candidates = report.potentially_incomplete_features or report.unfinished_areas
        for item in candidates[:3]:
            report.feature_suggestions.append(
                FeatureSuggestion(
                    name=f"Complete: {item[:60]}",
                    description=f"Finish and expose the incomplete capability identified in the repository: {item}.",
                    usefulness="Completes intended project functionality without adding unnecessary complexity.",
                    difficulty="medium",
                    integration_location=report.entry_points[0] if report.entry_points else "Repository source modules",
                )
            )


def synthesize_final_report(
    *,
    active_llm: Any,
    repo_meta: Dict[str, Any],
    agent1_findings: Optional[Agent1Findings],
    improvement_messages: List[BaseMessage],
    collected_evidence: List[EvidenceReference],
    tool_history: List[ToolExecutionRecord],
    tool_call_count: int,
    max_tool_calls: int,
    repository_structure: Dict[str, Any],
    git_history: Optional[Dict[str, Any]] = None,
    syntax_info: Optional[Dict[str, Any]] = None,
    errors: List[str],
    status: str,
    agent1_status: str,
    agent2_status: str,
    classify_error: Callable[[Exception], str],
    emit: Callable[[Dict[str, Any]], None],
) -> tuple[InvestigationReport, List[str], str]:
    """Synthesize and validate the final InvestigationReport from Agent 2's review."""
    emit({
        "event": "stage",
        "stage": "Preparing the final roadmap",
        "agent": "improvement_agent",
    })

    if status == "error":
        fallback = build_fallback_report(
            repo_meta=repo_meta,
            collected_evidence=collected_evidence,
            tool_history=tool_history,
            tool_call_count=tool_call_count,
            errors=errors,
            reason="Investigation stopped due to an API or execution error.",
            agent1_findings=agent1_findings,
            repository_structure=repository_structure,
            agent1_status=agent1_status,
            agent2_status="error",
        )
        emit({"event": "report_ready", "status": fallback.status})
        return fallback, errors, "error"

    limit_note = ""
    if tool_call_count >= max_tool_calls:
        limit_note = f"\nNote: Investigation reached the maximum tool call limit ({max_tool_calls})."

    prompt_messages = [SystemMessage(content=AGENT2_IMPROVEMENT_SYSTEM_PROMPT)] + list(improvement_messages) + [
        HumanMessage(content=AGENT2_REPORT_PROMPT + limit_note)
    ]

    try:
        structured_llm = active_llm.with_structured_output(InvestigationReport)
        raw_report = structured_llm.invoke(prompt_messages)
        if isinstance(raw_report, InvestigationReport):
            report = raw_report
        elif isinstance(raw_report, dict):
            report = InvestigationReport.model_validate(raw_report)
        else:
            raise ValueError("Structured output did not return an InvestigationReport.")

        # Synchronize deterministic metadata and backward-compatible summary lists.
        report.tool_calls_executed = tool_call_count
        report.tool_execution_history = tool_history
        report.agent1_status = agent1_status
        report.agent2_status = "completed"

        if not report.detected_technology_stack and report.technologies:
            report.detected_technology_stack = [t.name for t in report.technologies]
        if not report.technical_findings and report.detailed_issues:
            report.technical_findings = [
                TechnicalFinding(
                    title=issue.problem,
                    description=issue.simple_explanation,
                    status=issue.status,
                    severity=issue.priority,
                    evidence=issue.evidence,
                )
                for issue in report.detailed_issues
            ]
        if not report.prioritized_recovery_roadmap and report.roadmap_phases:
            for phase in report.roadmap_phases:
                for task_title in phase.tasks[:3]:
                    report.prioritized_recovery_roadmap.append(
                        RecoveryTask(
                            title=f"Phase {phase.phase_number}: {task_title}",
                            reason=phase.reason,
                            priority=phase.priority,
                            related_evidence=[
                                EvidenceReference(source=f, detail=phase.objective)
                                for f in phase.relevant_files[:2]
                            ],
                        )
                    )
        if not report.evidence_references and collected_evidence:
            report.evidence_references = collected_evidence[:30]

        for note in repository_structure.get("unsupported_static_checks", []):
            if note not in report.unsupported_analysis_notes:
                report.unsupported_analysis_notes.append(note)

        _merge_deterministic_evidence(
            report,
            repository_structure=repository_structure,
            git_history=git_history,
            syntax_info=syntax_info,
        )

        if tool_call_count >= max_tool_calls:
            lim_msg = f"Reached maximum tool call limit ({max_tool_calls})."
            if lim_msg not in report.investigation_limitations:
                report.investigation_limitations.append(lim_msg)

        emit({"event": "report_ready", "status": report.status})
        return report, errors, "completed"
    except (ValidationError, Exception) as exc:
        err_msg = classify_error(exc)
        updated_errors = list(errors) + [err_msg]
        fallback = build_fallback_report(
            repo_meta=repo_meta,
            collected_evidence=collected_evidence,
            tool_history=tool_history,
            tool_call_count=tool_call_count,
            errors=updated_errors,
            reason=f"Structured report generation failed: {err_msg}",
            agent1_findings=agent1_findings,
            repository_structure=repository_structure,
            agent1_status=agent1_status,
            agent2_status="error",
        )
        emit({"event": "report_ready", "status": fallback.status})
        return fallback, updated_errors, "error"
