"""Automated tests for all six deterministic investigation tools."""

import os
import sys
from pathlib import Path

from git import Actor, Repo

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.tools import (
    analyze_dependencies,
    analyze_git_history,
    check_python_syntax,
    read_repository_file,
    scan_repository,
    search_code,
)


def _create_synthetic_repo(root: Path) -> Path:
    (root / "src").mkdir(parents=True, exist_ok=True)
    (root / "node_modules" / "pkg").mkdir(parents=True, exist_ok=True)
    (root / ".venv" / "lib").mkdir(parents=True, exist_ok=True)
    (root / "__pycache__").mkdir(parents=True, exist_ok=True)
    (root / ".git").mkdir(parents=True, exist_ok=True)

    (root / "README.md").write_text("# Demo Project\nAn unfinished app.\n", encoding="utf-8")
    (root / "app.py").write_text("import streamlit as st\nst.title('Demo')\n", encoding="utf-8")
    (root / "src" / "worker.py").write_text(
        "def run_job():\n"
        "    # TODO: implement retry logic\n"
        "    raise NotImplementedError('pending')\n",
        encoding="utf-8",
    )
    (root / "src" / "stub.py").write_text(
        "def placeholder():\n"
        "    pass\n",
        encoding="utf-8",
    )
    (root / "src" / "ui.jsx").write_text("export const App = () => null;\n", encoding="utf-8")
    (root / "requirements.txt").write_text("streamlit>=1.40.0\npydantic>=2.9.0\n", encoding="utf-8")
    (root / "package.json").write_text(
        '{"name": "demo-ui", "dependencies": {"react": "^18.0.0"}}\n',
        encoding="utf-8",
    )

    # Excluded / binary / secret files
    (root / "logo.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00")
    (root / "node_modules" / "pkg" / "index.js").write_text("console.log('ignored');\n", encoding="utf-8")
    (root / ".venv" / "lib" / "site.py").write_text("x = 1\n", encoding="utf-8")
    (root / "__pycache__" / "app.cpython-314.pyc").write_bytes(b"\x00\x00\x00")
    (root / ".env").write_text("GEMINI_API_KEY=AIzaSyDummySecretValue1234567890123456789\n", encoding="utf-8")
    return root


class TestRepositoryScanner:
    def test_scans_structure_excludes_noise_and_detects_stack(self, tmp_path: Path) -> None:
        repo = _create_synthetic_repo(tmp_path / "repo")
        result = scan_repository(repo)

        assert result.tool_name == "repository_scanner"
        assert result.status == "success"
        assert result.errors == []

        findings = result.findings
        assert findings["file_count"] == 8
        assert findings["excluded_binary_count"] == 1
        assert "Python" in findings["primary_languages"]
        assert "JavaScript" in findings["primary_languages"]
        assert "Streamlit" in findings["detected_frameworks"]
        assert "Pydantic" in findings["detected_frameworks"]
        assert "React" in findings["detected_frameworks"]
        assert "app.py" in findings["entrypoint_candidates"]
        assert ".env" not in findings["files_preview"]
        assert all("node_modules" not in f for f in findings["files_preview"])
        assert all(".venv" not in f for f in findings["files_preview"])

    def test_invalid_repo_path_returns_error(self, tmp_path: Path) -> None:
        result = scan_repository(tmp_path / "missing")
        assert result.status == "error"
        assert result.errors


class TestFileReader:
    def test_reads_with_line_numbers_and_redacts_secrets(self, tmp_path: Path) -> None:
        repo = tmp_path / "repo"
        repo.mkdir()
        (repo / "config.py").write_text(
            'API_KEY = "AIzaSyDummyKeyValue12345678901234567890"\n'
            'AWS = "AKIA1234567890ABCDEF"\n'
            'password = "super_secret_password"\n'
            'DEBUG = True\n',
            encoding="utf-8",
        )

        result = read_repository_file(repo, "config.py")
        assert result.tool_name == "file_reader"
        assert result.status == "success"
        content = result.findings["content"]
        assert "    1 | " in content
        assert "AIzaSy" not in content
        assert "AKIA1234567890ABCDEF" not in content
        assert "super_secret_password" not in content
        assert "[REDACTED" in content
        assert result.findings["redactions_applied"] >= 3

    def test_blocks_path_traversal_symlinks_and_secret_files(self, tmp_path: Path) -> None:
        repo = _create_synthetic_repo(tmp_path / "repo")
        outside = tmp_path / "outside.txt"
        outside.write_text("sensitive outside data", encoding="utf-8")

        symlink_path = repo / "escape_link.txt"
        os.symlink(outside, symlink_path)

        (repo / "id_rsa").write_text("private key", encoding="utf-8")

        for bad_path in ("../outside.txt", "/etc/passwd", "escape_link.txt", ".env", "id_rsa", "logo.png"):
            res = read_repository_file(repo, bad_path)
            assert res.status == "error", f"Expected error for {bad_path}"
            assert res.errors

    def test_enforces_file_size_and_line_limits(self, tmp_path: Path) -> None:
        repo = tmp_path / "repo"
        repo.mkdir()
        (repo / "long.txt").write_text("\n".join(f"line {i}" for i in range(1, 21)), encoding="utf-8")

        res = read_repository_file(repo, "long.txt", start_line=5, max_lines=3)
        assert res.status == "success"
        assert res.findings["truncated"] is True
        assert res.findings["start_line"] == 5
        assert res.findings["end_line"] == 7

        oversized = read_repository_file(repo, "long.txt", max_file_size=10)
        assert oversized.status == "error"


