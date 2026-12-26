"""Pydantic schemas for repository validation and metadata."""

from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, Field


class RepositoryInput(BaseModel):
    """Input payload containing a repository URL to investigate."""

    url: str = Field(..., min_length=1, description="Public HTTPS GitHub repository URL")


class RepositoryMetadata(BaseModel):
    """Metadata describing a cloned repository and its isolated workspace."""

    url: str = Field(..., description="Normalized HTTPS GitHub repository URL")
    owner: str = Field(..., min_length=1, description="GitHub repository owner or organization")
    name: str = Field(..., min_length=1, description="GitHub repository name")
    workspace_id: str = Field(..., min_length=1, description="Unique identifier for the investigation workspace")
    local_path: Path = Field(..., description="Filesystem path to the cloned repository")
    default_branch: Optional[str] = Field(default=None, description="Active branch after cloning")
    latest_commit_sha: Optional[str] = Field(default=None, description="HEAD commit SHA if available")
    cloned_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="UTC timestamp when the repository was cloned",
    )


class CloneResult(BaseModel):
    """Outcome of a repository validation and clone operation."""

    success: bool
    metadata: Optional[RepositoryMetadata] = None
    error: Optional[str] = None

