"""Regression tests for landing page, grouped sidebar nav, all 10 sections, filters, and state."""

import json
import sys
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.improvement_agent import _merge_deterministic_evidence
from backend.schemas import (
    CategorizedImprovements,
    CloneResult,
    EvidenceReference,
    FeatureSuggestion,
    InvestigationReport,
    IssueDetail,
    LoopholeItem,
    RecoveryTask,
    RepositoryMetadata,
    RoadmapPhase,
    TechnicalFinding,
    TechnologyItem,
    TimelineEvent,
)
from frontend.components import (
    _build_interactive_architecture_html,
    report_to_json,
    report_to_markdown,
)

ALL_SECTIONS = (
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
)


def _sample_report(name: str = "demo-repo") -> InvestigationReport:
    return InvestigationReport(
        status="completed",
        project_name=name,
        project_purpose="A prototype task runner.",
        problem_solved="Automates recurring background jobs.",
        how_it_works="Reads tasks and runs workers.",
        target_users="Developers",
        development_stage="Prototype",
        detected_technology_stack=["Python", "Streamlit"],
        technologies=[TechnologyItem(name="Python", category="Language", purpose="Core runtime")],
        project_structure_summary="Contains app.py and requirements.txt.",
        directory_count=2,
        file_count=3,
        important_folders=["src"],
        entry_points=["app.py"],
        files_preview=["README.md", "app.py", "src/worker.py"],
        implemented_features=["Basic UI shell"],
        potentially_incomplete_features=["Background worker"],
        development_timeline=[TimelineEvent(date="2026-12-26", commit_sha="abc1234", summary="Initial commit")],
        frequently_modified_files=["app.py (2 changes)"],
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
        loopholes_and_weaknesses=[
            LoopholeItem(
                category="Validation",
                title="Missing input validation",
                status="potential_weakness",
                severity="medium",
                simple_explanation="Task inputs are not checked before running.",
                why_it_matters="Bad inputs could cause unexpected crashes.",
                recommendation="Validate task fields with Pydantic.",
            )
        ],
        categorized_improvements=CategorizedImprovements(
            essential=["Implement run_worker()"],
            testing=["Add unit tests for worker.py"],
        ),
        feature_suggestions=[
            FeatureSuggestion(
                name="Retry failed tasks",
                description="Automatically retry transient failures.",
                usefulness="Prevents lost background jobs.",
                difficulty="medium",
                integration_location="src/worker.py",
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


def test_interactive_architecture_diagram_and_deterministic_populators() -> None:
    report = _sample_report()
    html_light = _build_interactive_architecture_html(report, theme_mode="light")
    html_dark = _build_interactive_architecture_html(report, theme_mode="dark")
    assert "demo-repo" in html_light
    assert "src/worker.py" in html_light
    assert "#FAF7F0" in html_light
    assert "#141416" in html_dark

    # Verify deterministic fallback populates Improvements, Feature Suggestions, and Roadmap Phases when LLM omits them.
    sparse = InvestigationReport(
        status="completed",
        project_name="sparse-repo",
        project_purpose="Test project",
        potentially_incomplete_features=["Add CLI flags"],
        detailed_issues=report.detailed_issues,
    )
    _merge_deterministic_evidence(sparse, repository_structure={"top_level_folders": ["src"], "entrypoint_candidates": ["app.py"]})
    assert len(sparse.categorized_improvements.essential) >= 1
    assert len(sparse.roadmap_phases) >= 1
    assert len(sparse.feature_suggestions) >= 1


def test_landing_page_navigation_and_invalid_url() -> None:
    at = AppTest.from_file(str(PROJECT_ROOT / "frontend" / "app.py")).run()
    assert not at.exception
    assert at.session_state["page"] == "landing"
    assert at.session_state["theme_mode"] == "light"

    # Toggle theme to dark on landing page
    at.button(key="theme_toggle_landing").click().run()
    assert not at.exception
    assert at.session_state["theme_mode"] == "dark"

    at.button(key="landing_get_started").click().run()
    assert not at.exception
    assert at.session_state["page"] == "dashboard"
    assert at.session_state["investigation_status"] == "Idle"

    # Toggle theme back to light on dashboard
    at.button(key="theme_toggle_dashboard").click().run()
    assert not at.exception
    assert at.session_state["theme_mode"] == "light"

    at.text_input(key="repo_url_input").set_value("/local/path/not-allowed")
    at.button(key="main_investigate").click().run()

    assert not at.exception
    assert at.session_state["investigation_status"] == "Error"
    assert len(at.error) >= 1


def test_app_all_10_sections_filters_clear_and_second_repo(tmp_path: Path) -> None:
    fake_repo = tmp_path / "demo_repo"
    fake_repo.mkdir()
    meta1 = RepositoryMetadata(
        url="https://github.com/octocat/demo-repo.git",
        owner="octocat",
        name="demo-repo",
        workspace_id="demo_repo_123",
        local_path=fake_repo,
        default_branch="main",
        latest_commit_sha="abc1234",
    )
    meta2 = RepositoryMetadata(
        url="https://github.com/octocat/second-repo.git",
        owner="octocat",
        name="second-repo",
        workspace_id="second_repo_456",
        local_path=fake_repo,
        default_branch="main",
        latest_commit_sha="def5678",
    )

    def _fake_investigate(meta, progress_callback=None):
        if progress_callback:
            progress_callback({"event": "stage", "stage": "Understanding project structure", "agent": "investigation_agent"})
            progress_callback({"event": "tool_start", "step": 1, "agent": "investigation_agent", "tool_name": "repository_scanner"})
            progress_callback({
                "event": "tool_end",
                "step": 1,
                "agent": "investigation_agent",
                "tool_name": "repository_scanner",
                "status": "success",
                "duration_ms": 12,
                "summary": "Scanned 3 files.",
            })
        return _sample_report(name=meta.name)

    with (
        patch(
            "backend.services.repository_service.RepositoryService.clone_repository",
            side_effect=[CloneResult(success=True, metadata=meta1), CloneResult(success=True, metadata=meta2)],
        ),
        patch(
            "backend.services.repository_service.RepositoryService.cleanup_workspace",
            return_value=True,
        ) as mock_cleanup,
        patch("backend.agent.investigate_repository", side_effect=_fake_investigate) as mock_investigate,
    ):
        at = AppTest.from_file(str(PROJECT_ROOT / "frontend" / "app.py")).run()
        at.button(key="landing_get_started").click().run()
        at.text_input(key="repo_url_input").set_value("https://github.com/octocat/demo-repo")
        at.button(key="main_investigate").click().run()

        assert not at.exception
        assert at.session_state["investigation_status"] == "Completed"
        assert at.session_state["nav_section"] == "Overview"
        assert at.session_state["investigated_repo_url"] == "https://github.com/octocat/demo-repo"
        assert len(at.session_state["detected_tech_stack"]) == 2
        assert mock_investigate.call_count == 1
        assert mock_cleanup.call_count == 1

        # Navigate across all 10 dashboard sections without re-triggering Gemini.
        for section in ALL_SECTIONS:
            at.sidebar.button(key=f"nav_btn_{section}").click().run()
            assert not at.exception
            assert at.session_state["nav_section"] == section
            assert mock_investigate.call_count == 1

        # Test Issues & Loopholes severity and category filters.
        at.sidebar.button(key="nav_btn_Issues & Loopholes").click().run()
        at.multiselect(key="issues_severity_filter").set_value(["critical"]).run()
        assert not at.exception

        # Clear Investigation resets state and returns to Overview empty state.
        at.button(key="main_clear").click().run()
        assert not at.exception
        assert at.session_state["investigation_status"] == "Idle"
        assert at.session_state["investigation_report"] is None
        assert at.session_state["nav_section"] == "Overview"

        # Investigate a second repository.
        at.text_input(key="repo_url_input").set_value("https://github.com/octocat/second-repo")
        at.button(key="main_investigate").click().run()
        assert not at.exception
        assert at.session_state["investigation_report"].project_name == "second-repo"
        assert mock_investigate.call_count == 2
