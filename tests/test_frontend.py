"""Automated tests for Streamlit frontend rendering, state, and report exports."""

import json
import sys
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.schemas import (
    CloneResult,
    EvidenceReference,
    InvestigationReport,
    RecoveryTask,
    RepositoryMetadata,
    TechnicalFinding,
    TimelineEvent,
)
from frontend.components import report_to_json, report_to_markdown


def _sample_report() -> InvestigationReport:
    return InvestigationReport(
        status="completed",
        project_name="demo-repo",
        project_purpose="A prototype task runner.",
        detected_technology_stack=["Python", "Streamlit"],
        project_structure_summary="Contains app.py and requirements.txt.",
        implemented_features=["Basic UI shell"],
        potentially_incomplete_features=["Background worker"],
        development_timeline=[TimelineEvent(date="2026-12-26", commit_sha="abc1234", summary="Initial commit")],
        technical_findings=[
            TechnicalFinding(
                title="Stubbed worker function",
                description="run_worker() raises NotImplementedError.",
                status="confirmed",
                severity="high",
                evidence=[EvidenceReference(source="worker.py", line=10, detail="raise NotImplementedError")],
            )
        ],
        evidence_references=[EvidenceReference(source="worker.py", line=10, detail="raise NotImplementedError")],
        current_project_limitations=["Worker logic not implemented."],
        prioritized_recovery_roadmap=[
            RecoveryTask(
                title="Implement run_worker()",
                reason="Core execution path is stubbed.",
                priority="critical",
                related_evidence=[EvidenceReference(source="worker.py", line=10, detail="raise NotImplementedError")],
            )
        ],
        investigation_limitations=["Shallow clone (depth=1)."],
        tool_calls_executed=2,
    )


def test_report_exporters_produce_valid_markdown_and_json() -> None:
    report = _sample_report()

    md = report_to_markdown(report)
    assert "# Investigation Report: demo-repo" in md
    assert "Stubbed worker function" in md
    assert "Implement run_worker()" in md
    assert "`worker.py:10`" in md

    raw_json = report_to_json(report)
    parsed = json.loads(raw_json)
    assert parsed["project_name"] == "demo-repo"
    assert parsed["tool_calls_executed"] == 2


def test_app_initial_render_and_invalid_url() -> None:
    at = AppTest.from_file(str(PROJECT_ROOT / "frontend" / "app.py")).run()
    assert not at.exception
    assert at.session_state["investigation_status"] == "Idle"

    at.sidebar.text_input(key="repo_url_input").set_value("/local/path/not-allowed")
    at.sidebar.button[0].click().run()

    assert not at.exception
    assert at.session_state["investigation_status"] == "Error"
    assert len(at.error) >= 1


def test_app_full_workflow_preserves_state_and_cleans_workspace(tmp_path: Path) -> None:
    fake_repo = tmp_path / "demo_repo"
    fake_repo.mkdir()
    meta = RepositoryMetadata(
        url="https://github.com/octocat/demo-repo.git",
        owner="octocat",
        name="demo-repo",
        workspace_id="demo_repo_123",
        local_path=fake_repo,
        default_branch="main",
        latest_commit_sha="abc1234",
    )
    report = _sample_report()

    def _fake_investigate(_meta, progress_callback=None):
        if progress_callback:
            progress_callback({"event": "initialized", "repository": "demo-repo"})
            progress_callback({"event": "tool_start", "step": 1, "tool_name": "repository_scanner"})
            progress_callback({
                "event": "tool_end",
                "step": 1,
                "tool_name": "repository_scanner",
                "status": "success",
                "summary": "Scanned 2 files.",
            })
            progress_callback({"event": "generating_report", "tool_calls_executed": 1})
        return report

    with (
        patch(
            "backend.services.repository_service.RepositoryService.clone_repository",
            return_value=CloneResult(success=True, metadata=meta),
        ),
        patch(
            "backend.services.repository_service.RepositoryService.cleanup_workspace",
            return_value=True,
        ) as mock_cleanup,
        patch("backend.agent.investigate_repository", side_effect=_fake_investigate) as mock_investigate,
    ):
        at = AppTest.from_file(str(PROJECT_ROOT / "frontend" / "app.py")).run()
        at.sidebar.text_input(key="repo_url_input").set_value("https://github.com/octocat/demo-repo")
        at.sidebar.button[0].click().run()

        assert not at.exception
        assert at.session_state["investigation_status"] == "Completed"
        assert at.session_state["investigation_report"].project_name == "demo-repo"
        assert len(at.session_state["tool_logs"]) == 1
        assert mock_investigate.call_count == 1
        assert mock_cleanup.call_count == 1

        # Rerun without clicking Start Investigation again: should not re-call investigate_repository.
        at.run()
        assert mock_investigate.call_count == 1

        # Click Clear Investigation.
        at.sidebar.button[1].click().run()
        assert at.session_state["investigation_status"] == "Idle"
        assert at.session_state["investigation_report"] is None
