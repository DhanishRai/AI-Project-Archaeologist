"""Shared path-safety, exclusion, and credential-redaction helpers for tools."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Iterable

EXCLUDED_DIRS = frozenset({
    ".git",
    "node_modules",
    ".venv",
    "venv",
    "env",
    "ENV",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "dist",
    "build",
    ".next",
    ".nuxt",
    "target",
    "out",
    "coverage",
    "htmlcov",
    ".tox",
    ".nox",
    ".eggs",
})

BINARY_EXTENSIONS = frozenset({
    ".png", ".jpg", ".jpeg", ".gif", ".ico", ".webp", ".bmp", ".tiff",
    ".pdf", ".zip", ".tar", ".gz", ".bz2", ".xz", ".7z", ".rar",
    ".exe", ".dll", ".so", ".dylib", ".bin", ".o", ".a", ".lib",
    ".pyc", ".pyo", ".pyd", ".whl", ".egg", ".class", ".jar",
    ".woff", ".woff2", ".ttf", ".otf", ".eot",
    ".mp3", ".mp4", ".wav", ".ogg", ".webm", ".avi", ".mov",
    ".sqlite", ".sqlite3", ".db",
})

SECRET_EXACT_FILENAMES = frozenset({
    ".env",
    "id_rsa",
    "id_dsa",
    "id_ecdsa",
    "id_ed25519",
    ".npmrc",
    ".pypirc",
    ".netrc",
    ".git-credentials",
    ".htpasswd",
})

SECRET_EXTENSIONS = frozenset({
    ".pem",
    ".key",
    ".p12",
    ".pfx",
    ".jks",
    ".kdbx",
    ".keystore",
})

SECRET_NAME_PREFIXES = (
    ".env.",
    "secrets.",
    "credentials.",
    "service-account",
)

_CREDENTIAL_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z0-9 ]*PRIVATE KEY-----"),
        "[REDACTED_PRIVATE_KEY]",
    ),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "[REDACTED_AWS_KEY]"),
    (re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b"), "[REDACTED_GITHUB_TOKEN]"),
    (re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"), "[REDACTED_GITHUB_TOKEN]"),
    (re.compile(r"\bAIza[0-9A-Za-z\-_]{35}\b"), "[REDACTED_GOOGLE_API_KEY]"),
    (re.compile(r"\bsk-(?:live-|test-)?[A-Za-z0-9]{20,}\b"), "[REDACTED_API_KEY]"),
    (
        re.compile(
            r"(?i)\b(api_key|apikey|secret_key|secret|password|passwd|access_token|auth_token|token)"
            r"(\s*[:=]\s*)(['\"])([^'\"\n]{6,})\3"
        ),
        r"\1\2\3[REDACTED]\3",
    ),
)


class UnsafePathError(ValueError):
    """Raised when a path escapes the repository or targets a restricted secret file."""


def validate_repo_root(repo_path: str | Path) -> Path:
    """Validate that repo_path exists and is a directory."""
    root = Path(repo_path)
    if not root.exists() or not root.is_dir():
        raise UnsafePathError(f"Repository path does not exist or is not a directory: {repo_path}")
    return root.resolve()


def resolve_safe_path(repo_root: Path, relative_path: str | Path) -> Path:
    """Resolve a relative path inside repo_root, rejecting traversal and escaping symlinks."""
    rel = Path(relative_path)
    if rel.is_absolute():
        raise UnsafePathError(f"Absolute paths are not permitted: {relative_path}")

    if any(part == ".." for part in rel.parts):
        raise UnsafePathError(f"Path traversal ('..') is not permitted: {relative_path}")

    root_resolved = repo_root.resolve()
    current = root_resolved
    for part in rel.parts:
        if part in ("", "."):
            continue
        current = current / part
        if current.is_symlink():
            target = current.resolve()
            if target != root_resolved and root_resolved not in target.parents:
                raise UnsafePathError(f"Symlink escapes repository boundary: {relative_path}")

    resolved = (root_resolved / rel).resolve()
    if resolved != root_resolved and root_resolved not in resolved.parents:
        raise UnsafePathError(f"Path escapes repository boundary: {relative_path}")

    return resolved


def is_excluded_dir(name: str) -> bool:
    """Return True if a directory name should be excluded from scanning."""
    return name in EXCLUDED_DIRS or name.endswith(".egg-info")


def is_binary_extension(path: Path) -> bool:
    """Return True if a file extension indicates a binary asset."""
    return path.suffix.lower() in BINARY_EXTENSIONS


def is_secret_file(path: Path) -> bool:
    """Return True if a filename or extension indicates a secret-bearing file."""
    name_lower = path.name.lower()
    if name_lower in SECRET_EXACT_FILENAMES:
        return True
    if path.suffix.lower() in SECRET_EXTENSIONS:
        return True
    return any(name_lower.startswith(prefix) for prefix in SECRET_NAME_PREFIXES)


def is_binary_bytes(sample: bytes) -> bool:
    """Heuristic check for binary content using NUL bytes."""
    return b"\x00" in sample


def redact_secrets(text: str) -> tuple[str, int]:
    """Redact recognizable credentials from text, returning (redacted_text, redaction_count)."""
    redacted = text
    total_count = 0
    for pattern, replacement in _CREDENTIAL_PATTERNS:
        redacted, count = pattern.subn(replacement, redacted)
        total_count += count
    return redacted, total_count


def iter_safe_repo_files(repo_root: Path, *, max_files: int = 2000) -> Iterable[Path]:
    """Yield non-excluded, non-symlink-escaping files inside repo_root."""
    root_resolved = repo_root.resolve()
    count = 0
    stack: list[Path] = [root_resolved]

    while stack and count < max_files:
        current_dir = stack.pop()
        try:
            entries = sorted(current_dir.iterdir(), key=lambda p: p.name)
        except OSError:
            continue

        subdirs: list[Path] = []
        for entry in entries:
            if entry.is_symlink():
                # Never follow symlinks during traversal to avoid loops or boundary escapes.
                continue
            if entry.is_dir():
                if not is_excluded_dir(entry.name):
                    subdirs.append(entry)
            elif entry.is_file():
                yield entry
                count += 1
                if count >= max_files:
                    break
        # Push in reverse so alphabetical order is preserved when popping.
        stack.extend(reversed(subdirs))

