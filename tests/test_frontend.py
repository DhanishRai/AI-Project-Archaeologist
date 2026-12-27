"""Automated tests for Neo-Brutalist landing page, 10-section dashboard, and exports."""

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
    IssueDetail,
    RecoveryTask,
    RepositoryMetadata,
    RoadmapPhase,
    TechnicalFinding,
    TechnologyItem,
    TimelineEvent,
)
from frontend.components import report_to_json, report_to_markdown


def _sample_report() -> InvestigationReport:
    return InvestigationReport(
        status="completed",
        project_name="demo-repo",
        project_purpose="A prototype task runner.",
        problem_solved="Automates recurring background jobs.",
        how_it_works="Reads tasks and runs workers.",
        target_users="Developers",
        development_stage="Prototype",
        detected_technology_stack=["Python", "Streamlit"],
        technologies=[TechnologyItem(name="Python", category="Language", purpose="Core runtime")],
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
        detailed_issues=[
            IssueDetail(
                problem="Stubbed worker function",
                simple_explanation="The background worker function is not written yet.",
                why_it_matters="Jobs cannot run until it is implemented.",
                evidence=[EvidenceReference(source="worker.py", line=10, detail="raise NotImplementedError")],
                recommended_solution="Implement the job execution logic in run_worker().",
                priority="high",
                status="confirmed",
            )
        ],
        evidence_references=[EvidenceReference(source="worker.py", line=10, detail="raise NotImplementedError")],
        current_project_limitations=["Worker logic not implemented."],
        roadmap_phases=[
            RoadmapPhase(
                phase_number=1,
                title="Complete Core Worker",
                objective="Make background jobs run.",
                tasks=["Implement run_worker()"],
                relevant_files=["worker.py"],
                reason="Core execution path is stubbed.",
                priority="critical",
                difficulty="medium",
                expected_outcome="Jobs execute reliably.",
            )
        ],
        prioritized_recovery_roadmap=[
            RecoveryTask(
                title="Implement run_worker()",
                reason="Core execution path is stubbed.",
                priority="critical",
                related_evidence=[EvidenceReference(source="worker.py", line=10, detail="raise NotImplementedError")],
            )
        ],
        investigation_limitations=["Shallow clone (depth=1)."],
        agent1_status="completed",
        agent2_status="completed",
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


def test_landing_page_navigation_and_invalid_url() -> None:
    at = AppTest.from_file(str(PROJECT_ROOT / "frontend" / "app.py")).run()
    assert not at.exception
    assert at.session_state["page"] == "landing"

    at.button(key="landing_get_started").click().run()
    assert not at.exception
    assert at.session_state["page"] == "dashboard"
    assert at.session_state["investigation_status"] == "Idle"

    at.sidebar.text_input(key="repo_url_input").set_value("/local/path/not-allowed")
    at.sidebar.button[1].click().run()

    assert not at.exception
    assert at.session_state["investigation_status"] == "Error"
    assert len(at.error) >= 1


def test_app_full_workflow_navigation_and_cleanup(tmp_path: Path) -> None:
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
            progress_callback({"event": "stage", "stage": "Understanding project structure"})
            progress_callback({"event": "tool_start", "step": 1, "agent": "investigation_agent", "tool_name": "repository_scanner"})
            progress_callback({
                "event": "tool_end",
                "step": 1,
                "agent": "investigation_agent",
                "tool_name": "repository_scanner",
                "status": "success",
                "summary": "Scanned 2 files.",
            })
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
        at.button(key="landing_get_started").click().run()
        at.sidebar.text_input(key="repo_url_input").set_value("https://github.com/octocat/demo-repo")
        at.sidebar.button[1].click().run()

        assert not at.exception
        assert at.session_state["investigation_status"] == "Completed"
        assert at.session_state["investigation_report"].project_name == "demo-repo"
        assert len(at.session_state["tool_logs"]) == 1
        assert mock_investigate.call_count == 1
        assert mock_cleanup.call_count == 1

        # Navigate across dashboard sections without re-triggering Gemini.
        for section in ("Tech Stack", "Issues & Loopholes", "Recovery Roadmap", "Agent Activity", "Export Report"):
            at.sidebar.radio(key="nav_section").set_value(section).run()
            assert not at.exception
            assert mock_investigate.call_count == 1

        # Click Clear Investigation.
        at.sidebar.button[2].click().run()
        assert at.session_state["investigation_status"] == "Idle"
        assert at.session_state["investigation_report"] is None
