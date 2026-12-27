"""Application configuration loaded from .env, OS environment, and Streamlit secrets."""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")


def _get_streamlit_secret(key: str) -> str:
    """Safely read a key from Streamlit secrets if running with secrets configured."""
    try:
        import streamlit as st

        if key in st.secrets:
            return str(st.secrets[key]).strip()
    except Exception:
        pass
    return ""


def _get_config_str(env_name: str, default: str = "") -> str:
    raw = os.getenv(env_name)
    if raw is not None and raw.strip():
        return raw.strip()
    secret_val = _get_streamlit_secret(env_name)
    if secret_val:
        return secret_val
    return default


def _resolve_workspace_dir(raw_path: str) -> Path:
    path = Path(raw_path)
    if not path.is_absolute():
        path = (PROJECT_ROOT / path).resolve()
    return path


def _parse_positive_int(env_name: str, default: int) -> int:
    raw = _get_config_str(env_name)
    if not raw:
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
    """Load and validate configuration from environment variables or Streamlit secrets."""
    return Settings(
        GEMINI_API_KEY=_get_config_str("GEMINI_API_KEY", ""),
        GEMINI_MODEL=_get_config_str("GEMINI_MODEL", "gemini-3.5-flash-lite") or "gemini-3.5-flash-lite",
        WORKSPACE_DIR=_resolve_workspace_dir(_get_config_str("WORKSPACE_DIR", "workspace")),
        MAX_FILE_SIZE=_parse_positive_int("MAX_FILE_SIZE", 1_048_576),
        MAX_TOOL_CALLS=_parse_positive_int("MAX_TOOL_CALLS", 15),
    )


settings = load_settings()
GEMINI_API_KEY = settings.GEMINI_API_KEY
GEMINI_MODEL = settings.GEMINI_MODEL
WORKSPACE_DIR = settings.WORKSPACE_DIR
MAX_FILE_SIZE = settings.MAX_FILE_SIZE
MAX_TOOL_CALLS = settings.MAX_TOOL_CALLS
