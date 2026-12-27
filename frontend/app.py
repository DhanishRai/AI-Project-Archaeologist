"""Streamlit application with Neo-Brutalist landing page, grouped sidebar nav, and 10-section dashboard."""

from __future__ import annotations

import html
import sys
from pathlib import Path
from typing import Any, Dict, List

import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.agent import investigate_repository
from backend.schemas import InvestigationReport
from backend.services.repository_service import RepositoryService
from frontend.components import (
    inject_neobrutalist_styles,
    render_agent_activity_section,
    render_development_history_section,
    render_export_report_section,
    render_feature_suggestions_section,
    render_improvements_section,
    render_issues_and_loopholes_section,
    render_overview_section,
    render_recovery_roadmap_section,
    render_repository_explorer_section,
    render_tech_stack_section,
)
from frontend.landing import render_landing_page

NAV_GROUPS: List[tuple[str, List[tuple[str, str]]]] = [
    (
        "INVESTIGATION",
        [
            ("Overview", "▸ Overview"),
            ("Tech Stack", "▸ Tech Stack"),
            ("Repository Explorer", "▸ Repository Explorer"),
        ],
    ),
    (
        "ANALYSIS",
        [
            ("Issues & Loopholes", "▸ Issues & Loopholes"),
            ("Development History", "▸ Development History"),
            ("Improvements", "▸ Improvements"),
            ("Feature Suggestions", "▸ Feature Suggestions"),
        ],
    ),
    (
        "WORKSPACE",
        [
            ("Recovery Roadmap", "▸ Recovery Roadmap"),
            ("Agent Activity", "▸ Agent Activity"),
            ("Export Report", "▸ Export Report"),
        ],
    ),
]

st.set_page_config(
    page_title="AI Project Archaeologist",
    layout="wide",
    initial_sidebar_state="expanded",
)


def _init_session_state() -> None:
    defaults: Dict[str, Any] = {
        "page": "landing",
        "theme_mode": "light",
        "nav_section": "Overview",
        "repo_url_input": "",
        "investigated_repo_url": None,
        "investigation_status": "Idle",
        "investigation_report": None,
        "investigation_findings": [],
        "improvement_recommendations": [],
        "roadmap": [],
        "detected_tech_stack": [],
        "repository_structure": {},
        "git_history": [],
        "tool_logs": [],
        "repo_metadata": None,
        "error_message": None,
    }
    for key, val in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = val


def _store_report_in_state(report: InvestigationReport, tool_logs: List[Dict[str, Any]], repo_url: str) -> None:
    st.session_state.investigated_repo_url = repo_url
    st.session_state.investigation_report = report
    st.session_state.investigation_findings = list(report.detailed_issues) or list(report.technical_findings)
    st.session_state.improvement_recommendations = (
        list(report.categorized_improvements.essential)
        + list(report.categorized_improvements.security)
        + list(report.categorized_improvements.architecture)
        + list(report.categorized_improvements.code_quality)
    )
    st.session_state.roadmap = list(report.roadmap_phases) or list(report.prioritized_recovery_roadmap)
    st.session_state.detected_tech_stack = list(report.detected_technology_stack)
    st.session_state.repository_structure = {
        "summary": report.project_structure_summary,
        "directory_count": report.directory_count,
        "file_count": report.file_count,
        "important_folders": report.important_folders,
        "entry_points": report.entry_points,
        "files_preview": report.files_preview,
    }
    st.session_state.git_history = list(report.development_timeline)
    st.session_state.tool_logs = tool_logs
    st.session_state.investigation_status = report.status.capitalize()
    st.session_state.nav_section = "Overview"


def _clear_investigation(service: RepositoryService) -> None:
    meta = st.session_state.get("repo_metadata")
    if meta is not None and getattr(meta, "local_path", None) is not None:
        try:
            service.cleanup_workspace(meta.local_path)
        except Exception:
            pass

    st.session_state.nav_section = "Overview"
    st.session_state.investigated_repo_url = None
    st.session_state.investigation_status = "Idle"
    st.session_state.investigation_report = None
    st.session_state.investigation_findings = []
    st.session_state.improvement_recommendations = []
    st.session_state.roadmap = []
    st.session_state.detected_tech_stack = []
    st.session_state.repository_structure = {}
    st.session_state.git_history = []
    st.session_state.tool_logs = []
    st.session_state.repo_metadata = None
    st.session_state.error_message = None


