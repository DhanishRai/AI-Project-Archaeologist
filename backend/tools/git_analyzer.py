"""Git history and activity analyzer using GitPython."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List

from git import InvalidGitRepositoryError, NoSuchPathError, Repo

from backend.schemas import EvidenceItem, ToolResult
from backend.tools._safety import UnsafePathError, validate_repo_root


def analyze_git_history(
    repo_path: str | Path,
    *,
    max_commits: int = 20,
    top_modified_limit: int = 10,
) -> ToolResult:
    """Extract factual commit history, modified files, and timeline from a Git repository."""
    try:
        root = validate_repo_root(repo_path)
    except UnsafePathError as exc:
        return ToolResult(
            tool_name="git_analyzer",
            status="error",
            errors=[str(exc)],
        )

    try:
        repo = Repo(root)
    except (InvalidGitRepositoryError, NoSuchPathError) as exc:
        return ToolResult(
            tool_name="git_analyzer",
            status="error",
            errors=[f"Not a valid Git repository: {exc}"],
        )

    try:
        try:
            active_branch = None if repo.head.is_detached else repo.active_branch.name
        except Exception:
            active_branch = None

        try:
            commits = list(repo.iter_commits(max_count=max_commits))
        except Exception:
            commits = []

        if not commits:
            return ToolResult(
                tool_name="git_analyzer",
                status="partial",
                findings={
                    "active_branch": active_branch,
                    "inspected_commit_count": 0,
                    "latest_activity": None,
                    "recent_commits": [],
                    "frequently_modified_files": [],
                    "timeline": [],
                },
                evidence=[EvidenceItem(source=".git", detail="Repository has no commits yet.")],
                errors=["Repository contains no commit history."],
            )

        recent_commits: List[Dict[str, str]] = []
        file_mod_counts: Counter[str] = Counter()

        for commit in commits:
            committed_dt = commit.committed_datetime.astimezone(timezone.utc)
            iso_date = committed_dt.isoformat()
            subject = commit.message.splitlines()[0].strip() if commit.message else ""
            recent_commits.append({
                "sha": commit.hexsha[:10],
                "full_sha": commit.hexsha,
                "date": iso_date,
                "message": subject,
            })

            try:
                for changed_file in commit.stats.files.keys():
                    file_mod_counts[str(changed_file)] += 1
            except Exception:
                pass

        latest = commits[0]
        latest_dt = latest.committed_datetime.astimezone(timezone.utc)
        days_since_latest = max(0, (datetime.now(timezone.utc) - latest_dt).days)

        frequently_modified = [
            {"file": file_name, "modification_count": count}
            for file_name, count in file_mod_counts.most_common(top_modified_limit)
        ]

        # Chronological timeline (oldest inspected commit -> latest inspected commit).
        timeline = [
            {
                "date": item["date"],
                "sha": item["sha"],
                "message": item["message"],
            }
            for item in reversed(recent_commits)
        ]

        evidence: List[EvidenceItem] = [
            EvidenceItem(
                source=latest.hexsha[:10],
                detail=f"Latest commit on {latest_dt.date().isoformat()}: {recent_commits[0]['message']}",
            )
        ]
        if frequently_modified:
            top_files = ", ".join(
                f"{item['file']} ({item['modification_count']})"
                for item in frequently_modified[:5]
            )
            evidence.append(
                EvidenceItem(
                    source=".git",
                    detail=f"Most frequently modified files in last {len(commits)} commits: {top_files}",
                )
            )

        return ToolResult(
            tool_name="git_analyzer",
            status="success",
            findings={
                "active_branch": active_branch,
                "inspected_commit_count": len(recent_commits),
                "latest_activity": {
                    "sha": latest.hexsha[:10],
                    "date": latest_dt.isoformat(),
                    "days_since_last_commit": days_since_latest,
                    "message": recent_commits[0]["message"],
                    "note": "Inactivity duration is a timestamp observation only and does not explain why development paused.",
                },
                "recent_commits": recent_commits,
                "frequently_modified_files": frequently_modified,
                "timeline": timeline,
            },
            evidence=evidence,
        )
    finally:
        repo.close()
