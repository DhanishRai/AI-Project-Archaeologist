"""Deterministic repository structure and technology scanner."""

from __future__ import annotations

import json
import tomllib
from collections import Counter
from pathlib import Path
from typing import Dict, List

from backend.schemas import EvidenceItem, ToolResult
from backend.tools._safety import (
    UnsafePathError,
    is_binary_extension,
    is_excluded_dir,
    is_secret_file,
    validate_repo_root,
)

_LANGUAGE_BY_EXT: Dict[str, str] = {
    ".py": "Python",
    ".js": "JavaScript",
    ".jsx": "JavaScript",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".go": "Go",
    ".rs": "Rust",
    ".java": "Java",
    ".kt": "Kotlin",
    ".rb": "Ruby",
    ".php": "PHP",
    ".cs": "C#",
    ".cpp": "C++",
    ".c": "C",
    ".html": "HTML",
    ".css": "CSS",
    ".sql": "SQL",
    ".sh": "Shell",
}

_IMPORTANT_CONFIG_NAMES = frozenset({
    "readme.md",
    "readme.rst",
    "readme.txt",
    "requirements.txt",
    "pyproject.toml",
    "setup.py",
    "setup.cfg",
    "pipfile",
    "package.json",
    "tsconfig.json",
    "dockerfile",
    "docker-compose.yml",
    "docker-compose.yaml",
    "makefile",
    ".gitignore",
    ".env.example",
    "cargo.toml",
    "go.mod",
})

_ENTRYPOINT_NAMES = frozenset({
    "app.py",
    "main.py",
    "manage.py",
    "server.py",
    "index.js",
    "index.ts",
    "app.js",
    "app.ts",
    "server.js",
    "server.ts",
})

_FRAMEWORK_SIGNATURES: Dict[str, str] = {
    "streamlit": "Streamlit",
    "fastapi": "FastAPI",
    "flask": "Flask",
    "django": "Django",
    "langgraph": "LangGraph",
    "langchain": "LangChain",
    "openai": "OpenAI SDK",
    "anthropic": "Anthropic SDK",
    "google-genai": "Google GenAI SDK",
    "pytest": "Pytest",
    "pydantic": "Pydantic",
    "react": "React",
    "next": "Next.js",
    "express": "Express",
    "vue": "Vue",
    "vite": "Vite",
    "tailwindcss": "Tailwind CSS",
    "sqlalchemy": "SQLAlchemy",
    "prisma": "Prisma",
    "mongoose": "Mongoose",
    "psycopg2": "PostgreSQL (psycopg2)",
    "redis": "Redis",
    "torch": "PyTorch",
    "tensorflow": "TensorFlow",
    "scikit-learn": "scikit-learn",
    "pandas": "Pandas",
    "numpy": "NumPy",
    "jest": "Jest",
    "vitest": "Vitest",
}


def _detect_frameworks_from_manifests(
    repo_root: Path,
    manifest_paths: List[Path],
) -> tuple[List[str], List[EvidenceItem]]:
    detected: set[str] = set()
    evidence: List[EvidenceItem] = []

    for manifest in manifest_paths:
        rel = manifest.relative_to(repo_root).as_posix()
        name_lower = manifest.name.lower()
        try:
            content = manifest.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue

        matched_here: List[str] = []
        if name_lower == "package.json":
            try:
                data = json.loads(content)
                deps = {}
                if isinstance(data, dict):
                    for key in ("dependencies", "devDependencies", "peerDependencies"):
                        section = data.get(key)
                        if isinstance(section, dict):
                            deps.update(section)
                for pkg_name in deps:
                    pkg_lower = str(pkg_name).lower()
                    for sig, label in _FRAMEWORK_SIGNATURES.items():
                        if pkg_lower == sig or pkg_lower.startswith(f"@{sig}/"):
                            detected.add(label)
                            matched_here.append(label)
            except json.JSONDecodeError:
                pass
        elif name_lower == "pyproject.toml":
            try:
                data = tomllib.loads(content)
                raw_text = json.dumps(data).lower()
                for sig, label in _FRAMEWORK_SIGNATURES.items():
                    if sig in raw_text:
                        detected.add(label)
                        matched_here.append(label)
            except tomllib.TOMLDecodeError:
                pass
        elif name_lower == "requirements.txt":
            for line in content.splitlines():
                stripped = line.strip().lower()
                if not stripped or stripped.startswith("#"):
                    continue
                for sig, label in _FRAMEWORK_SIGNATURES.items():
                    if stripped.startswith(sig):
                        detected.add(label)
                        matched_here.append(label)

        if matched_here:
            unique_sorted = sorted(set(matched_here))
            evidence.append(
                EvidenceItem(
                    source=rel,
                    detail=f"Manifest references: {', '.join(unique_sorted)}",
                )
            )

    return sorted(detected), evidence