def _run_investigation_flow(repo_url: str, service: RepositoryService) -> None:
    st.session_state.error_message = None
    st.session_state.investigation_report = None
    st.session_state.tool_logs = []

    cleaned_url = repo_url.strip()
    if not cleaned_url:
        st.session_state.investigation_status = "Error"
        st.session_state.error_message = "Please enter a public HTTPS GitHub repository URL."
        return

    progress_box = st.status("Validating repository...", expanded=True)
    tool_logs: List[Dict[str, Any]] = []
    seen_stages: set[str] = set()

    def _write_stage(stage: str) -> None:
        if stage and stage not in seen_stages:
            seen_stages.add(stage)
            progress_box.update(label=stage, state="running")
            progress_box.write(f"**Stage:** {stage}")

    try:
        st.session_state.investigation_status = "Validating"
        _write_stage("Validating repository")
        _write_stage("Cloning repository")
        st.session_state.investigation_status = "Cloning"

        clone_result = service.clone_repository(cleaned_url)
        if not clone_result.success or clone_result.metadata is None:
            st.session_state.investigation_status = "Error"
            st.session_state.error_message = clone_result.error or "Failed to clone repository."
            progress_box.update(label="Repository clone failed", state="error", expanded=True)
            return

        meta = clone_result.metadata
        st.session_state.repo_metadata = meta
        progress_box.write(f"Cloned `{meta.owner}/{meta.name}` (branch: `{meta.default_branch or 'unknown'}`).")
        _write_stage("Investigation Agent running")

        def _on_progress(event: Dict[str, Any]) -> None:
            kind = event.get("event")
            if kind == "stage":
                stage_text = str(event.get("stage", ""))
                if event.get("agent") == "improvement_agent" and "Reviewing" in stage_text:
                    _write_stage("Improvement Agent running")
                _write_stage(stage_text)
            elif kind == "tool_start":
                progress_box.write(
                    f"Step {event.get('step')}: `{event.get('agent')}` executing `{event.get('tool_name')}`..."
                )
            elif kind == "tool_end":
                step = event.get("step")
                agent_name = event.get("agent", "investigation_agent")
                name = event.get("tool_name")
                status = event.get("status")
                duration_ms = event.get("duration_ms")
                summary = event.get("summary", "")
                tool_logs.append({
                    "step": step,
                    "agent": agent_name,
                    "tool_name": name,
                    "status": status,
                    "duration_ms": duration_ms,
                    "summary": summary,
                })
                progress_box.write(f"Step {step}: `{name}` finished (`{status}`).")
            elif kind == "error":
                progress_box.write(f"Application error ({event.get('agent')}): {event.get('detail')}")

        st.session_state.investigation_status = "Investigating"
        try:
            report = investigate_repository(meta, progress_callback=_on_progress)
        finally:
            try:
                if service.cleanup_workspace(meta.local_path):
                    progress_box.write("Cleaned up temporary repository workspace.")
            except Exception as cleanup_exc:
                progress_box.write(f"Workspace cleanup warning: {cleanup_exc}")

        _store_report_in_state(report, tool_logs, cleaned_url)
        if report.status == "failed":
            st.session_state.error_message = (
                " | ".join(report.investigation_limitations[:2])
                if report.investigation_limitations
                else "Investigation failed."
            )

        box_state = "complete" if report.status == "completed" else "error"
        progress_box.update(
            label=f"Investigation {report.status} ({report.tool_calls_executed} tool call(s))",
            state=box_state,
            expanded=False,
        )
        st.rerun()
    except Exception as exc:
        st.session_state.investigation_status = "Error"
        st.session_state.error_message = f"Application error during investigation: {exc}"
        progress_box.update(label="Investigation failed", state="error", expanded=True)


_init_session_state()
inject_neobrutalist_styles(st.session_state.theme_mode)
service = RepositoryService()


def _render_theme_toggle(key_suffix: str) -> None:
    is_dark = st.session_state.theme_mode == "dark"
    label = "☀️ Light Theme" if is_dark else "🌙 Dark Theme"
    if st.button(label, type="secondary", key=f"theme_toggle_{key_suffix}"):
        st.session_state.theme_mode = "light" if is_dark else "dark"
        st.rerun()


