"""Dashboard section renderers, CSS loader, and report exporters."""

from __future__ import annotations

import html
from pathlib import Path
from typing import Any, Dict, List

import streamlit as st

from backend.schemas import EvidenceReference, InvestigationReport

_STYLES_PATH = Path(__file__).resolve().parent / "styles.css"

_SEVERITY_STYLES: Dict[str, tuple[str, str]] = {
    "critical": ("#FCA5A5", "#111111"),
    "high": ("#FDBA74", "#111111"),
    "medium": ("#FFDC58", "#111111"),
    "low": ("#DBEAFE", "#111111"),
    "info": ("#E5E7EB", "#111111"),
}


def inject_neobrutalist_styles() -> None:
    """Load the Neo-Brutalism stylesheet into Streamlit."""
    css = _STYLES_PATH.read_text(encoding="utf-8") if _STYLES_PATH.exists() else ""
    if css:
        st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)


def _badge_html(label: str, *, bg: str = "#FAF7F0", fg: str = "#111111") -> str:
    return f'<span class="nb-badge" style="background:{bg};color:{fg};">{html.escape(label)}</span>'


def _format_evidence_ref(ref: EvidenceReference) -> str:
    loc = f"{ref.source}:{ref.line}" if ref.line is not None else ref.source
    return f"`{loc}` — {ref.detail}"


