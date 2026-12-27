"""Pydantic schemas for repository validation, investigation tools, and two-agent reports."""

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional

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


class EvidenceItem(BaseModel):
    """A single piece of verifiable evidence collected by an investigation tool."""

    source: str = Field(..., description="Relative file path, commit SHA, or component name")
    detail: str = Field(..., description="Concise factual observation")
    line: Optional[int] = Field(default=None, description="1-based line number if applicable")


class ToolResult(BaseModel):
    """Consistent structured result returned by all investigation tools."""

    tool_name: str
    status: Literal["success", "partial", "error"]
    findings: Dict[str, Any] = Field(default_factory=dict)
    evidence: List[EvidenceItem] = Field(default_factory=list)
    errors: List[str] = Field(default_factory=list)


class EvidenceReference(BaseModel):
    """Verifiable reference to a file, line number, or commit hash."""

    source: str = Field(..., description="Relative file path, commit hash, or manifest")
    line: Optional[int] = Field(default=None, description="1-based line number if applicable")
    detail: str = Field(..., description="Observed fact supporting a finding or task")


class TechnicalFinding(BaseModel):
    """A technical observation or issue discovered during investigation."""

    title: str
    description: str
    status: Literal["confirmed", "hypothesis"] = "confirmed"
    severity: Literal["critical", "high", "medium", "low", "info"] = "medium"
    evidence: List[EvidenceReference] = Field(default_factory=list)


class RecoveryTask(BaseModel):
    """An actionable, prioritized recovery recommendation."""

    title: str
    reason: str
    priority: Literal["critical", "high", "medium", "low"]
    related_evidence: List[EvidenceReference] = Field(default_factory=list)


class TimelineEvent(BaseModel):
    """A chronological development milestone from Git history."""

    date: str
    commit_sha: Optional[str] = None
    summary: str


class ToolExecutionRecord(BaseModel):
    """Observable record of a single tool invocation by an agent."""

    step: int
    agent: str = "investigation_agent"
    tool_name: str
    arguments: Dict[str, Any] = Field(default_factory=dict)
    status: Literal["success", "partial", "error", "blocked", "cached"]
    duration_ms: Optional[int] = None
    summary: str


class TechnologyItem(BaseModel):
    """A technology detected in the repository and its role."""

    name: str
    category: str = "Library"
    purpose: str
    evidence: Optional[str] = None


class ImportantFileSummary(BaseModel):
    """Description of an important file or entrypoint in the repository."""

    path: str
    role: str
    description: str


class IssueDetail(BaseModel):
    """Simple-English explanation of a concrete project issue."""

    problem: str
    simple_explanation: str
    why_it_matters: str
    evidence: List[EvidenceReference] = Field(default_factory=list)
    recommended_solution: str
    priority: Literal["critical", "high", "medium", "low"] = "medium"
    status: Literal["confirmed", "hypothesis"] = "confirmed"


class LoopholeItem(BaseModel):
    """Security, reliability, or architectural weakness."""

    category: str
    title: str
    status: Literal["confirmed", "potential_weakness", "improvement_opportunity"] = "potential_weakness"
    severity: Literal["critical", "high", "medium", "low", "info"] = "medium"
    simple_explanation: str
    why_it_matters: str
    evidence: List[EvidenceReference] = Field(default_factory=list)
    recommendation: str


class CategorizedImprovements(BaseModel):
    """Practical improvements grouped by engineering area."""

    essential: List[str] = Field(default_factory=list)
    performance: List[str] = Field(default_factory=list)
    security: List[str] = Field(default_factory=list)
    architecture: List[str] = Field(default_factory=list)
    code_quality: List[str] = Field(default_factory=list)
    user_experience: List[str] = Field(default_factory=list)
    testing: List[str] = Field(default_factory=list)
    documentation: List[str] = Field(default_factory=list)


class FeatureSuggestion(BaseModel):
    """A meaningful feature enhancement grounded in the project's purpose."""

    name: str
    description: str
    usefulness: str
    difficulty: Literal["low", "medium", "high"] = "medium"
    integration_location: str


class RoadmapPhase(BaseModel):
    """A structured phase in the project improvement roadmap."""

    phase_number: int
    title: str
    objective: str
    tasks: List[str] = Field(default_factory=list)
    relevant_files: List[str] = Field(default_factory=list)
    reason: str
    priority: Literal["critical", "high", "medium", "low"] = "medium"
    difficulty: Literal["low", "medium", "high"] = "medium"
    expected_outcome: str
    order_note: str = ""


