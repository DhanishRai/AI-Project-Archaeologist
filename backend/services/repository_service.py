"""Service for validating, cloning, and cleaning up GitHub repositories."""

from __future__ import annotations

import os
import re
import shutil
import stat
import uuid
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

from git import GitCommandError, Repo

from backend.config import WORKSPACE_DIR
from backend.schemas import CloneResult, RepositoryMetadata

_GITHUB_SEGMENT_RE = re.compile(r"^[A-Za-z0-9._-]+$")
_WINDOWS_DRIVE_RE = re.compile(r"^[A-Za-z]:[\\/]")

DEFAULT_CLONE_TIMEOUT_SECONDS = 60
DEFAULT_MAX_REPO_SIZE_BYTES = 200 * 1024 * 1024  # 200 MB


class RepositoryValidationError(ValueError):
    """Raised when a repository URL fails validation."""


class RepositoryService:
    """Manages safe cloning and lifecycle of temporary GitHub repositories."""

    def __init__(
        self,
        workspace_dir: Path = WORKSPACE_DIR,
        clone_timeout_seconds: int = DEFAULT_CLONE_TIMEOUT_SECONDS,
        max_repo_size_bytes: int = DEFAULT_MAX_REPO_SIZE_BYTES,
    ) -> None:
        self.workspace_dir = Path(workspace_dir).resolve()
        self.clone_timeout_seconds = clone_timeout_seconds
        self.max_repo_size_bytes = max_repo_size_bytes

    @staticmethod
    def validate_repository_url(raw_url: str) -> tuple[str, str, str]:
        """Validate that a URL is a public HTTPS GitHub repository URL.

        Returns:
            Tuple of (normalized_clone_url, owner, repo_name).

        Raises:
            RepositoryValidationError: If the URL is invalid, local, or unsupported.
        """
        if not isinstance(raw_url, str) or not raw_url.strip():
            raise RepositoryValidationError("Repository URL must not be empty.")

        url = raw_url.strip()

        if (
            url.startswith(("/", "./", "../", "~", "file://"))
            or _WINDOWS_DRIVE_RE.match(url)
            or url.startswith("git@")
        ):
            raise RepositoryValidationError(
                "Local file paths and SSH/SCP URLs are not supported. "
                "Provide a public HTTPS GitHub URL."
            )

        parsed = urlparse(url)

        if parsed.scheme.lower() != "https":
            raise RepositoryValidationError(
                f"Unsupported URL scheme '{parsed.scheme or 'none'}'. Only HTTPS is allowed."
            )

        if parsed.username or parsed.password:
            raise RepositoryValidationError("Embedded credentials in URLs are not allowed.")

        if parsed.query or parsed.fragment:
            raise RepositoryValidationError("Repository URL must not contain query parameters or fragments.")

        if parsed.netloc.lower() != "github.com":
            raise RepositoryValidationError(
                f"Unsupported host '{parsed.netloc}'. Only public github.com repositories are supported."
            )

        segments = [seg for seg in parsed.path.strip("/").split("/") if seg]
        if len(segments) != 2:
            raise RepositoryValidationError(
                "URL must point to a GitHub repository root: https://github.com/<owner>/<repo>"
            )

        owner, repo = segments
        if repo.endswith(".git"):
            repo = repo[:-4]

        for label, value in (("owner", owner), ("repository", repo)):
            if not value or value in {".", ".."} or not _GITHUB_SEGMENT_RE.match(value):
                raise RepositoryValidationError(f"Invalid GitHub {label} name: '{value}'.")

        normalized_url = f"https://github.com/{owner}/{repo}.git"
        return normalized_url, owner, repo

    def create_workspace(self, owner: str, repo: str) -> tuple[str, Path]:
        """Create a unique isolated workspace directory for an investigation."""
        self.workspace_dir.mkdir(parents=True, exist_ok=True)
        workspace_id = f"{owner}_{repo}_{uuid.uuid4().hex[:12]}"
        target_path = (self.workspace_dir / workspace_id).resolve()

        if self.workspace_dir not in target_path.parents:
            raise RepositoryValidationError("Resolved workspace path escapes configured workspace directory.")

        target_path.mkdir(parents=True, exist_ok=False)
        return workspace_id, target_path

    def clone_repository(self, raw_url: str) -> CloneResult:
        """Validate, clone, and collect metadata for a public GitHub repository."""
        try:
            normalized_url, owner, repo_name = self.validate_repository_url(raw_url)
        except RepositoryValidationError as exc:
            return CloneResult(success=False, error=str(exc))

        workspace_id, target_path = self.create_workspace(owner, repo_name)

        try:
            cloned_repo = Repo.clone_from(
                url=normalized_url,
                to_path=str(target_path),
                depth=1,
                single_branch=True,
                kill_after_timeout=self.clone_timeout_seconds,
                env={
                    "GIT_TERMINAL_PROMPT": "0",
                    "GIT_CONFIG_PARAMETERS": "'submodule.recurse=false'",
                },
                multi_options=[
                    "--no-recurse-submodules",
                    "--config",
                    "protocol.file.allow=never",
                ],
            )

            repo_size = self._calculate_directory_size(target_path)
            if repo_size > self.max_repo_size_bytes:
                self.cleanup_workspace(target_path)
                return CloneResult(
                    success=False,
                    error=(
                        f"Cloned repository exceeds the {self.max_repo_size_bytes // (1024 * 1024)} MB "
                        "resource limit and was removed."
                    ),
                )

            default_branch: Optional[str] = None
            latest_commit_sha: Optional[str] = None
            try:
                if not cloned_repo.head.is_detached:
                    default_branch = cloned_repo.active_branch.name
                latest_commit_sha = cloned_repo.head.commit.hexsha
            except Exception:
                # Empty repositories may not have a HEAD commit yet.
                pass
            finally:
                cloned_repo.close()

            metadata = RepositoryMetadata(
                url=normalized_url,
                owner=owner,
                name=repo_name,
                workspace_id=workspace_id,
                local_path=target_path,
                default_branch=default_branch,
                latest_commit_sha=latest_commit_sha,
            )
            return CloneResult(success=True, metadata=metadata)

        except GitCommandError as exc:
            self.cleanup_workspace(target_path)
            stderr = (exc.stderr or str(exc)).strip()
            if "timed out" in stderr.lower() or "killed" in stderr.lower():
                return CloneResult(
                    success=False,
                    error=f"Repository clone timed out after {self.clone_timeout_seconds} seconds.",
                )
            return CloneResult(
                success=False,
                error=f"Failed to clone repository: {stderr or 'unknown Git error'}",
            )
        except Exception as exc:
            self.cleanup_workspace(target_path)
            return CloneResult(success=False, error=f"Unexpected error during clone: {exc}")

    def cleanup_workspace(self, workspace_path: Path) -> bool:
        """Safely remove a temporary repository workspace inside WORKSPACE_DIR."""
        resolved_target = Path(workspace_path).resolve()
        if resolved_target == self.workspace_dir or self.workspace_dir not in resolved_target.parents:
            raise RepositoryValidationError(
                "Refusing to delete path outside the configured workspace directory."
            )

        if not resolved_target.exists():
            return False

        def _handle_remove_readonly(func, path, _exc_info):
            os.chmod(path, stat.S_IWRITE)
            func(path)

        shutil.rmtree(resolved_target, onerror=_handle_remove_readonly)
        return True

    @staticmethod
    def _calculate_directory_size(root: Path) -> int:
        total = 0
        for dirpath, _dirnames, filenames in os.walk(root):
            for filename in filenames:
                file_path = Path(dirpath) / filename
                try:
                    total += file_path.stat().st_size
                except OSError:
                    continue
        return total