def report_to_markdown(report: InvestigationReport) -> str:
    """Serialize an InvestigationReport (Sections A-J) into clean Markdown."""
    lines: List[str] = [
        f"# Investigation Report: {report.project_name}",
        "",
        f"- **Status:** {report.status}",
        f"- **Development Stage:** {report.development_stage or 'Unknown'}",
        f"- **Tool Calls Executed:** {report.tool_calls_executed}",
        "",
        "## A. Project Summary",
        f"**What it is:** {report.project_purpose}",
    ]
    if report.problem_solved:
        lines.append(f"**Problem it solves:** {report.problem_solved}")
    if report.how_it_works:
        lines.append(f"**How it works:** {report.how_it_works}")
    if report.target_users:
        lines.append(f"**Who might use it:** {report.target_users}")

    lines.extend(["", "### Main Functionalities"])
    lines.extend(
        f"- {item}" for item in (report.implemented_features or ["None documented."])
    )

    lines.extend(["", "## B. Technology Stack"])
    if report.technologies:
        for tech in report.technologies:
            lines.append(f"- **{tech.name}** ({tech.category}): {tech.purpose}")
    elif report.detected_technology_stack:
        lines.extend(f"- {t}" for t in report.detected_technology_stack)
    else:
        lines.append("- None detected.")

    lines.extend(["", "## C. Project Structure & Architecture", report.project_structure_summary or "Not available."])
    if report.important_folders:
        lines.append(f"**Important Folders:** {', '.join(report.important_folders)}")
    if report.entry_points:
        lines.append(f"**Entry Points:** {', '.join(report.entry_points)}")
    if report.component_communication:
        lines.append(f"**How Components Communicate:** {report.component_communication}")
    if report.architecture_diagram:
        lines.extend(["", "```mermaid", report.architecture_diagram, "```"])

    lines.extend(["", "## D. What Is Wrong With This Project?"])
    if report.detailed_issues:
        for issue in report.detailed_issues:
            lines.extend([
                f"### [{issue.priority.upper()}] {issue.problem} ({issue.status})",
                f"- **Explanation:** {issue.simple_explanation}",
                f"- **Why it matters:** {issue.why_it_matters}",
                f"- **Recommended solution:** {issue.recommended_solution}",
            ])
            for ev in issue.evidence:
                lines.append(f"  - Evidence: {_format_evidence_ref(ev)}")
            lines.append("")
    elif report.technical_findings:
        for f in report.technical_findings:
            lines.append(f"- **[{f.severity.upper()}] {f.title}**: {f.description}")
    else:
        lines.append("- No confirmed issues recorded.")

    lines.extend(["", "## E. Loopholes & Weaknesses"])
    if report.loopholes_and_weaknesses:
        for item in report.loopholes_and_weaknesses:
            lines.extend([
                f"### [{item.severity.upper()}] {item.title} ({item.category} — {item.status})",
                f"- **Explanation:** {item.simple_explanation}",
                f"- **Why it matters:** {item.why_it_matters}",
                f"- **Recommendation:** {item.recommendation}",
            ])
    else:
        lines.append("- No specific loopholes recorded.")

    lines.extend(["", "## F. Where the Project Is Lagging Behind"])
    lines.extend(f"- {item}" for item in (report.lagging_areas or report.current_project_limitations or ["None noted."]))

    lines.extend(["", "## G. How to Improve the Project"])
    imp = report.categorized_improvements
    for label, items in (
        ("Essential", imp.essential),
        ("Performance", imp.performance),
        ("Security", imp.security),
        ("Architecture", imp.architecture),
        ("Code Quality", imp.code_quality),
        ("User Experience", imp.user_experience),
        ("Testing", imp.testing),
        ("Documentation", imp.documentation),
    ):
        if items:
            lines.append(f"### {label}")
            lines.extend(f"- {x}" for x in items)

    lines.extend(["", "## H. Feature Enhancement Ideas"])
    if report.feature_suggestions:
        for feat in report.feature_suggestions:
            lines.extend([
                f"### {feat.name} (Difficulty: {feat.difficulty})",
                f"- **What it does:** {feat.description}",
                f"- **Why useful:** {feat.usefulness}",
                f"- **Where it fits:** {feat.integration_location}",
            ])
    else:
        lines.append("- None suggested.")

    lines.extend(["", "## I. Complete Project Improvement Roadmap"])
    if report.roadmap_phases:
        for phase in report.roadmap_phases:
            lines.extend([
                f"### Phase {phase.phase_number}: {phase.title} (Priority: {phase.priority}, Difficulty: {phase.difficulty})",
                f"**Objective:** {phase.objective}",
                f"**Reason:** {phase.reason}",
                f"**Expected Outcome:** {phase.expected_outcome}",
            ])
            lines.extend(f"- {t}" for t in phase.tasks)
            lines.append("")
    elif report.prioritized_recovery_roadmap:
        for idx, task in enumerate(report.prioritized_recovery_roadmap, start=1):
            lines.append(f"{idx}. **[{task.priority.upper()}] {task.title}** — {task.reason}")
    else:
        lines.append("- No roadmap phases generated.")

    lines.extend(["", "## J. Git Development History"])
    if report.development_timeline:
        for ev in report.development_timeline:
            sha = f" (`{ev.commit_sha}`)" if ev.commit_sha else ""
            lines.append(f"- **{ev.date}**{sha}: {ev.summary}")
    else:
        lines.append("- No commit history available.")

    lines.extend(["", "## Investigation Coverage & Limitations"])
    for item in report.investigation_limitations + report.unsupported_analysis_notes:
        lines.append(f"- {item}")

    return "\n".join(lines).strip() + "\n"


def report_to_json(report: InvestigationReport) -> str:
    """Serialize an InvestigationReport into formatted JSON."""
    return report.model_dump_json(indent=2)


