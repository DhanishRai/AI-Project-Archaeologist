"""Streamlit frontend for AI Project Archaeologist."""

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
    render_development_timeline,
    render_investigation_logs,
    render_project_overview,
    render_recovery_roadmap,
    render_report_exports,
    render_technical_findings,
)

st.set_page_config(
    page_title="AI Project Archaeologist",
    layout="wide",
    initial_sidebar_state="expanded",
)

inject_neobrutalist_styles()


def _init_session_state() -> None:
    defaults: Dict[str, Any] = {
        "investigation_status": "Idle",
        "investigation_report": None,
        "tool_logs": [],
        "activity_feed": [],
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
    st.session_state.activity_feed = []
    st.session_state.repo_metadata = None
    st.session_state.error_message = None


_init_session_state()
service = RepositoryService()

with st.sidebar:
    st.title("AI Project Archaeologist")
    st.caption("Evidence-based recovery analysis for unfinished repositories.")
    st.divider()

    repo_url = st.text_input(
        "GitHub Repository URL",
        key="repo_url_input",
        placeholder="https://github.com/owner/repository",
    )

    start_clicked = st.button("Start Investigation", type="primary", use_container_width=True)
    clear_clicked = st.button("Clear Investigation", type="secondary", use_container_width=True)

    st.divider()
    st.markdown(f"**Status:** `{st.session_state.investigation_status}`")

if clear_clicked:
    _clear_investigation(service)
    st.rerun()

if start_clicked:
    st.session_state.error_message = None
    st.session_state.investigation_report = None
    st.session_state.tool_logs = []
    st.session_state.activity_feed = []

    if not repo_url.strip():
        st.session_state.investigation_status = "Error"
        st.session_state.error_message = "Enter a public HTTPS GitHub repository URL."
    else:
        progress_box = st.status("Running repository investigation...", expanded=True)
        activity_lines: List[str] = []
        tool_logs: List[Dict[str, Any]] = []

        def _record_activity(message: str) -> None:
            activity_lines.append(message)
            progress_box.write(message)

        try:
            st.session_state.investigation_status = "Cloning"
            _record_activity(f"Validating and cloning `{repo_url.strip()}`...")
            clone_result = service.clone_repository(repo_url)

            if not clone_result.success or clone_result.metadata is None:
                st.session_state.investigation_status = "Error"
                st.session_state.error_message = clone_result.error or "Failed to clone repository."
                progress_box.update(label="Repository clone failed", state="error", expanded=True)
            else:
                meta = clone_result.metadata
                st.session_state.repo_metadata = meta
                _record_activity(
                    f"Cloned `{meta.owner}/{meta.name}` (branch: `{meta.default_branch or 'unknown'}`)."
                )

                def _on_progress(event: Dict[str, Any]) -> None:
                    kind = event.get("event")
                    if kind == "initialized":
                        _record_activity(f"Initialized investigation for `{event.get('repository')}`.")
                    elif kind == "tool_start":
                        step = event.get("step")
                        name = event.get("tool_name")
                        _record_activity(f"Step {step}: Executing `{name}`...")
                    elif kind == "tool_end":
                        step = event.get("step")
                        name = event.get("tool_name")
                        status = event.get("status")
                        summary = event.get("summary", "")
                        tool_logs.append({
                            "step": step,
                            "tool_name": name,
                            "status": status,
                            "summary": summary,
                        })
                        if status in {"error", "blocked"}:
                            _record_activity(f"Step {step}: `{name}` finished with `{status}` — {summary}")
                        else:
                            _record_activity(f"Step {step}: `{name}` completed ({status}).")
                    elif kind == "generating_report":
                        _record_activity("Generating structured investigation report...")
                    elif kind == "error":
                        _record_activity(f"Agent error: {event.get('detail')}")

                st.session_state.investigation_status = "Investigating"
                try:
                    report = investigate_repository(meta, progress_callback=_on_progress)
                finally:
                    try:
                        cleaned = service.cleanup_workspace(meta.local_path)
                        if cleaned:
                            _record_activity("Cleaned up temporary cloned workspace.")
                    except Exception as cleanup_exc:
                        _record_activity(f"Workspace cleanup warning: {cleanup_exc}")

                st.session_state.investigation_report = report
                st.session_state.tool_logs = tool_logs
                st.session_state.activity_feed = activity_lines
                st.session_state.investigation_status = report.status.capitalize()

                box_state = "complete" if report.status == "completed" else "error"
                progress_box.update(
                    label=f"Investigation {report.status} ({report.tool_calls_executed} tool call(s))",
                    state=box_state,
                    expanded=False,
                )
        except Exception as exc:
            st.session_state.investigation_status = "Error"
            st.session_state.error_message = f"Unexpected investigation error: {exc}"
            progress_box.update(label="Investigation failed", state="error", expanded=True)

if st.session_state.error_message:
    st.error(st.session_state.error_message)

report = st.session_state.investigation_report
if report is None and not st.session_state.error_message:
    st.markdown(
        '<div class="nb-card">'
        "<strong>Ready to investigate</strong><br>"
        '<span class="nb-muted">Enter a public HTTPS GitHub repository URL in the sidebar and click '
        "<strong>Start Investigation</strong>.</span>"
        "</div>",
        unsafe_allow_html=True,
    )
elif report is not None:
    if report.status != "completed" and report.investigation_limitations:
        st.warning(" | ".join(report.investigation_limitations[:2]))

    render_project_overview(report)
    st.divider()
    render_development_timeline(report)
    st.divider()
    render_technical_findings(report)
    st.divider()
    render_recovery_roadmap(report)
    st.divider()
    render_investigation_logs(st.session_state.tool_logs, report)
    st.divider()
    render_report_exports(report)
