# AI Project Archaeologist

An autonomous AI agent that investigates unfinished software projects and generates evidence-based recovery roadmaps.

## Current Phase: Repository Ingestion & Foundation

This phase establishes:
- Environment configuration (`backend/config.py`)
- Pydantic repository metadata schemas (`backend/schemas.py`)
- Safe GitHub repository validation, isolated workspace cloning without submodules, resource limits, and cleanup (`backend/services/repository_service.py`)
- Minimal Streamlit welcome UI (`frontend/app.py`)
- Unit tests (`tests/test_repository.py`)

## Setup Instructions

1. **Create and activate a Python virtual environment:**
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```

2. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

3. **Configure environment variables:**
   Copy `.env.example` to `.env` if needed and set your values:
   ```bash
   cp .env.example .env
   ```
   Supported variables:
   - `GEMINI_API_KEY`: Gemini API key (used in upcoming reasoning phase)
   - `GEMINI_MODEL`: Gemini model identifier (default: `gemini-2.5-flash`)
   - `WORKSPACE_DIR`: Directory for temporary cloned repositories (default: `workspace`)
   - `MAX_FILE_SIZE`: Maximum file size in bytes (default: `1048576`)
   - `MAX_TOOL_CALLS`: Maximum tool calls per investigation (default: `25`)

## Running the Application

Start the Streamlit web interface:
```bash
.venv/bin/streamlit run frontend/app.py
```

## Running Automated Tests

Run the unit test suite with Pytest:
```bash
.venv/bin/pytest -v
```