def render_overview_section(report: InvestigationReport) -> None:
    """Render Overview view (Section A + key findings at a glance)."""
    st.header("Overview")
    status_bg = "#A7F3D0" if report.status == "completed" else ("#FFDC58" if report.status == "partial" else "#FCA5A5")
    st.markdown(
        f'<div class="nb-card">'
        f'{_badge_html(f"Status: {report.status}", bg=status_bg)}'
        f'{_badge_html(f"Stage: {report.development_stage or "Unknown"}", bg="#DBEAFE")}'
        f'{_badge_html(f"Tool Calls: {report.tool_calls_executed}", bg="#FAF7F0")}'
        f'<h2 style="margin:0.5rem 0 0.25rem 0;">{html.escape(report.project_name)}</h2>'
        f'<p style="margin:0 0 0.45rem 0;">{html.escape(report.project_purpose)}</p>'
        f"</div>",
        unsafe_allow_html=True,
    )

    c1, c2 = st.columns(2)
    with c1:
        if report.problem_solved:
            st.markdown(f"**Problem It Solves**\n\n{report.problem_solved}")
        if report.how_it_works:
            st.markdown(f"**How It Works**\n\n{report.how_it_works}")
    with c2:
        if report.target_users:
            st.markdown(f"**Who Might Use It**\n\n{report.target_users}")
        st.markdown("**Main Functionalities**")
        if report.implemented_features:
            for feat in report.implemented_features:
                st.markdown(f"- {feat}")
        else:
            st.caption("None documented.")

    st.subheader("Important Findings at a Glance")
    issues_count = len(report.detailed_issues) or len(report.technical_findings)
    loopholes_count = len(report.loopholes_and_weaknesses)
    phases_count = len(report.roadmap_phases) or len(report.prioritized_recovery_roadmap)
    m1, m2, m3 = st.columns(3)
    with m1:
        st.markdown(f'<div class="nb-card-yellow"><strong>{issues_count}</strong><br>Issues Found</div>', unsafe_allow_html=True)
    with m2:
        st.markdown(f'<div class="nb-card-blue"><strong>{loopholes_count}</strong><br>Weaknesses &amp; Loopholes</div>', unsafe_allow_html=True)
    with m3:
        st.markdown(f'<div class="nb-card"><strong>{phases_count}</strong><br>Roadmap Items/Phases</div>', unsafe_allow_html=True)


def render_tech_stack_section(report: InvestigationReport) -> None:
    """Render Tech Stack view (Section B)."""
    st.header("Tech Stack")
    if report.technologies:
        for tech in report.technologies:
            ev_text = f"<br><span class='nb-muted'>Evidence: {html.escape(tech.evidence)}</span>" if tech.evidence else ""
            st.markdown(
                f'<div class="nb-card">'
                f'{_badge_html(tech.category, bg="#FFDC58")}'
                f'<strong>{html.escape(tech.name)}</strong>'
                f'<p style="margin:0.35rem 0 0 0;">{html.escape(tech.purpose)}</p>'
                f"{ev_text}</div>",
                unsafe_allow_html=True,
            )
    elif report.detected_technology_stack:
        chips = "".join(f'<span class="nb-chip">{html.escape(t)}</span>' for t in report.detected_technology_stack)
        st.markdown(chips, unsafe_allow_html=True)
    else:
        st.caption("No technologies detected from repository evidence.")


def render_repository_explorer_section(report: InvestigationReport) -> None:
    """Render Repository Explorer view (Section C)."""
    st.header("Repository Explorer")
    st.markdown(
        f'<div class="nb-card"><strong>Structure Summary</strong><p style="margin:0.35rem 0 0 0;">'
        f"{html.escape(report.project_structure_summary or 'No structure summary available.')}</p></div>",
        unsafe_allow_html=True,
    )

    c1, c2 = st.columns(2)
    with c1:
        st.subheader("Important Folders")
        for folder in report.important_folders or ["Root only"]:
            st.markdown(f"- `{folder}`")
        st.subheader("Entry Points")
        for ep in report.entry_points or ["None identified"]:
            st.markdown(f"- `{ep}`")

    with c2:
        st.subheader("Important Files")
        if report.important_files:
            for item in report.important_files:
                st.markdown(f"- **`{item.path}`** ({item.role}): {item.description}")
        else:
            st.caption("No key file summaries recorded.")

    if report.component_communication or report.architecture_maintainability:
        st.subheader("Architecture & Maintainability")
        if report.component_communication:
            st.markdown(f"**How Components Communicate:** {report.component_communication}")
        if report.architecture_maintainability:
            st.markdown(f"**Maintainability:** {report.architecture_maintainability}")
        for imp in report.architecture_improvements:
            st.markdown(f"- {imp}")

    if report.architecture_diagram:
        st.subheader("Architecture Diagram")
        st.code(report.architecture_diagram, language="mermaid")

    if report.inspected_areas or report.uninspected_areas:
        with st.expander("Inspection Coverage", expanded=False):
            if report.inspected_areas:
                st.markdown("**Inspected:** " + ", ".join(report.inspected_areas))
            if report.uninspected_areas:
                st.markdown("**Not Inspected:** " + ", ".join(report.uninspected_areas))