if st.session_state.page == "landing":
    _, top_toggle_col = st.columns([5, 1])
    with top_toggle_col:
        _render_theme_toggle("landing")
    render_landing_page(st.session_state.theme_mode)
    st.stop()

current_report: InvestigationReport | None = st.session_state.investigation_report

with st.sidebar:
    st.title("AI Project Archaeologist")
    if st.button("← Back to Home", type="secondary", use_container_width=True, key="nav_back_home"):
        st.session_state.page = "landing"
        st.rerun()

    st.divider()

    for group_title, items in NAV_GROUPS:
        st.markdown(f'<div class="nb-nav-group">{group_title}</div>', unsafe_allow_html=True)
        for section_name, label in items:
            is_active = st.session_state.nav_section == section_name
            is_disabled = current_report is None and section_name not in {"Overview", "Agent Activity"}
            if st.button(
                label,
                key=f"nav_btn_{section_name}",
                type="primary" if is_active else "secondary",
                disabled=is_disabled,
                use_container_width=True,
            ):
                st.session_state.nav_section = section_name
                st.rerun()

active_section = st.session_state.nav_section
repo_label = st.session_state.investigated_repo_url or "None"
hdr_col, toggle_col = st.columns([4.8, 1.2], vertical_alignment="center")
with hdr_col:
    st.markdown(
        f'<div class="nb-top-header">'
        f'<div><strong style="font-size:1.35rem;">{html.escape(active_section)}</strong></div>'
        f'<div class="nb-muted"><strong>Repository:</strong> <code>{html.escape(repo_label)}</code> &nbsp;|&nbsp; '
        f'<strong>Status:</strong> <code>{html.escape(st.session_state.investigation_status)}</code></div>'
        f"</div>",
        unsafe_allow_html=True,
    )
with toggle_col:
    _render_theme_toggle("dashboard")

col_url, col_go, col_clear = st.columns([3.5, 1.3, 1.1], vertical_alignment="bottom")
with col_url:
    repo_url = st.text_input(
        "GitHub Repository URL",
        key="repo_url_input",
        placeholder="https://github.com/owner/repository",
    )
with col_go:
    investigate_clicked = st.button(
        "Investigate Repository",
        type="primary",
        use_container_width=True,
        key="main_investigate",
    )
with col_clear:
    clear_clicked = st.button(
        "Clear Investigation",
        type="secondary",
        use_container_width=True,
        key="main_clear",
    )

if clear_clicked:
    _clear_investigation(service)
    st.rerun()

if investigate_clicked:
    _run_investigation_flow(repo_url, service)

if st.session_state.error_message:
    st.error(f"Application Error: {st.session_state.error_message}")
    if st.button("Retry Investigation", type="primary", key="retry_investigation_btn"):
        _run_investigation_flow(st.session_state.repo_url_input, service)

report = st.session_state.investigation_report
if report is None:
    if not st.session_state.error_message:
        st.markdown(
            '<div class="nb-card">'
            "<strong>Start a Repository Investigation</strong>"
            '<p class="nb-muted" style="margin:0.35rem 0 0 0;">'
            "Paste a public HTTPS GitHub URL above and click "
            "<strong>Investigate Repository</strong>. All analysis sections unlock once the investigation finishes."
            "</p></div>",
            unsafe_allow_html=True,
        )
else:
    if report.status == "partial" and report.investigation_limitations:
        st.warning("Partial Investigation Notice: " + " | ".join(report.investigation_limitations[:2]))

    section_renderers = {
        "Overview": lambda: render_overview_section(report),
        "Tech Stack": lambda: render_tech_stack_section(report),
        "Repository Explorer": lambda: render_repository_explorer_section(report, st.session_state.theme_mode),
        "Issues & Loopholes": lambda: render_issues_and_loopholes_section(report),
        "Development History": lambda: render_development_history_section(report),
        "Improvements": lambda: render_improvements_section(report),
        "Feature Suggestions": lambda: render_feature_suggestions_section(report),
        "Recovery Roadmap": lambda: render_recovery_roadmap_section(report),
        "Agent Activity": lambda: render_agent_activity_section(st.session_state.tool_logs, report),
        "Export Report": lambda: render_export_report_section(report),
    }
    section_renderers[active_section]()