class TestCodeSearch:
    def test_finds_incomplete_indicators_and_keywords(self, tmp_path: Path) -> None:
        repo = _create_synthetic_repo(tmp_path / "repo")
        result = search_code(repo, keywords=["title"])

        assert result.tool_name == "code_search"
        assert result.status == "success"
        findings = result.findings
        assert findings["confirmed_error_count"] == 0
        assert findings["possible_incomplete_count"] >= 3
        assert findings["keyword_only_count"] >= 1

        files_hit = {m["file"] for m in findings["matches"]}
        assert "src/worker.py" in files_hit
        assert "src/stub.py" in files_hit
        assert "app.py" in files_hit
        assert ".env" not in files_hit

    def test_respects_max_matches_limit(self, tmp_path: Path) -> None:
        repo = tmp_path / "repo"
        repo.mkdir()
        (repo / "many.py").write_text("\n".join("# TODO item" for _ in range(15)), encoding="utf-8")

        result = search_code(repo, max_matches=5)
        assert result.status == "success"
        assert result.findings["total_matches_returned"] == 5
        assert result.findings["truncated"] is True


class TestGitAnalyzer:
    def test_extracts_commits_frequency_and_timeline(self, tmp_path: Path) -> None:
        repo_dir = tmp_path / "git_repo"
        repo_dir.mkdir()
        repo = Repo.init(repo_dir)
        author = Actor("Test Dev", "dev@example.com")

        try:
            f1 = repo_dir / "main.py"
            f2 = repo_dir / "utils.py"

            f1.write_text("print('v1')\n", encoding="utf-8")
            repo.index.add(["main.py"])
            repo.index.commit("Initial commit", author=author, committer=author)

            f1.write_text("print('v2')\n", encoding="utf-8")
            f2.write_text("def helper():\n    return 1\n", encoding="utf-8")
            repo.index.add(["main.py", "utils.py"])
            repo.index.commit("Add utils and update main", author=author, committer=author)
        finally:
            repo.close()

        result = analyze_git_history(repo_dir)
        assert result.tool_name == "git_analyzer"
        assert result.status == "success"
        findings = result.findings
        assert findings["inspected_commit_count"] == 2
        assert findings["recent_commits"][0]["message"] == "Add utils and update main"
        assert findings["timeline"][0]["message"] == "Initial commit"
        assert findings["timeline"][1]["message"] == "Add utils and update main"
        assert findings["frequently_modified_files"][0]["file"] == "main.py"
        assert findings["frequently_modified_files"][0]["modification_count"] == 2

    def test_handles_non_git_directory(self, tmp_path: Path) -> None:
        plain_dir = tmp_path / "plain"
        plain_dir.mkdir()
        result = analyze_git_history(plain_dir)
        assert result.status == "error"
        assert result.errors


class TestDependencyAnalyzer:
    def test_parses_manifests_and_flags_malformed_or_missing(self, tmp_path: Path) -> None:
        repo = _create_synthetic_repo(tmp_path / "repo")
        result = analyze_dependencies(repo)

        assert result.tool_name == "dependency_analyzer"
        assert result.status == "success"
        assert "requirements.txt" in result.findings["found_manifests"]
        assert "package.json" in result.findings["found_manifests"]
        assert "pyproject.toml" in result.findings["missing_manifests"]
        assert "Streamlit" in result.findings["framework_packages"]
        assert "React" in result.findings["framework_packages"]

    def test_flags_malformed_json_and_missing_python_manifest(self, tmp_path: Path) -> None:
        repo = tmp_path / "broken_repo"
        repo.mkdir()
        (repo / "main.py").write_text("print('hello')\n", encoding="utf-8")
        (repo / "package.json").write_text("{invalid json", encoding="utf-8")

        result = analyze_dependencies(repo)
        assert result.status == "partial"
        assert any("Malformed package.json" in err for err in result.errors)
        assert any("neither requirements.txt nor pyproject.toml" in inc for inc in result.findings["inconsistencies"])


class TestSyntaxChecker:
    def test_detects_syntax_errors_and_never_executes_code(self, tmp_path: Path) -> None:
        repo = tmp_path / "syntax_repo"
        repo.mkdir()

        # Valid Python that would terminate pytest if executed.
        (repo / "valid_side_effect.py").write_text(
            "import sys\nsys.exit(99)\n",
            encoding="utf-8",
        )
        (repo / "broken.py").write_text(
            "def broken_func(:\n    return 1\n",
            encoding="utf-8",
        )
        (repo / "too_big.py").write_text("x = 1\n" * 50, encoding="utf-8")

        result = check_python_syntax(repo, max_file_size=100)
        assert result.tool_name == "syntax_checker"
        assert result.status == "success"
        assert result.findings["checked_files"] == 2
        assert result.findings["valid_files"] == 1
        assert result.findings["syntax_error_count"] == 1
        assert result.findings["syntax_errors"][0]["file"] == "broken.py"
        assert result.findings["syntax_errors"][0]["line"] == 1
        assert len(result.findings["skipped_files"]) == 1
        assert result.findings["skipped_files"][0]["file"] == "too_big.py"