def render_issues_and_loopholes_section(report: InvestigationReport) -> None:
    """Render Issues & Loopholes view (Sections D, E, F) with severity/priority filters."""
    st.header("Issues & Loopholes")

    sev_filter = st.multiselect(
        "Filter by Severity / Priority",
        options=["critical", "high", "medium", "low", "info"],
        default=["critical", "high", "medium", "low", "info"],
    )

    st.subheader("What Is Wrong With This Project")
    if report.detailed_issues:
        filtered = [i for i in report.detailed_issues if i.priority in sev_filter]
        for issue in filtered:
            bg, fg = _SEVERITY_STYLES.get(issue.priority, ("#E5E7EB", "#111111"))
            with st.expander(f"[{issue.priority.upper()}] {issue.problem} ({issue.status})", expanded=True):
                st.markdown(
                    f"{_badge_html(issue.priority, bg=bg, fg=fg)}{_badge_html(issue.status, bg='#DBEAFE')}",
                    unsafe_allow_html=True,
                )
                st.markdown(f"**Simple Explanation:** {issue.simple_explanation}")
                st.markdown(f"**Why It Matters:** {issue.why_it_matters}")
                st.markdown(f"**Recommended Solution:** {issue.recommended_solution}")
                for ev in issue.evidence:
                    st.markdown(f"- {_format_evidence_ref(ev)}")
    elif report.technical_findings:
        for f in [x for x in report.technical_findings if x.severity in sev_filter]:
            bg, fg = _SEVERITY_STYLES.get(f.severity, ("#E5E7EB", "#111111"))
            with st.expander(f"[{f.severity.upper()}] {f.title} ({f.status})", expanded=True):
                st.markdown(
                    f"{_badge_html(f.severity, bg=bg, fg=fg)}{_badge_html(f.status, bg='#DBEAFE')}",
                    unsafe_allow_html=True,
                )
                st.write(f.description)
                for ev in f.evidence:
                    st.markdown(f"- {_format_evidence_ref(ev)}")
    else:
        st.caption("No confirmed issues recorded in this repository.")

    st.subheader("Loopholes & Weaknesses")
    if report.loopholes_and_weaknesses:
        for item in [x for x in report.loopholes_and_weaknesses if x.severity in sev_filter]:
            bg, fg = _SEVERITY_STYLES.get(item.severity, ("#E5E7EB", "#111111"))
            with st.expander(f"[{item.severity.upper()}] {item.title} — {item.category}", expanded=False):
                st.markdown(
                    f"{_badge_html(item.severity, bg=bg, fg=fg)}{_badge_html(item.status, bg='#FAF7F0')}",
                    unsafe_allow_html=True,
                )
                st.markdown(f"**Simple Explanation:** {item.simple_explanation}")
                st.markdown(f"**Why It Matters:** {item.why_it_matters}")
                st.markdown(f"**Recommendation:** {item.recommendation}")
                for ev in item.evidence:
                    st.markdown(f"- {_format_evidence_ref(ev)}")
    else:
        st.caption("No specific loopholes recorded.")

    if report.lagging_areas or report.current_project_limitations:
        st.subheader("Where the Project Is Lagging Behind")
        for area in report.lagging_areas or report.current_project_limitations:
            st.markdown(f"- {area}")


