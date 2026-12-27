# AI Project Archaeologist

An autonomous AI agent that investigates unfinished or unfamiliar GitHub software repositories and generates evidence-based recovery roadmaps.

---

## Problem Statement

Developers frequently inherit or revisit paused, undocumented, or partially implemented repositories. Manually auditing directory layouts, Git commit histories, dependency manifests, stubbed functions, and syntax errors is time-consuming and error-prone—especially when repository contents are untrusted.

## Objectives

- Safely ingest public HTTPS GitHub repositories into isolated temporary workspaces.
- Equip a single autonomous LangGraph agent with six deterministic, read-only investigation tools.
- Ground every finding and recovery recommendation in verifiable evidence (file paths, line numbers, or commit hashes).
- Distinguish confirmed technical issues from hypotheses without fabricating problems.
- Present findings and exportable reports (Markdown & JSON) in a minimal, developer-focused Streamlit UI.

## Technology Stack

- **Python 3.14+**
- **Streamlit** (Developer UI & report export)
- **LangGraph** (Single-agent cyclic state machine)
- **Gemini API** via `langchain-google-genai` (Tool selection & structured report synthesis)
- **GitPython** (Safe repository cloning & Git history analysis)
- **Pydantic** (Metadata, tool result, and investigation report validation)
- **Python AST** (Static Python syntax verification without code execution)
- **Pytest** (Automated unit, UI, and end-to-end testing)

## Architecture

```mermaid
flowchart LR
    User["User (GitHub HTTPS URL)"] --> Landing["Neo-Brutalist Landing Page"]
    Landing --> UI["10-Section Dashboard (frontend/app.py)"]
    UI --> RepoSvc["RepositoryService (GitPython Clone + Limits)"]
    RepoSvc --> Workspace["Isolated Workspace (workspace/<id>)"]
    UI --> Agent1["Agent 1: Repository Investigation Agent (backend/agent.py)"]
    Agent1 --> Tools["6 Read-Only Investigation Tools (Cached)"]
    Tools --> Workspace
    Agent1 --> Agent2["Agent 2: Project Improvement Agent (backend/improvement_agent.py)"]
    Agent2 -. "Optional Limited Verification" .-> Tools
    Agent2 --> Report["10-Section InvestigationReport (Sections A-J)"]
    Report --> UI
    UI --> Export["Markdown & JSON Export"]
    UI --> Cleanup["Workspace Cleanup"]
```

## Project Folder Structure

```text
AI-Project-Archaeologist/
├── .streamlit/
│   └── config.toml
├── backend/
│   ├── __init__.py
│   ├── agent.py
│   ├── config.py
│   ├── improvement_agent.py
│   ├── prompts.py
│   ├── schemas.py
│   ├── services/
│   │   ├── __init__.py
│   │   └── repository_service.py
│   └── tools/
│       ├── __init__.py
│       ├── _safety.py
│       ├── code_search.py
│       ├── dependency_analyzer.py
│       ├── file_reader.py
│       ├── git_analyzer.py
│       ├── repository_scanner.py
│       └── syntax_checker.py
├── docs/
│   └── DEMONSTRATION.md
├── frontend/
│   ├── app.py
│   ├── components.py
│   ├── landing.py
│   └── styles.css
├── tests/
│   ├── test_agent.py
│   ├── test_e2e_scenarios.py
│   ├── test_frontend.py
│   ├── test_repository.py
│   └── test_tools.py
├── workspace/
│   └── .gitkeep
├── .env
├── .env.example
├── .gitignore
├── README.md
└── requirements.txt
```

## Two-Agent System & Six Investigation Tools

The system uses a **two-agent LangGraph workflow** (`backend/agent.py` + `backend/improvement_agent.py`) sharing one `AgentState` and one workspace-bound allowlist of **six** read-only tools with per-investigation caching:

- **Agent 1 — Repository Investigation Agent** (`backend/agent.py`): Scans structure, prioritizes `README.md`, manifests, and entrypoints, inspects Git history, detects languages/frameworks, identifies bugs/loopholes/incomplete features, and summarizes verifiable `Agent1Findings`.
- **Agent 2 — Project Improvement Agent** (`backend/improvement_agent.py`): Reviews Agent 1's findings, optionally runs a limited verification pass (`max_verification_calls=3`), translates technical issues into simple everyday English, recommends categorized improvements and feature ideas, and synthesizes the phased `InvestigationReport` (Sections A–J).

1. **`repository_scanner`** (`backend/tools/repository_scanner.py`): Scans directory layout, counts non-binary files/directories, excludes noise (`.git`, `node_modules`, `.venv`, caches, build artifacts), and detects languages and frameworks.
2. **`file_reader`** (`backend/tools/file_reader.py`): Reads relative text files with 1-based line numbers, enforces size/line/character limits, blocks secret files (`.env`, private keys), prevents path traversal/escaping symlinks, and redacts recognizable credentials.
3. **`code_search`** (`backend/tools/code_search.py`): Searches for keywords and incomplete-code markers (`TODO`, `FIXME`, `NotImplementedError`, `pass`/`...` stubs) while distinguishing possible incomplete code from confirmed errors.
4. **`git_analyzer`** (`backend/tools/git_analyzer.py`): Extracts commit history, commit hashes/dates/messages, frequently modified files, latest activity, and a chronological timeline without speculating on why development paused.
5. **`dependency_analyzer`** (`backend/tools/dependency_analyzer.py`): Statically parses `requirements.txt`, `pyproject.toml`, and `package.json`, identifying declared/framework packages and flagging malformed or missing manifests.
6. **`syntax_checker`** (`backend/tools/syntax_checker.py`): Parses Python files using `ast.parse` without importing or executing repository code, reporting confirmed `SyntaxError` locations.