class Agent1Findings(BaseModel):
    """Structured investigation output produced by Agent 1 (Repository Investigation Agent)."""

    project_name: str
    project_summary: str
    problem_solved: str = ""
    how_it_works: str = ""
    target_users: str = ""
    main_functionalities: List[str] = Field(default_factory=list)
    development_stage: str = "Unknown"
    detected_technologies: List[TechnologyItem] = Field(default_factory=list)
    repository_structure_summary: str = ""
    important_folders: List[str] = Field(default_factory=list)
    important_files: List[ImportantFileSummary] = Field(default_factory=list)
    entry_points: List[str] = Field(default_factory=list)
    component_communication: str = ""
    architecture_maintainability: str = ""
    architecture_improvements: List[str] = Field(default_factory=list)
    architecture_diagram: str = ""
    confirmed_issues: List[IssueDetail] = Field(default_factory=list)
    loopholes_and_weaknesses: List[LoopholeItem] = Field(default_factory=list)
    lagging_areas: List[str] = Field(default_factory=list)
    development_timeline: List[TimelineEvent] = Field(default_factory=list)
    frequently_modified_files: List[str] = Field(default_factory=list)
    unfinished_areas: List[str] = Field(default_factory=list)
    inspected_areas: List[str] = Field(default_factory=list)
    uninspected_areas: List[str] = Field(default_factory=list)
    unsupported_analysis_notes: List[str] = Field(default_factory=list)


class InvestigationReport(BaseModel):
    """Complete structured investigation and improvement report (Sections A-J)."""

    status: Literal["completed", "partial", "failed"] = "completed"
    project_name: str
    project_purpose: str
    # Section A extras
    problem_solved: str = ""
    how_it_works: str = ""
    target_users: str = ""
    development_stage: str = ""
    # Section B
    detected_technology_stack: List[str] = Field(default_factory=list)
    technologies: List[TechnologyItem] = Field(default_factory=list)
    # Section C
    project_structure_summary: str = ""
    directory_count: int = 0
    file_count: int = 0
    files_preview: List[str] = Field(default_factory=list)
    important_folders: List[str] = Field(default_factory=list)
    important_files: List[ImportantFileSummary] = Field(default_factory=list)
    entry_points: List[str] = Field(default_factory=list)
    component_communication: str = ""
    architecture_maintainability: str = ""
    architecture_improvements: List[str] = Field(default_factory=list)
    architecture_diagram: str = ""
    # Features
    implemented_features: List[str] = Field(default_factory=list)
    potentially_incomplete_features: List[str] = Field(default_factory=list)
    # Section D & E & F
    technical_findings: List[TechnicalFinding] = Field(default_factory=list)
    detailed_issues: List[IssueDetail] = Field(default_factory=list)
    loopholes_and_weaknesses: List[LoopholeItem] = Field(default_factory=list)
    lagging_areas: List[str] = Field(default_factory=list)
    # Section G & H & I
    categorized_improvements: CategorizedImprovements = Field(default_factory=CategorizedImprovements)
    feature_suggestions: List[FeatureSuggestion] = Field(default_factory=list)
    roadmap_phases: List[RoadmapPhase] = Field(default_factory=list)
    prioritized_recovery_roadmap: List[RecoveryTask] = Field(default_factory=list)
    # Section J
    development_timeline: List[TimelineEvent] = Field(default_factory=list)
    frequently_modified_files: List[str] = Field(default_factory=list)
    unfinished_areas: List[str] = Field(default_factory=list)
    # Evidence, coverage & execution metadata
    evidence_references: List[EvidenceReference] = Field(default_factory=list)
    current_project_limitations: List[str] = Field(default_factory=list)
    investigation_limitations: List[str] = Field(default_factory=list)
    inspected_areas: List[str] = Field(default_factory=list)
    uninspected_areas: List[str] = Field(default_factory=list)
    unsupported_analysis_notes: List[str] = Field(default_factory=list)
    agent1_status: str = "not_run"
    agent2_status: str = "not_run"
    tool_calls_executed: int = 0
    tool_execution_history: List[ToolExecutionRecord] = Field(default_factory=list)