def render_development_history_section(report: InvestigationReport) -> None:
    """Render Development History view (Section J)."""
    st.header("Development History")
    if report.development_timeline:
        for event in report.development_timeline:
            sha_badge = _badge_html(event.commit_sha[:10], bg="#DBEAFE") if event.commit_sha else ""
            st.markdown(
                f'<div class="nb-card" style="padding:0.65rem 0.9rem;margin-bottom:0.5rem;">'
                f'{_badge_html(event.date, bg="#FFDC58")}{sha_badge}'
                f'<span>{html.escape(event.summary)}</span>'
                f"</div>",
                unsafe_allow_html=True,
            )
    else:
        st.caption("No Git commit timeline available.")

    c1, c2 = st.columns(2)
    with c1:
        st.subheader("Frequently Modified Files")
        for f in report.frequently_modified_files or ["None recorded"]:
            st.markdown(f"- `{f}`")
    with c2:
        st.subheader("Possible Unfinished Areas")
        for u in report.unfinished_areas or report.potentially_incomplete_features or ["None identified"]:
            st.markdown(f"- {u}")


def render_improvements_section(report: InvestigationReport) -> None:
    """Render Categorized Improvements view (Section G)."""
    st.header("Improvements")
    imp = report.categorized_improvements
    categories = [
        ("Essential Improvements", imp.essential, "#FCA5A5"),
        ("Security Improvements", imp.security, "#FDBA74"),
        ("Architecture Improvements", imp.architecture, "#DBEAFE"),
        ("Code Quality Improvements", imp.code_quality, "#FFDC58"),
        ("Performance Improvements", imp.performance, "#A7F3D0"),
        ("User Experience Improvements", imp.user_experience, "#FAF7F0"),
        ("Testing Improvements", imp.testing, "#DBEAFE"),
        ("Documentation Improvements", imp.documentation, "#FAF7F0"),
    ]
    any_shown = False
    for title, items, bg in categories:
        if items:
            any_shown = True
            items_html = "".join(f"<li>{html.escape(i)}</li>" for i in items)
            st.markdown(
                f'<div class="nb-card">'
                f'{_badge_html(title, bg=bg)}'
                f'<ul style="margin:0.5rem 0 0 1.1rem;">{items_html}</ul>'
                f"</div>",
                unsafe_allow_html=True,
            )
    if not any_shown:
        st.caption("No categorized improvements generated.")


def render_feature_suggestions_section(report: InvestigationReport) -> None:
    """Render Feature Suggestions view (Section H)."""
    st.header("Feature Suggestions")
    if not report.feature_suggestions:
        st.caption("No feature suggestions generated.")
        return

    for feat in report.feature_suggestions:
        st.markdown(
            f'<div class="nb-card">'
            f'{_badge_html(f"Difficulty: {feat.difficulty}", bg="#DBEAFE")}'
            f'<strong>{html.escape(feat.name)}</strong>'
            f'<p style="margin:0.4rem 0 0.25rem 0;">{html.escape(feat.description)}</p>'
            f'<p class="nb-muted" style="margin:0;"><strong>Why useful:</strong> {html.escape(feat.usefulness)}<br>'
            f'<strong>Where it fits:</strong> <code>{html.escape(feat.integration_location)}</code></p>'
            f"</div>",
            unsafe_allow_html=True,
        )


