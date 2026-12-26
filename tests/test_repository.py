"""Unit tests for repository URL validation, workspace management, and cloning."""

import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from git import GitCommandError

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.schemas import CloneResult, RepositoryMetadata
from backend.services.repository_service import (
    RepositoryService,
    RepositoryValidationError,
)


class TestRepositoryUrlValidation:
    """Tests for RepositoryService.validate_repository_url."""

    @pytest.mark.parametrize(
        "raw_url,expected",
        [
            (
                "https://github.com/octocat/Hello-World",
                ("https://github.com/octocat/Hello-World.git", "octocat", "Hello-World"),
            ),
            (
                "  https://github.com/octocat/Hello-World.git/  ",
                ("https://github.com/octocat/Hello-World.git", "octocat", "Hello-World"),
            ),
            (
                "https://github.com/my.org/my_repo-1",
                ("https://github.com/my.org/my_repo-1.git", "my.org", "my_repo-1"),
            ),
        ],
    )
    def test_accepts_valid_https_github_urls(self, raw_url: str, expected: tuple[str, str, str]) -> None:
        assert RepositoryService.validate_repository_url(raw_url) == expected

    @pytest.mark.parametrize(
        "invalid_url",
        [
            "",
            "   ",
            "/tmp/local-repo",
            "./relative/repo",
            "../parent/repo",
            "~/home/repo",
            "C:\\repos\\project",
            "file:///tmp/local-repo",
            "git@github.com:octocat/Hello-World.git",
            "ssh://git@github.com/octocat/Hello-World.git",
            "http://github.com/octocat/Hello-World",
            "git://github.com/octocat/Hello-World.git",
            "https://gitlab.com/octocat/Hello-World",
            "https://user:token@github.com/octocat/Hello-World",
            "https://github.com/octocat/Hello-World?tab=readme",
            "https://github.com/octocat/Hello-World#readme",
            "https://github.com/octocat",
            "https://github.com/octocat/Hello-World/tree/main",
        ],
    )
    def test_rejects_unsupported_and_local_urls(self, invalid_url: str) -> None:
        with pytest.raises(RepositoryValidationError):
            RepositoryService.validate_repository_url(invalid_url)


class TestWorkspaceManagement:
    """Tests for isolated workspace creation and cleanup."""

    def test_create_and_cleanup_unique_workspaces(self, tmp_path: Path) -> None:
        service = RepositoryService(workspace_dir=tmp_path)

        id_one, path_one = service.create_workspace("octocat", "Hello-World")
        id_two, path_two = service.create_workspace("octocat", "Hello-World")

        assert id_one != id_two
        assert path_one != path_two
        assert path_one.is_dir()
        assert path_two.is_dir()
        assert path_one.parent == tmp_path.resolve()

        (path_one / "sample.txt").write_text("data", encoding="utf-8")

        assert service.cleanup_workspace(path_one) is True
        assert not path_one.exists()
        assert service.cleanup_workspace(path_one) is False

        assert service.cleanup_workspace(path_two) is True
        assert not path_two.exists()

    def test_cleanup_refuses_workspace_root_or_outside_paths(self, tmp_path: Path) -> None:
        service = RepositoryService(workspace_dir=tmp_path)
        outside = tmp_path.parent / "outside_dir"

        with pytest.raises(RepositoryValidationError):
            service.cleanup_workspace(tmp_path)

        with pytest.raises(RepositoryValidationError):
            service.cleanup_workspace(outside)


