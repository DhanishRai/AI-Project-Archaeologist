"""Static Python syntax checker using Python's ast module."""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Dict, List

from backend.config import MAX_FILE_SIZE
from backend.schemas import EvidenceItem, ToolResult
from backend.tools._safety import UnsafePathError, iter_safe_repo_files, validate_repo_root


def check_python_syntax(
    repo_path: str | Path,
    *,
    max_file_size: int = MAX_FILE_SIZE,
    max_files: int = 500,
) -> ToolResult:
    """Statically parse Python source files with ast.parse without executing code."""
    try:
        root = validate_repo_root(repo_path)
    except UnsafePathError as exc:
        return ToolResult(
            tool_name="syntax_checker",
            status="error",
            errors=[str(exc)],
        )

    checked_files = 0
    valid_files = 0
    syntax_errors: List[Dict[str, object]] = []
    skipped_files: List[Dict[str, object]] = []
    unsupported_extensions: set[str] = set()
    evidence: List[EvidenceItem] = []

    for file_path in iter_safe_repo_files(root, max_files=2000):
        suffix = file_path.suffix.lower()
        if suffix != ".py":
            if suffix in {".js", ".jsx", ".ts", ".tsx", ".go", ".rs", ".java", ".rb", ".php", ".cs", ".cpp", ".c"}:
                unsupported_extensions.add(suffix)
            continue

        rel_path = file_path.relative_to(root).as_posix()
        if checked_files >= max_files:
            skipped_files.append({"file": rel_path, "reason": f"Exceeded max_files limit ({max_files})"})
            continue

        try:
            size = file_path.stat().st_size
        except OSError as exc:
            skipped_files.append({"file": rel_path, "reason": f"Stat failed: {exc}"})
            continue

        if size > max_file_size:
            skipped_files.append({
                "file": rel_path,
                "reason": f"File size ({size} bytes) exceeds max_file_size ({max_file_size} bytes)",
            })
            continue

        try:
            source = file_path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            skipped_files.append({"file": rel_path, "reason": f"Read failed: {exc}"})
            continue

        checked_files += 1
        try:
            ast.parse(source, filename=rel_path)
            valid_files += 1
        except SyntaxError as exc:
            err_entry = {
                "file": rel_path,
                "line": exc.lineno or 1,
                "offset": exc.offset,
                "message": exc.msg or str(exc),
            }
            syntax_errors.append(err_entry)
            evidence.append(
                EvidenceItem(
                    source=rel_path,
                    line=exc.lineno or 1,
                    detail=f"Confirmed Python SyntaxError: {exc.msg or str(exc)}",
                )
            )

    if not syntax_errors:
        evidence.append(
            EvidenceItem(
                source=".",
                detail=f"Parsed {checked_files} Python file(s); 0 syntax errors detected.",
            )
        )

    limitation_note = (
        f"Static AST syntax checking only supports Python files; skipped non-Python extensions: {', '.join(sorted(unsupported_extensions))}."
        if unsupported_extensions
        else ""
    )

    return ToolResult(
        tool_name="syntax_checker",
        status="success",
        findings={
            "checked_files": checked_files,
            "valid_files": valid_files,
            "syntax_error_count": len(syntax_errors),
            "syntax_errors": syntax_errors,
            "skipped_files": skipped_files,
            "unsupported_extensions": sorted(unsupported_extensions),
            "limitation_note": limitation_note,
        },
        evidence=evidence,
    )