def render_recovery_roadmap_section(report: InvestigationReport) -> None:
    """Render Recovery Roadmap view (Section I)."""
    st.header("Recovery Roadmap")
    if report.roadmap_phases:
        for phase in report.roadmap_phases:
            bg, fg = _SEVERITY_STYLES.get(phase.priority, ("#E5E7EB", "#111111"))
            tasks_html = "".join(f"<li>{html.escape(t)}</li>" for t in phase.tasks)
            st.markdown(
                f'<div class="nb-card">'
                f'{_badge_html(f"Phase {phase.phase_number}", bg="#FFDC58")}'
                f'{_badge_html(f"Priority: {phase.priority}", bg=bg, fg=fg)}'
                f'{_badge_html(f"Difficulty: {phase.difficulty}", bg="#DBEAFE")}'
                f'<strong style="font-size:1.05rem;">{html.escape(phase.title)}</strong>'
                f'<p style="margin:0.4rem 0 0.25rem 0;"><strong>Objective:</strong> {html.escape(phase.objective)}</p>'
                f'<p style="margin:0 0 0.35rem 0;"><strong>Why:</strong> {html.escape(phase.reason)}</p>'
                f'<ul style="margin:0 0 0.35rem 1.15rem;">{tasks_html}</ul>'
                f'<p class="nb-muted" style="margin:0;"><strong>Expected Outcome:</strong> {html.escape(phase.expected_outcome)}</p>'
                f"</div>",
                unsafe_allow_html=True,
            )
    elif report.prioritized_recovery_roadmap:
        for idx, task in enumerate(report.prioritized_recovery_roadmap, start=1):
            bg, fg = _SEVERITY_STYLES.get(task.priority, ("#E5E7EB", "#111111"))
            st.markdown(
                f'<div class="nb-card">'
                f'{_badge_html(f"#{idx}", bg="#FFDC58")}'
                f'{_badge_html(f"Priority: {task.priority}", bg=bg, fg=fg)}'
                f'<strong>{html.escape(task.title)}</strong>'
                f'<p style="margin:0.35rem 0 0 0;">{html.escape(task.reason)}</p>'
                f"</div>",
                unsafe_allow_html=True,
            )
    else:
        st.caption("No roadmap phases generated.")


def render_agent_activity_section(tool_logs: List[Dict[str, Any]], report: InvestigationReport) -> None:
    """Render Agent Activity view."""
    st.header("Agent Activity")
    c1, c2, c3 = st.columns(3)
    with c1:
        st.markdown(f'<div class="nb-card-yellow"><strong>Agent 1 (Investigator)</strong><br>{html.escape(report.agent1_status)}</div>', unsafe_allow_html=True)
    with c2:
        st.markdown(f'<div class="nb-card-blue"><strong>Agent 2 (Improver)</strong><br>{html.escape(report.agent2_status)}</div>', unsafe_allow_html=True)
    with c3:
        st.markdown(f'<div class="nb-card"><strong>Total Tool Calls</strong><br>{report.tool_calls_executed}</div>', unsafe_allow_html=True)

    st.subheader("Tool Execution Results")
    records = tool_logs or [r.model_dump() for r in report.tool_execution_history]
    if records:
        for entry in records:
            step = entry.get("step", "?")
            agent = entry.get("agent", "investigation_agent")
            name = entry.get("tool_name", "unknown")
            status = entry.get("status", "unknown")
            summary = entry.get("summary", "")
            st.markdown(f"- **Step {step}** (`{agent}` -> `{name}`, `{status}`): {summary}")
    else:
        st.caption("No tool executions recorded.")

    if report.investigation_limitations or report.unsupported_analysis_notes:
        st.subheader("Investigation Notes & Errors")
        for note in report.investigation_limitations + report.unsupported_analysis_notes:
            st.markdown(f"- {note}")


def render_export_report_section(report: InvestigationReport) -> None:
    """Render Export Report view."""
    st.header("Export Report")
    safe_name = report.project_name.replace(" ", "_").lower() or "investigation"
    col1, col2 = st.columns(2)
    with col1:
        st.download_button(
            label="Download Markdown (.md)",
            data=report_to_markdown(report),
            file_name=f"{safe_name}_archaeology_report.md",
            mime="text/markdown",
            use_container_width=True,
        )
    with col2:
        st.download_button(
            label="Download JSON (.json)",
            data=report_to_json(report),
            file_name=f"{safe_name}_archaeology_report.json",
            mime="application/json",
            use_container_width=True,
        )
