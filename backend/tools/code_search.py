"""Source-code keyword and incomplete-implementation search tool."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Optional, Sequence

from backend.config import MAX_FILE_SIZE
from backend.schemas import EvidenceItem, ToolResult
from backend.tools._safety import (
    UnsafePathError,
    is_binary_bytes,
    is_binary_extension,
    is_secret_file,
    iter_safe_repo_files,
    redact_secrets,
    validate_repo_root,
)

_INCOMPLETE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("TODO", re.compile(r"\bTODO\b", re.IGNORECASE)),
    ("FIXME", re.compile(r"\bFIXME\b", re.IGNORECASE)),
    ("HACK/XXX", re.compile(r"\b(?:HACK|XXX)\b", re.IGNORECASE)),
    ("NotImplementedError", re.compile(r"\bNotImplementedError\b")),
    ("empty_python_stub", re.compile(r"^\s*(?:pass|\.\.\.)\s*(?:#.*)?$")),
)


def search_code(
    repo_path: str | Path,
    keywords: Optional[Sequence[str]] = None,
    *,
    include_incomplete_indicators: bool = True,
    max_matches: int = 50,
    max_file_size: int = MAX_FILE_SIZE,
) -> ToolResult:
    """Search repository text files for keywords and incomplete-code indicators."""
    try:
        root = validate_repo_root(repo_path)
    except UnsafePathError as exc:
        return ToolResult(
            tool_name="code_search",
            status="error",
            errors=[str(exc)],
        )

    cleaned_keywords = [kw.strip() for kw in (keywords or []) if kw and kw.strip()]
    if not cleaned_keywords and not include_incomplete_indicators:
        return ToolResult(
            tool_name="code_search",
            status="error",
            errors=["Provide at least one keyword or enable include_incomplete_indicators."],
        )

    matches: List[Dict[str, object]] = []
    evidence: List[EvidenceItem] = []
    scanned_files = 0
    truncated = False

    for file_path in iter_safe_repo_files(root):
        if is_secret_file(file_path) or is_binary_extension(file_path):
            continue

        try:
            if file_path.stat().st_size > max_file_size:
                continue
            raw_bytes = file_path.read_bytes()
        except OSError:
            continue

        if is_binary_bytes(raw_bytes[:4096]):
            continue

        scanned_files += 1
        rel_path = file_path.relative_to(root).as_posix()
        text = raw_bytes.decode("utf-8", errors="replace")

        for line_no, raw_line in enumerate(text.splitlines(), start=1):
            line_categories: List[str] = []
            matched_indicators: List[str] = []
            matched_keywords: List[str] = []

            if include_incomplete_indicators:
                for label, pattern in _INCOMPLETE_PATTERNS:
                    if pattern.search(raw_line):
                        matched_indicators.append(label)
                if matched_indicators:
                    line_categories.append("possible_incomplete_code")

            line_lower = raw_line.lower()
            for kw in cleaned_keywords:
                if kw.lower() in line_lower:
                    matched_keywords.append(kw)
            if matched_keywords:
                line_categories.append("keyword_match")

            if not line_categories:
                continue

            snippet, _ = redact_secrets(raw_line.strip())
            if len(snippet) > 200:
                snippet = snippet[:197] + "..."

            classification = (
                "possible_incomplete_code"
                if "possible_incomplete_code" in line_categories
                else "keyword_match"
            )

            matches.append({
                "file": rel_path,
                "line": line_no,
                "classification": classification,
                "indicators": matched_indicators,
                "keywords": matched_keywords,
                "snippet": snippet,
            })
            evidence.append(
                EvidenceItem(
                    source=rel_path,
                    line=line_no,
                    detail=f"[{classification}] {snippet}",
                )
            )

            if len(matches) >= max_matches:
                truncated = True
                break

        if truncated:
            break

    incomplete_count = sum(1 for m in matches if m["classification"] == "possible_incomplete_code")
    keyword_only_count = sum(1 for m in matches if m["classification"] == "keyword_match")

    return ToolResult(
        tool_name="code_search",
        status="success",
        findings={
            "scanned_files": scanned_files,
            "total_matches_returned": len(matches),
            "possible_incomplete_count": incomplete_count,
            "keyword_only_count": keyword_only_count,
            "confirmed_error_count": 0,
            "classification_note": (
                "Matches from static text search represent possible incomplete code or keyword hits, "
                "not confirmed runtime or syntax errors."
            ),
            "truncated": truncated,
            "matches": matches,
        },
        evidence=evidence,
    )
