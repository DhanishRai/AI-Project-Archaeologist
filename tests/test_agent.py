"""Mocked Gemini tests for the single autonomous LangGraph investigation agent."""

import json
import sys
from pathlib import Path
from typing import Any, List

from langchain_core.messages import AIMessage, ToolMessage

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.agent import ALLOWED_TOOL_NAMES, investigate_repository
from backend.schemas import (
    EvidenceReference,
    InvestigationReport,
    RecoveryTask,
    RepositoryMetadata,
    TechnicalFinding,
    TimelineEvent,
)


class _FakeStructuredOutput:
    def __init__(self, result_or_exc: Any) -> None:
        self._result_or_exc = result_or_exc

    def invoke(self, _messages: List[Any]) -> Any:
        if isinstance(self._result_or_exc, Exception):
            raise self._result_or_exc
        return self._result_or_exc


class _FakeGeminiLLM:
    """Deterministic fake LLM supporting bind_tools and with_structured_output."""

    def __init__(self, responses: List[Any], structured_report: Any) -> None:
        self._responses = list(responses)
        self._structured_report = structured_report
        self.bound_tool_names: List[str] = []
        self.seen_tool_messages: List[ToolMessage] = []

    def bind_tools(self, tools: List[Any]) -> "_FakeGeminiLLM":
        self.bound_tool_names = [t.name for t in tools]
        return self

    def invoke(self, messages: List[Any]) -> AIMessage:
        for m in messages:
            if isinstance(m, ToolMessage) and m not in self.seen_tool_messages:
                self.seen_tool_messages.append(m)
        if not self._responses:
            return AIMessage(content="Investigation complete.")
        next_item = self._responses.pop(0)
        if isinstance(next_item, Exception):
            raise next_item
        return next_item

    def with_structured_output(self, _schema: Any) -> _FakeStructuredOutput:
        return _FakeStructuredOutput(self._structured_report)


def _make_sample_repo(tmp_path: Path) -> tuple[Path, RepositoryMetadata]:
    repo_dir = tmp_path / "sample_project"
    repo_dir.mkdir()
    (repo_dir / "README.md").write_text("# Sample App\nA work-in-progress CLI.\n", encoding="utf-8")
    (repo_dir / "app.py").write_text("def main():\n    # TODO: wire CLI\n    pass\n", encoding="utf-8")
    (repo_dir / "requirements.txt").write_text("pydantic>=2.9.0\n", encoding="utf-8")

    meta = RepositoryMetadata(
        url="https://github.com/octocat/sample_project.git",
        owner="octocat",
        name="sample_project",
        workspace_id="sample_project_abc123",
        local_path=repo_dir,
        default_branch="main",
        latest_commit_sha="deadbeef1234",
    )
    return repo_dir, meta


def _valid_report() -> InvestigationReport:
    return InvestigationReport(
        status="completed",
        project_name="sample_project",
        project_purpose="A work-in-progress CLI application.",
        detected_technology_stack=["Python", "Pydantic"],
        project_structure_summary="Small Python repository with app.py, README.md, and requirements.txt.",
        implemented_features=["Basic main() entrypoint stub"],
        potentially_incomplete_features=["CLI wiring in app.py"],
        development_timeline=[TimelineEvent(date="2026-12-26", commit_sha="deadbeef", summary="Initial commit")],
        technical_findings=[
            TechnicalFinding(
                title="Unimplemented CLI entrypoint",
                description="main() contains a TODO comment and pass statement.",
                status="confirmed",
                severity="medium",
                evidence=[EvidenceReference(source="app.py", line=2, detail="# TODO: wire CLI")],
            )
        ],
        evidence_references=[EvidenceReference(source="app.py", line=2, detail="# TODO: wire CLI")],
        current_project_limitations=["CLI entrypoint is stubbed out."],
        prioritized_recovery_roadmap=[
            RecoveryTask(
                title="Implement CLI argument parsing in app.py",
                reason="main() is currently a pass stub.",
                priority="high",
                related_evidence=[EvidenceReference(source="app.py", line=2, detail="# TODO: wire CLI")],
            )
        ],
        investigation_limitations=["Single-commit workspace without full remote history."],
    )


