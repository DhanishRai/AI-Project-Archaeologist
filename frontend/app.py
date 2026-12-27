"""Streamlit application with Neo-Brutalist landing page and 10-section dashboard."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Dict, List

import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.agent import investigate_repository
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

NAV_SECTIONS = [
    "Overview",
    "Tech Stack",
    "Repository Explorer",
    "Issues & Loopholes",
    "Development History",
    "Improvements",
    "Feature Suggestions",
    "Recovery Roadmap",
    "Agent Activity",
    "Export Report",
]

st.set_page_config(
    page_title="AI Project Archaeologist",
    layout="wide",
    initial_sidebar_state="expanded",
)

inject_neobrutalist_styles()


def _init_session_state() -> None:
    defaults: Dict[str, Any] = {
        "page": "landing",
        "nav_section": "Overview",
        "investigation_status": "Idle",
        "investigation_report": None,
        "tool_logs": [],
        "repo_metadata": None,
        "error_message": None,
        "repo_url_input": "",
    }
    for key, val in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = val


def _clear_investigation(service: RepositoryService) -> None:
    meta = st.session_state.get("repo_metadata")
    if meta is not None and getattr(meta, "local_path", None) is not None:
        try:
            service.cleanup_workspace(meta.local_path)
        except Exception:
            pass

    st.session_state.investigation_status = "Idle"
    st.session_state.investigation_report = None
    st.session_state.tool_logs = []
    st.session_state.repo_metadata = None
    st.session_state.error_message = None


_init_session_state()
service = RepositoryService()

if st.session_state.page == "landing":
    render_landing_page()
    st.stop()

with st.sidebar:
    st.title("AI Project Archaeologist")
    if st.button("Back to Home", type="secondary", use_container_width=True):
        st.session_state.page = "landing"
        st.rerun()

    st.divider()
    repo_url = st.text_input(
        "GitHub Repository URL",
        key="repo_url_input",
        placeholder="https://github.com/owner/repository",
    )

    investigate_clicked = st.button("Investigate Repository", type="primary", use_container_width=True)
    clear_clicked = st.button("Clear Investigation", type="secondary", use_container_width=True)

    st.markdown(f"**Status:** `{st.session_state.investigation_status}`")
    st.divider()

    selected_section = st.radio(
        "Navigation",
        options=NAV_SECTIONS,
        key="nav_section",
    )

if clear_clicked:
    _clear_investigation(service)
    st.rerun()

if investigate_clicked:
    st.session_state.error_message = None
    st.session_state.investigation_report = None
    st.session_state.tool_logs = []

    if not repo_url.strip():
        st.session_state.investigation_status = "Error"
        st.session_state.error_message = "Enter a public HTTPS GitHub repository URL."
    else:
        progress_box = st.status("Validating repository...", expanded=True)
        tool_logs: List[Dict[str, Any]] = []
        seen_stages: set[str] = set()

        def _write_stage(stage: str) -> None:
            if stage not in seen_stages:
                seen_stages.add(stage)
                progress_box.update(label=stage, state="running")
                progress_box.write(f"**Stage:** {stage}")

        try:
            st.session_state.investigation_status = "Validating"
            _write_stage("Validating repository")
            _write_stage("Cloning repository")
            st.session_state.investigation_status = "Cloning"

            clone_result = service.clone_repository(repo_url)
            if not clone_result.success or clone_result.metadata is None:
                st.session_state.investigation_status = "Error"
                st.session_state.error_message = clone_result.error or "Failed to clone repository."
                progress_box.update(label="Repository clone failed", state="error", expanded=True)
            else:
                meta = clone_result.metadata
                st.session_state.repo_metadata = meta
                progress_box.write(
                    f"Cloned `{meta.owner}/{meta.name}` (branch: `{meta.default_branch or 'unknown'}`)."
                )

                def _on_progress(event: Dict[str, Any]) -> None:
                    kind = event.get("event")
                    if kind == "stage":
                        _write_stage(str(event.get("stage", "")))
                    elif kind == "tool_start":
                        progress_box.write(
                            f"Step {event.get('step')}: `{event.get('agent')}` running `{event.get('tool_name')}`..."
                        )
                    elif kind == "tool_end":
                        step = event.get("step")
                        agent_name = event.get("agent", "investigation_agent")
                        name = event.get("tool_name")
                        status = event.get("status")
                        summary = event.get("summary", "")
                        tool_logs.append({
                            "step": step,
                            "agent": agent_name,
                            "tool_name": name,
                            "status": status,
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

                st.session_state.investigation_report = report
                st.session_state.tool_logs = tool_logs
                st.session_state.investigation_status = report.status.capitalize()

                box_state = "complete" if report.status == "completed" else "error"
                progress_box.update(
                    label=f"Investigation {report.status} ({report.tool_calls_executed} tool call(s))",
                    state=box_state,
                    expanded=False,
                )
        except Exception as exc:
            st.session_state.investigation_status = "Error"
            st.session_state.error_message = f"Application error during investigation: {exc}"
            progress_box.update(label="Investigation failed", state="error", expanded=True)

if st.session_state.error_message:
    st.error(f"Application Error: {st.session_state.error_message}")

report = st.session_state.investigation_report
if report is None and not st.session_state.error_message:
    st.markdown(
        '<div class="nb-card">'
        "<strong>Ready to investigate</strong><br>"
        '<span class="nb-muted">Enter a public HTTPS GitHub repository URL in the sidebar and click '
        "<strong>Investigate Repository</strong>.</span>"
        "</div>",
        unsafe_allow_html=True,
    )
elif report is not None:
    if report.status != "completed" and report.investigation_limitations:
        st.error("Application / Investigation Notice: " + " | ".join(report.investigation_limitations[:2]))

    section_renderers = {
        "Overview": lambda: render_overview_section(report),
        "Tech Stack": lambda: render_tech_stack_section(report),
        "Repository Explorer": lambda: render_repository_explorer_section(report),
        "Issues & Loopholes": lambda: render_issues_and_loopholes_section(report),
        "Development History": lambda: render_development_history_section(report),
        "Improvements": lambda: render_improvements_section(report),
        "Feature Suggestions": lambda: render_feature_suggestions_section(report),
        "Recovery Roadmap": lambda: render_recovery_roadmap_section(report),
        "Agent Activity": lambda: render_agent_activity_section(st.session_state.tool_logs, report),
        "Export Report": lambda: render_export_report_section(report),
    }
    section_renderers[selected_section]()
