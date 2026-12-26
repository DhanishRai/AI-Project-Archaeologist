"""Application configuration loaded from environment variables."""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")


def _resolve_workspace_dir(raw_path: str) -> Path:
    path = Path(raw_path)
    if not path.is_absolute():
        path = (PROJECT_ROOT / path).resolve()
    return path


def _parse_positive_int(env_name: str, default: int) -> int:
    raw = os.getenv(env_name)
    if raw is None or not raw.strip():
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ValueError(f"{env_name} must be an integer, got {raw!r}") from exc
    if value <= 0:
        raise ValueError(f"{env_name} must be positive, got {value}")
    return value


@dataclass(frozen=True)
class Settings:
    """Runtime settings for AI Project Archaeologist."""

    GEMINI_API_KEY: str
    GEMINI_MODEL: str
    WORKSPACE_DIR: Path
    MAX_FILE_SIZE: int
    MAX_TOOL_CALLS: int


def load_settings() -> Settings:
    """Load and validate configuration from environment variables."""
    return Settings(
        GEMINI_API_KEY=os.getenv("GEMINI_API_KEY", "").strip(),
        GEMINI_MODEL=os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite",
        WORKSPACE_DIR=_resolve_workspace_dir(os.getenv("WORKSPACE_DIR", "workspace")),
        MAX_FILE_SIZE=_parse_positive_int("MAX_FILE_SIZE", 1_048_576),
        MAX_TOOL_CALLS=_parse_positive_int("MAX_TOOL_CALLS", 15),
    )


settings = load_settings()
GEMINI_API_KEY = settings.GEMINI_API_KEY
GEMINI_MODEL = settings.GEMINI_MODEL
WORKSPACE_DIR = settings.WORKSPACE_DIR
MAX_FILE_SIZE = settings.MAX_FILE_SIZE
MAX_TOOL_CALLS = settings.MAX_TOOL_CALLS