class TestInvestigationAgent:
    def test_dynamic_tool_routing_and_structured_report(self, tmp_path: Path) -> None:
        _, meta = _make_sample_repo(tmp_path)
        events: List[dict] = []

        responses = [
            AIMessage(
                content="",
                tool_calls=[{"id": "c1", "name": "repository_scanner", "args": {}}],
            ),
            AIMessage(
                content="",
                tool_calls=[{"id": "c2", "name": "file_reader", "args": {"relative_path": "app.py"}}],
            ),
            AIMessage(content="Sufficient evidence gathered."),
        ]
        fake_llm = _FakeGeminiLLM(responses=responses, structured_report=_valid_report())

        report = investigate_repository(
            meta,
            progress_callback=events.append,
            llm=fake_llm,
            max_tool_calls=10,
        )

        assert set(fake_llm.bound_tool_names) == set(ALLOWED_TOOL_NAMES)
        assert report.status == "completed"
        assert report.agent1_status == "completed"
        assert report.agent2_status == "completed"
        assert report.project_name == "sample_project"
        assert report.tool_calls_executed == 2
        assert len(fake_llm.seen_tool_messages) == 2

        first_tool_payload = json.loads(fake_llm.seen_tool_messages[0].content)
        assert first_tool_payload["tool_name"] == "repository_scanner"
        assert first_tool_payload["status"] == "success"

        tool_names_executed = [e["tool_name"] for e in events if e.get("event") == "tool_end"]
        assert tool_names_executed == ["repository_scanner", "file_reader"]
        assert any(e.get("event") == "report_ready" for e in events)

    def test_tool_caching_and_agent2_limited_verification(self, tmp_path: Path) -> None:
        _, meta = _make_sample_repo(tmp_path)
        events: List[dict] = []

        responses = [
            # Agent 1 calls repository_scanner twice with identical args -> second is cached
            AIMessage(content="", tool_calls=[{"id": "c1", "name": "repository_scanner", "args": {}}]),
            AIMessage(content="", tool_calls=[{"id": "c2", "name": "repository_scanner", "args": {}}]),
            AIMessage(content="Agent 1 done."),
            # Agent 2 requests one verification call, then finishes
            AIMessage(content="", tool_calls=[{"id": "v1", "name": "syntax_checker", "args": {}}]),
            AIMessage(content="Agent 2 done."),
        ]
        fake_llm = _FakeGeminiLLM(responses=responses, structured_report=_valid_report())

        report = investigate_repository(
            meta,
            progress_callback=events.append,
            llm=fake_llm,
            max_tool_calls=10,
            max_verification_calls=2,
        )
        assert report.status == "completed"
        assert report.tool_calls_executed == 3
        statuses = [(e["agent"], e["tool_name"], e["status"]) for e in events if e.get("event") == "tool_end"]
        assert statuses == [
            ("investigation_agent", "repository_scanner", "success"),
            ("investigation_agent", "repository_scanner", "cached"),
            ("improvement_agent", "syntax_checker", "success"),
        ]

    def test_blocks_unlisted_tool_calls(self, tmp_path: Path) -> None:
        _, meta = _make_sample_repo(tmp_path)
        events: List[dict] = []

        responses = [
            AIMessage(
                content="",
                tool_calls=[{"id": "c1", "name": "run_shell_command", "args": {"cmd": "rm -rf /"}}],
            ),
            AIMessage(content="Done."),
        ]
        fake_llm = _FakeGeminiLLM(responses=responses, structured_report=_valid_report())

        report = investigate_repository(meta, progress_callback=events.append, llm=fake_llm)
        assert report.tool_calls_executed == 1
        assert any(e.get("event") == "tool_end" and e.get("status") == "blocked" for e in events)

    def test_enforces_max_tool_call_limit(self, tmp_path: Path) -> None:
        _, meta = _make_sample_repo(tmp_path)

        # Model attempts to loop indefinitely requesting tools.
        loop_responses = [
            AIMessage(content="", tool_calls=[{"id": f"c{i}", "name": "repository_scanner", "args": {}}])
            for i in range(10)
        ]
        fake_llm = _FakeGeminiLLM(responses=loop_responses, structured_report=_valid_report())

        report = investigate_repository(meta, llm=fake_llm, max_tool_calls=2)
        assert report.tool_calls_executed == 2
        assert any("maximum tool call limit" in lim.lower() for lim in report.investigation_limitations)

    def test_handles_api_error_gracefully_with_fallback_report(self, tmp_path: Path) -> None:
        _, meta = _make_sample_repo(tmp_path)

        responses = [
            AIMessage(content="", tool_calls=[{"id": "c1", "name": "repository_scanner", "args": {}}]),
            RuntimeError("429 ResourceExhausted: quota exceeded"),
        ]
        fake_llm = _FakeGeminiLLM(responses=responses, structured_report=_valid_report())

        report = investigate_repository(meta, llm=fake_llm)
        assert report.status == "partial"
        assert report.tool_calls_executed == 1
        assert any("quota" in lim.lower() or "rate limit" in lim.lower() for lim in report.investigation_limitations)

    def test_handles_structured_output_failure_with_fallback_report(self, tmp_path: Path) -> None:
        _, meta = _make_sample_repo(tmp_path)

        responses = [AIMessage(content="Ready to report.")]
        fake_llm = _FakeGeminiLLM(
            responses=responses,
            structured_report=ValueError("Model returned invalid JSON"),
        )

        report = investigate_repository(meta, llm=fake_llm)
        assert report.status == "failed"
        assert report.project_name == "sample_project"
        assert any("Structured report generation failed" in lim for lim in report.investigation_limitations)

    def test_missing_api_key_returns_failed_fallback(self, tmp_path: Path, monkeypatch) -> None:
        _, meta = _make_sample_repo(tmp_path)
        monkeypatch.setattr("backend.agent.GEMINI_API_KEY", "")

        report = investigate_repository(meta)
        assert report.status == "failed"
        assert report.technical_findings == []
        assert any("GEMINI_API_KEY" in lim for lim in report.investigation_limitations)

    def test_unavailable_model_error_is_not_reported_as_repo_finding(self, tmp_path: Path) -> None:
        _, meta = _make_sample_repo(tmp_path)

        responses = [
            RuntimeError("404 NOT_FOUND: gemini-2.5-flash is no longer available to new users."),
        ]
        fake_llm = _FakeGeminiLLM(responses=responses, structured_report=_valid_report())

        report = investigate_repository(meta, llm=fake_llm)
        assert report.status == "failed"
        assert report.technical_findings == []
        assert any("unavailable or not found" in lim.lower() for lim in report.investigation_limitations)

    def test_config_falls_back_to_streamlit_secrets(self, monkeypatch) -> None:
        from unittest.mock import patch
        import backend.config as cfg

        monkeypatch.delenv("GEMINI_API_KEY", raising=False)
        monkeypatch.delenv("GEMINI_MODEL", raising=False)
        with patch("backend.config._get_streamlit_secret", side_effect=lambda k: "secret-key" if k == "GEMINI_API_KEY" else "gemini-3.5-flash-lite"):
            loaded = cfg.load_settings()
            assert loaded.GEMINI_API_KEY == "secret-key"
            assert loaded.GEMINI_MODEL == "gemini-3.5-flash-lite"