## Installation Instructions

1. **Create and activate a virtual environment:**
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```

2. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

3. **Configure environment variables:**
   ```bash
   cp .env.example .env
   ```

## Environment Variable Configuration

Edit `.env` (excluded from Git via `.gitignore`):

| Variable | Description | Default |
|---|---|---|
| `GEMINI_API_KEY` | Google Gemini API key | *(empty — required for live LLM runs)* |
| `GEMINI_MODEL` | Gemini model name | `gemini-3.5-flash-lite` |
| `WORKSPACE_DIR` | Temporary clone workspace root | `workspace` |
| `MAX_FILE_SIZE` | Max file size in bytes for reading/AST | `1048576` |
| `MAX_TOOL_CALLS` | Max tool calls per investigation | `15` |

## Execution Commands

Launch the Streamlit application from the project root:
```bash
.venv/bin/streamlit run frontend/app.py
```

## Streamlit Community Cloud Deployment

1. Push the repository to GitHub (ensure `.env` and `.streamlit/secrets.toml` are **not** committed).
2. In **Streamlit Community Cloud**, create a new app pointing to your repository:
   - **Main file path**: `frontend/app.py`
   - **Python version**: **3.11** or **3.12** (recommended on Streamlit Community Cloud; also tested locally on Python 3.14)
   - `packages.txt` at the repository root automatically installs `git` for `GitPython`.
   - `requirements.txt` installs all Python dependencies.
3. In **App Settings → Secrets**, configure:
   ```toml
   GEMINI_API_KEY = "your_gemini_api_key"
   GEMINI_MODEL = "gemini-3.5-flash-lite"
   MAX_TOOL_CALLS = "15"
   MAX_FILE_SIZE = "1048576"
   ```
4. **Public Deployment Risks & Mitigations**:
   - **API Quota Abuse**: Bounded by `MAX_TOOL_CALLS=15`, `max_verification_calls=3`, and a server-side concurrency limit (`MAX_CONCURRENT_INVESTIGATIONS=2`). For public deployments, consider restricting app access or monitoring your Gemini API quota.
   - **Oversized Repositories**: Clones are shallow (`depth=1`, `--no-recurse-submodules`), time-bounded (`60s`), and capped at `200 MB` with automatic cleanup in `finally`.
   - **Untrusted Repository Contents**: Repository code is never executed or imported, secrets are redacted, and `GIT_ALLOW_PROTOCOL=https` blocks local/SSH transport.

## Testing Commands

Run the complete automated test suite (uses mocked GitHub clones and mocked Gemini responses):
```bash
.venv/bin/pytest -v
```

## Example Investigation Workflow

1. Enter a public HTTPS GitHub URL (e.g., `https://github.com/owner/project`) in the sidebar.
2. Click **Start Investigation**.
3. `RepositoryService` validates the URL, shallow-clones (`depth=1`, no submodules) into `workspace/<owner>_<repo>_<uuid>`, and passes `RepositoryMetadata` to `investigate_repository`.
4. The LangGraph agent inspects the repository using its six tools, streaming live step updates to the UI.
5. Gemini synthesizes a Pydantic-validated `InvestigationReport` (or an honest `partial`/`failed` fallback on error).
6. Review Project Overview, Development Timeline, Technical Findings, Recovery Roadmap, and Investigation Logs, then download as **Markdown** or **JSON**.
7. Temporary workspace files are automatically deleted in a `finally` block.

## Security Considerations

- `.env` and secret files are excluded from Git and blocked from `file_reader`.
- Recognizable credentials in source/config files are redacted before reaching the LLM.
- Only public `https://github.com/<owner>/<repo>` URLs are accepted; local paths, SSH, and embedded credentials are rejected.
- Cloning disables submodules (`--no-recurse-submodules`), interactive prompts (`GIT_TERMINAL_PROMPT=0`), and `file://` transport (`protocol.file.allow=never`), with timeout and size limits.
- All six tools bind `repo_path` internally and reject `..` traversal and escaping symlinks.
- Untrusted repository code is never executed or imported, and no shell execution tool is exposed to Gemini.

## Known Limitations

- Shallow clones (`depth=1`) limit `git_analyzer` to the latest commit unless a full local/unshallowed clone is investigated.
- `dependency_analyzer` inspects root-level `requirements.txt`, `pyproject.toml`, and `package.json` manifests rather than nested monorepo sub-packages.
- `syntax_checker` uses the host Python interpreter's `ast` grammar (Python 3.14).
- Live Gemini reasoning requires a valid `GEMINI_API_KEY` in `.env`.

## Future Enhancements

- Optional configurable clone depth for deeper Git history timelines.
- Multi-language static AST/linter adapters (e.g., TypeScript/JavaScript parser).
- Monorepo sub-package manifest discovery.
