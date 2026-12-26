"""Safe, read-only repository file reader with secret blocking and redaction."""

from __future__ import annotations

from pathlib import Path

from backend.config import MAX_FILE_SIZE
from backend.schemas import EvidenceItem, ToolResult
from backend.tools._safety import (
    UnsafePathError,
    is_binary_bytes,
    is_binary_extension,
    is_secret_file,
    redact_secrets,
    resolve_safe_path,
    validate_repo_root,
)


def read_repository_file(
    repo_path: str | Path,
    relative_path: str,
    *,
    start_line: int = 1,
    max_lines: int = 250,
    max_chars: int = 16000,
    max_file_size: int = MAX_FILE_SIZE,
) -> ToolResult:
    """Safely read a text file inside repo_path with line numbers and credential redaction."""
    if start_line < 1:
        return ToolResult(
            tool_name="file_reader",
            status="error",
            errors=["start_line must be >= 1."],
        )

    try:
        root = validate_repo_root(repo_path)
        target = resolve_safe_path(root, relative_path)
    except UnsafePathError as exc:
        return ToolResult(
            tool_name="file_reader",
            status="error",
            errors=[str(exc)],
        )

    if not target.exists() or not target.is_file():
        return ToolResult(
            tool_name="file_reader",
            status="error",
            errors=[f"File does not exist: {relative_path}"],
        )

    if is_secret_file(target):
        return ToolResult(
            tool_name="file_reader",
            status="error",
            errors=[f"Access denied: '{relative_path}' is classified as a secret-bearing file."],
        )

    if is_binary_extension(target):
        return ToolResult(
            tool_name="file_reader",
            status="error",
            errors=[f"Cannot read binary file: {relative_path}"],
        )

    try:
        file_size = target.stat().st_size
    except OSError as exc:
        return ToolResult(
            tool_name="file_reader",
            status="error",
            errors=[f"Failed to stat file '{relative_path}': {exc}"],
        )

    if file_size > max_file_size:
        return ToolResult(
            tool_name="file_reader",
            status="error",
            errors=[
                f"File '{relative_path}' ({file_size} bytes) exceeds max_file_size ({max_file_size} bytes)."
            ],
        )

    try:
        raw_bytes = target.read_bytes()
    except OSError as exc:
        return ToolResult(
            tool_name="file_reader",
            status="error",
            errors=[f"Failed to read file '{relative_path}': {exc}"],
        )

    if is_binary_bytes(raw_bytes[:4096]):
        return ToolResult(
            tool_name="file_reader",
            status="error",
            errors=[f"Cannot read binary file content: {relative_path}"],
        )

    text = raw_bytes.decode("utf-8", errors="replace")
    redacted_text, redaction_count = redact_secrets(text)
    all_lines = redacted_text.splitlines()
    total_lines = len(all_lines)

    start_idx = start_line - 1
    if start_idx >= total_lines and total_lines > 0:
        return ToolResult(
            tool_name="file_reader",
            status="error",
            errors=[f"start_line {start_line} exceeds total lines ({total_lines}) in '{relative_path}'."],
        )

    selected_lines = all_lines[start_idx : start_idx + max_lines]
    numbered_lines = [
        f"{idx:>5} | {line}"
        for idx, line in enumerate(selected_lines, start=start_line)
    ]

    output_text = "\n".join(numbered_lines)
    truncated = (start_idx + len(selected_lines)) < total_lines
    if len(output_text) > max_chars:
        output_text = output_text[:max_chars] + "\n... [output truncated due to character limit]"
        truncated = True

    rel_posix = target.relative_to(root).as_posix()
    end_line = start_line + len(selected_lines) - 1 if selected_lines else start_line

    evidence = [
        EvidenceItem(
            source=rel_posix,
            detail=f"Read lines {start_line}-{end_line} of {total_lines} ({file_size} bytes, {redaction_count} secret(s) redacted).",
            line=start_line,
        )
    ]

    return ToolResult(
        tool_name="file_reader",
        status="success",
        findings={
            "path": rel_posix,
            "total_lines": total_lines,
            "start_line": start_line,
            "end_line": end_line,
            "file_size_bytes": file_size,
            "redactions_applied": redaction_count,
            "truncated": truncated,
            "content": output_text,
        },
        evidence=evidence,
    )
