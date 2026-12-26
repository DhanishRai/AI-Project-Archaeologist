"""UI rendering helpers and report exporters for AI Project Archaeologist."""

from __future__ import annotations

import html
from typing import Any, Dict, List

import streamlit as st

from backend.schemas import EvidenceReference, InvestigationReport

_SEVERITY_STYLES: Dict[str, tuple[str, str]] = {
    "critical": ("#FEE2E2", "#991B1B"),
    "high": ("#FFEDD5", "#9A3412"),
    "medium": ("#FEF3C7", "#92400E"),
    "low": ("#E0F2FE", "#075985"),
    "info": ("#F3F4F6", "#374151"),
}


def inject_neobrutalist_styles() -> None:
    """Apply minimal Neo-Brutalist developer utility styling."""
    st.markdown(
        """
        <style>
        .stApp {
            background-color: #F5F5F0;
            color: #111111;
        }
        section[data-testid="stSidebar"] {
            background-color: #FFFFFF;
            border-right: 2px solid #111111;
        }
        div.stButton > button, div.stDownloadButton > button {
            border: 2px solid #111111 !important;
            border-radius: 2px !important;
            box-shadow: 3px 3px 0px #111111 !important;
            font-weight: 600 !important;
            color: #111111 !important;
        }
        div.stButton > button[kind="primary"] {
            background-color: #FFDC58 !important;
        }
        div.stButton > button[kind="secondary"], div.stDownloadButton > button {
            background-color: #FFFFFF !important;
        }
        div[data-testid="stTextInput"] input {
            border: 2px solid #111111 !important;
            border-radius: 2px !important;
            background-color: #FFFFFF !important;
            color: #111111 !important;
        }
        div[data-testid="stExpander"] {
            border: 2px solid #111111 !important;
            border-radius: 2px !important;
            background-color: #FFFFFF !important;
            box-shadow: 3px 3px 0px #111111 !important;
        }
        .nb-card {
            background: #FFFFFF;
            border: 2px solid #111111;
            border-radius: 2px;
            box-shadow: 3px 3px 0px #111111;
            padding: 0.85rem 1rem;
            margin-bottom: 0.75rem;
        }
        .nb-badge {
            display: inline-block;
            border: 1.5px solid #111111;
            border-radius: 2px;
            padding: 0.1rem 0.45rem;
            font-size: 0.75rem;
            font-weight: 700;
            text-transform: uppercase;
            margin-right: 0.35rem;
            font-family: monospace;
        }
        .nb-chip {
            display: inline-block;
            background: #F5F5F0;
            border: 1.5px solid #111111;
            border-radius: 2px;
            padding: 0.15rem 0.5rem;
            font-size: 0.8rem;
            font-family: monospace;
            margin: 0.15rem 0.25rem 0.15rem 0;
        }
        .nb-muted {
            color: #4B5563;
            font-size: 0.85rem;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def _badge_html(label: str, *, bg: str = "#F5F5F0", fg: str = "#111111") -> str:
    safe_label = html.escape(label)
    return f'<span class="nb-badge" style="background:{bg};color:{fg};">{safe_label}</span>'


def _format_evidence_ref(ref: EvidenceReference) -> str:
    loc = f"{ref.source}:{ref.line}" if ref.line is not None else ref.source
    return f"`{loc}` — {ref.detail}"


def report_to_markdown(report: InvestigationReport) -> str:
    """Serialize an InvestigationReport into clean Markdown."""
    lines: List[str] = [
        f"# Investigation Report: {report.project_name}",
        "",
        f"- **Status:** {report.status}",
        f"- **Tool Calls Executed:** {report.tool_calls_executed}",
        "",
        "## Project Overview",
        f"**Purpose:** {report.project_purpose}",
        "",
        f"**Structure Summary:** {report.project_structure_summary}",
        "",
        "**Technology Stack:** "
        + (", ".join(report.detected_technology_stack) if report.detected_technology_stack else "None detected"),
        "",
        "### Implemented Features",
    ]
    if report.implemented_features:
        lines.extend(f"- {item}" for item in report.implemented_features)
    else:
        lines.append("- None documented.")

    lines.extend(["", "### Potentially Incomplete Features"])
    if report.potentially_incomplete_features:
        lines.extend(f"- {item}" for item in report.potentially_incomplete_features)
    else:
        lines.append("- None identified.")

    lines.extend(["", "## Development Timeline"])
    if report.development_timeline:
        for ev in report.development_timeline:
            sha = f" (`{ev.commit_sha}`)" if ev.commit_sha else ""
            lines.append(f"- **{ev.date}**{sha}: {ev.summary}")
    else:
        lines.append("- No commit timeline available.")

    lines.extend(["", "## Technical Findings"])
    if report.technical_findings:
        for finding in report.technical_findings:
            lines.append(
                f"### [{finding.severity.upper()}] {finding.title} ({finding.status})"
            )
            lines.append(finding.description)
            if finding.evidence:
                lines.append("Evidence:")
                lines.extend(f"- {_format_evidence_ref(ev)}" for ev in finding.evidence)
            lines.append("")
    else:
        lines.append("- No technical findings recorded.")

    lines.extend(["", "## Prioritized Recovery Roadmap"])
    if report.prioritized_recovery_roadmap:
        for idx, task in enumerate(report.prioritized_recovery_roadmap, start=1):
            lines.append(f"### {idx}. [{task.priority.upper()}] {task.title}")
            lines.append(f"**Reason:** {task.reason}")
            if task.related_evidence:
                lines.append("Related Evidence:")
                lines.extend(f"- {_format_evidence_ref(ev)}" for ev in task.related_evidence)
            lines.append("")
    else:
        lines.append("- No recovery tasks generated.")

    lines.extend(["", "## Limitations"])
    lines.append("### Current Project Limitations")
    if report.current_project_limitations:
        lines.extend(f"- {item}" for item in report.current_project_limitations)
    else:
        lines.append("- None recorded.")

    lines.extend(["", "### Investigation Limitations"])
    if report.investigation_limitations:
        lines.extend(f"- {item}" for item in report.investigation_limitations)
    else:
        lines.append("- None recorded.")

    return "\n".join(lines).strip() + "\n"


def report_to_json(report: InvestigationReport) -> str:
    """Serialize an InvestigationReport into formatted JSON."""
    return report.model_dump_json(indent=2)


def render_project_overview(report: InvestigationReport) -> None:
    """Render the Project Overview section."""
    st.subheader("Project Overview")
    status_bg = "#DCFCE7" if report.status == "completed" else ("#FEF3C7" if report.status == "partial" else "#FEE2E2")
    st.markdown(
        f'<div class="nb-card">'
        f'{_badge_html(f"Status: {report.status}", bg=status_bg)}'
        f'{_badge_html(f"Tool Calls: {report.tool_calls_executed}", bg="#F5F5F0")}'
        f'<h3 style="margin:0.45rem 0 0.25rem 0;">{html.escape(report.project_name)}</h3>'
        f'<p style="margin:0 0 0.5rem 0;">{html.escape(report.project_purpose)}</p>'
        f'<p class="nb-muted" style="margin:0;">{html.escape(report.project_structure_summary)}</p>'
        f"</div>",
        unsafe_allow_html=True,
    )

    if report.detected_technology_stack:
        chips = "".join(f'<span class="nb-chip">{html.escape(tech)}</span>' for tech in report.detected_technology_stack)
        st.markdown(f"**Technology Stack**<br>{chips}", unsafe_allow_html=True)
    else:
        st.caption("Technology Stack: None detected.")

    col1, col2 = st.columns(2)
    with col1:
        st.markdown("**Implemented Functionality**")
        if report.implemented_features:
            for feat in report.implemented_features:
                st.markdown(f"- {feat}")
        else:
            st.caption("None documented.")

    with col2:
        st.markdown("**Potentially Incomplete Features**")
        if report.potentially_incomplete_features:
            for feat in report.potentially_incomplete_features:
                st.markdown(f"- {feat}")
        else:
            st.caption("None identified.")


def render_development_timeline(report: InvestigationReport) -> None:
    """Render the chronological Git development timeline."""
    st.subheader("Development Timeline")
    if not report.development_timeline:
        st.caption("No Git commit history available for this repository.")
        return

    for event in report.development_timeline:
        sha_badge = _badge_html(event.commit_sha[:10], bg="#E5E7EB") if event.commit_sha else ""
        st.markdown(
            f'<div class="nb-card" style="padding:0.55rem 0.85rem;margin-bottom:0.45rem;">'
            f'{_badge_html(event.date, bg="#FFDC58")}{sha_badge}'
            f'<span>{html.escape(event.summary)}</span>'
            f"</div>",
            unsafe_allow_html=True,
        )


def render_technical_findings(report: InvestigationReport) -> None:
    """Render technical findings with severity, confirmation status, and evidence."""
    st.subheader("Technical Findings")
    if not report.technical_findings:
        st.caption("No technical findings recorded.")
        return

    for finding in report.technical_findings:
        bg, fg = _SEVERITY_STYLES.get(finding.severity, ("#F3F4F6", "#374151"))
        status_bg = "#DCFCE7" if finding.status == "confirmed" else "#FEF3C7"
        st.markdown(
            f'<div class="nb-card">'
            f'{_badge_html(finding.severity, bg=bg, fg=fg)}'
            f'{_badge_html(finding.status, bg=status_bg)}'
            f'<strong>{html.escape(finding.title)}</strong>'
            f'<p style="margin:0.4rem 0 0 0;">{html.escape(finding.description)}</p>'
            f"</div>",
            unsafe_allow_html=True,
        )
        if finding.evidence:
            for ev in finding.evidence:
                st.markdown(f"&nbsp;&nbsp;&nbsp;&nbsp;• {_format_evidence_ref(ev)}")


def render_recovery_roadmap(report: InvestigationReport) -> None:
    """Render prioritized recovery tasks."""
    st.subheader("Recovery Roadmap")
    if not report.prioritized_recovery_roadmap:
        st.caption("No recovery tasks generated.")
        return

    for idx, task in enumerate(report.prioritized_recovery_roadmap, start=1):
        bg, fg = _SEVERITY_STYLES.get(task.priority, ("#F3F4F6", "#374151"))
        st.markdown(
            f'<div class="nb-card">'
            f'{_badge_html(f"#{idx}", bg="#FFDC58")}'
            f'{_badge_html(f"Priority: {task.priority}", bg=bg, fg=fg)}'
            f'<strong>{html.escape(task.title)}</strong>'
            f'<p style="margin:0.4rem 0 0 0;"><strong>Reason:</strong> {html.escape(task.reason)}</p>'
            f"</div>",
            unsafe_allow_html=True,
        )
        if task.related_evidence:
            for ev in task.related_evidence:
                st.markdown(f"&nbsp;&nbsp;&nbsp;&nbsp;• {_format_evidence_ref(ev)}")

    if report.current_project_limitations or report.investigation_limitations:
        col1, col2 = st.columns(2)
        with col1:
            st.markdown("**Current Project Limitations**")
            for item in report.current_project_limitations:
                st.markdown(f"- {item}")
        with col2:
            st.markdown("**Investigation Limitations**")
            for item in report.investigation_limitations:
                st.markdown(f"- {item}")


def render_investigation_logs(tool_logs: List[Dict[str, Any]], report: InvestigationReport) -> None:
    """Render expandable tool execution history and evidence references."""
    with st.expander("Investigation Logs & Evidence References", expanded=False):
        st.markdown("**Tool Execution History**")
        if tool_logs:
            for entry in tool_logs:
                step = entry.get("step", "?")
                name = entry.get("tool_name", "unknown")
                status = entry.get("status", "unknown")
                summary = entry.get("summary", "")
                st.markdown(f"- **Step {step}** `{name}` (`{status}`): {summary}")
        else:
            st.caption(f"Total tool calls recorded: {report.tool_calls_executed}")

        if report.evidence_references:
            st.markdown("**Collected Evidence References**")
            for ev in report.evidence_references:
                st.markdown(f"- {_format_evidence_ref(ev)}")


def render_report_exports(report: InvestigationReport) -> None:
    """Render Markdown and JSON report download buttons."""
    st.subheader("Export Report")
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