class TestRepositoryCloning:
    """Tests for mocked repository cloning and error handling."""

    @patch("backend.services.repository_service.Repo.clone_from")
    def test_clone_repository_success(self, mock_clone_from: MagicMock, tmp_path: Path) -> None:
        mock_repo = MagicMock()
        mock_repo.head.is_detached = False
        mock_repo.active_branch.name = "main"
        mock_repo.head.commit.hexsha = "abc123def456"
        mock_clone_from.return_value = mock_repo

        service = RepositoryService(workspace_dir=tmp_path, clone_timeout_seconds=30)
        result = service.clone_repository("https://github.com/octocat/Hello-World")

        assert isinstance(result, CloneResult)
        assert result.success is True
        assert result.error is None
        assert isinstance(result.metadata, RepositoryMetadata)
        assert result.metadata.owner == "octocat"
        assert result.metadata.name == "Hello-World"
        assert result.metadata.url == "https://github.com/octocat/Hello-World.git"
        assert result.metadata.default_branch == "main"
        assert result.metadata.latest_commit_sha == "abc123def456"
        assert result.metadata.local_path.exists()

        _, kwargs = mock_clone_from.call_args
        assert kwargs["depth"] == 1
        assert kwargs["single_branch"] is True
        assert kwargs["kill_after_timeout"] == 30
        assert "--no-recurse-submodules" in kwargs["multi_options"]
        assert kwargs["env"]["GIT_TERMINAL_PROMPT"] == "0"
        mock_repo.close.assert_called_once()

    @patch("backend.services.repository_service.Repo.clone_from")
    def test_clone_failure_cleans_up_workspace(self, mock_clone_from: MagicMock, tmp_path: Path) -> None:
        mock_clone_from.side_effect = GitCommandError("clone", 128, stderr="Repository not found")

        service = RepositoryService(workspace_dir=tmp_path)
        result = service.clone_repository("https://github.com/octocat/does-not-exist")

        assert result.success is False
        assert result.metadata is None
        assert "Repository not found" in (result.error or "")
        assert list(tmp_path.iterdir()) == []

    @patch("backend.services.repository_service.Repo.clone_from")
    def test_clone_timeout_cleans_up_workspace(self, mock_clone_from: MagicMock, tmp_path: Path) -> None:
        mock_clone_from.side_effect = GitCommandError("clone", -9, stderr="Process timed out and was killed")

        service = RepositoryService(workspace_dir=tmp_path, clone_timeout_seconds=15)
        result = service.clone_repository("https://github.com/octocat/slow-repo")

        assert result.success is False
        assert "timed out after 15 seconds" in (result.error or "")
        assert list(tmp_path.iterdir()) == []

    @patch("backend.services.repository_service.Repo.clone_from")
    def test_oversized_clone_is_rejected_and_cleaned(
        self, mock_clone_from: MagicMock, tmp_path: Path
    ) -> None:
        def _fake_clone(url: str, to_path: str, **_kwargs):
            (Path(to_path) / "large.bin").write_bytes(b"x" * 1024)
            repo = MagicMock()
            repo.head.is_detached = False
            repo.active_branch.name = "main"
            repo.head.commit.hexsha = "abc123"
            return repo

        mock_clone_from.side_effect = _fake_clone

        service = RepositoryService(workspace_dir=tmp_path, max_repo_size_bytes=512)
        result = service.clone_repository("https://github.com/octocat/big-repo")

        assert result.success is False
        assert "resource limit" in (result.error or "")
        assert list(tmp_path.iterdir()) == []

    @patch("backend.services.repository_service.Repo.clone_from")
    def test_clone_does_not_use_unsafe_config_cli_options(
        self, mock_clone_from: MagicMock, tmp_path: Path
    ) -> None:
        mock_repo = MagicMock()
        mock_repo.head.is_detached = False
        mock_repo.active_branch.name = "main"
        mock_repo.head.commit.hexsha = "abc123"
        mock_clone_from.return_value = mock_repo

        service = RepositoryService(workspace_dir=tmp_path)
        result = service.clone_repository("https://github.com/octocat/Hello-World")

        assert result.success is True
        _, kwargs = mock_clone_from.call_args
        assert not kwargs.get("allow_unsafe_options", False)
        assert "--config" not in kwargs.get("multi_options", [])
        assert "-c" not in kwargs.get("multi_options", [])
        assert "--no-recurse-submodules" in kwargs.get("multi_options", [])
        assert kwargs["env"]["GIT_ALLOW_PROTOCOL"] == "https"
        assert "protocol.file.allow=never" in kwargs["env"]["GIT_CONFIG_PARAMETERS"]
        assert "submodule.recurse=false" in kwargs["env"]["GIT_CONFIG_PARAMETERS"]