def scan_repository(repo_path: str | Path, *, max_files: int = 2000, max_listed_files: int = 120) -> ToolResult:
    """Scan repository directory structure, languages, frameworks, and key files."""
    try:
        root = validate_repo_root(repo_path)
    except UnsafePathError as exc:
        return ToolResult(
            tool_name="repository_scanner",
            status="error",
            errors=[str(exc)],
        )

    total_dirs = 0
    total_files = 0
    excluded_binary_count = 0
    language_counts: Counter[str] = Counter()
    important_configs: List[str] = []
    entry_points: List[str] = []
    sample_files: List[str] = []
    manifest_paths: List[Path] = []
    top_level_folders: List[str] = []
    test_file_count = 0
    truncated = False

    stack: List[Path] = [root]
    while stack:
        current = stack.pop()
        try:
            entries = sorted(current.iterdir(), key=lambda p: p.name)
        except OSError:
            continue

        subdirs: List[Path] = []
        for entry in entries:
            if entry.is_symlink():
                continue
            if entry.is_dir():
                if is_excluded_dir(entry.name):
                    continue
                total_dirs += 1
                if current == root:
                    top_level_folders.append(entry.name)
                subdirs.append(entry)
            elif entry.is_file():
                if is_binary_extension(entry):
                    excluded_binary_count += 1
                    continue

                total_files += 1
                rel = entry.relative_to(root).as_posix()

                if len(sample_files) < max_listed_files and not is_secret_file(entry):
                    sample_files.append(rel)
                elif len(sample_files) >= max_listed_files:
                    truncated = True

                ext = entry.suffix.lower()
                if ext in _LANGUAGE_BY_EXT:
                    language_counts[_LANGUAGE_BY_EXT[ext]] += 1

                name_lower = entry.name.lower()
                if (
                    "/tests/" in f"/{rel.lower()}"
                    or "/test/" in f"/{rel.lower()}"
                    or "/__tests__/" in f"/{rel.lower()}"
                    or name_lower.startswith("test_")
                    or ".test." in name_lower
                    or ".spec." in name_lower
                ):
                    test_file_count += 1

                if name_lower in _IMPORTANT_CONFIG_NAMES or rel.startswith(".github/workflows/"):
                    important_configs.append(rel)
                    if name_lower in {"requirements.txt", "pyproject.toml", "package.json"}:
                        manifest_paths.append(entry)

                if name_lower in _ENTRYPOINT_NAMES:
                    entry_points.append(rel)

                if total_files >= max_files:
                    truncated = True
                    break

        if total_files >= max_files:
            break
        stack.extend(reversed(subdirs))

    frameworks, manifest_evidence = _detect_frameworks_from_manifests(root, manifest_paths)
    primary_languages = [lang for lang, _count in language_counts.most_common()]
    non_python_langs = [lang for lang in primary_languages if lang != "Python"]
    unsupported_checks: List[str] = []
    if non_python_langs:
        unsupported_checks.append(
            f"Static AST syntax checking only supports Python; {', '.join(non_python_langs)} files are analyzed via manifests and text search."
        )

    evidence: List[EvidenceItem] = [
        EvidenceItem(
            source=".",
            detail=f"Scanned {total_files} non-binary files across {total_dirs} directories (excluded {excluded_binary_count} binary assets).",
        )
    ]
    if primary_languages:
        lang_summary = ", ".join(f"{lang} ({count})" for lang, count in language_counts.most_common(5))
        evidence.append(EvidenceItem(source=".", detail=f"Detected languages by file count: {lang_summary}"))
    evidence.extend(manifest_evidence)

    findings = {
        "repository_root": str(root),
        "directory_count": total_dirs,
        "file_count": total_files,
        "excluded_binary_count": excluded_binary_count,
        "top_level_folders": sorted(top_level_folders),
        "test_file_count": test_file_count,
        "primary_languages": primary_languages,
        "language_file_counts": dict(language_counts.most_common()),
        "detected_frameworks": frameworks,
        "important_config_files": sorted(important_configs),
        "entrypoint_candidates": sorted(entry_points),
        "files_preview": sample_files,
        "unsupported_static_checks": unsupported_checks,
        "truncated": truncated,
    }

    return ToolResult(
        tool_name="repository_scanner",
        status="success",
        findings=findings,
        evidence=evidence,
    )
