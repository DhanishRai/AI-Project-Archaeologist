# AI Project Archaeologist — Demonstration & Viva Guide

## 1. Five-Minute Project Demonstration Sequence

1. **Minute 0:00 – 0:45 | Problem & Architecture Overview**
   - Introduce AI Project Archaeologist: an autonomous, evidence-based repository investigator for paused or unfinished projects.
   - Highlight the single-agent LangGraph architecture and strict safety boundaries (read-only tools, no code execution, workspace isolation).
2. **Minute 0:45 – 1:30 | Invalid Input & Security Guardrails**
   - Enter a local path (`/etc/passwd` or `file:///etc/passwd`) in the Streamlit sidebar and click **Start Investigation**.
   - Show immediate URL validation rejection (`Status: Error`) before any Git command runs.
3. **Minute 1:30 – 3:00 | Live Repository Investigation**
   - Enter a public HTTPS GitHub URL and click **Start Investigation**.
   - Point out the live `st.status` progress box: repository cloning, dynamic tool calls (`repository_scanner`, `code_search`, `syntax_checker`, etc.), report synthesis, and automatic workspace cleanup.
4. **Minute 3:00 – 4:15 | Report Sections & Evidence Grounding**
   - Walk through **Project Overview**, **Development Timeline**, **Technical Findings** (severity badges + `confirmed` vs. `hypothesis` + file/line evidence), **Recovery Roadmap** (priority + reason + evidence), and **Investigation Logs**.
5. **Minute 4:15 – 5:00 | Report Export & Automated Tests**
   - Click **Download Markdown (.md)** and **Download JSON (.json)** to demonstrate `st.session_state` persistence without re-calling Gemini.
   - Run `.venv/bin/pytest -v` in terminal to show all 52 automated tests passing.

---

## 2. Explanation of Each Investigation Tool

1. **`repository_scanner`**: Walks the directory tree excluding `.git`, `node_modules`, `.venv`, caches, and binary assets; counts files/directories and identifies languages, frameworks, and key config/entrypoint files.
2. **`file_reader`**: Reads relative file paths with 1-based line numbers, enforces size/line/character limits, blocks `.env`/key files and escaping symlinks, and redacts credentials.
3. **`code_search`**: Searches source files for keywords and incomplete-code indicators (`TODO`, `FIXME`, `NotImplementedError`, `pass`/`...` stubs), capping matches and distinguishing possible incomplete code from confirmed errors.
4. **`git_analyzer`**: Uses GitPython to extract recent commits, hashes, UTC dates, messages, frequently modified files, and a chronological timeline without guessing why development stopped.
5. **`dependency_analyzer`**: Statically parses `requirements.txt`, `pyproject.toml`, and `package.json`, listing declared/framework packages and flagging malformed or missing manifests.
6. **`syntax_checker`**: Runs `ast.parse` on Python files to detect confirmed `SyntaxError`s with filename and line number without ever importing or executing repository code.

---

## 3. Explanation of LangGraph

LangGraph models the investigation as a deterministic, stateful directed graph (`AgentState`):
- `initialize_investigation` seeds the system prompt and repository metadata.
- `investigation_agent` invokes Gemini with the six bound tools.
- `route_agent` conditionally routes to `execute_tools` if tools were requested and `tool_call_count < max_tool_calls`, or to `generate_report` when evidence is sufficient, limits are reached, or an API error occurs.
- `execute_tools` enforces the tool allowlist, truncates outputs, records evidence/history, and loops back to `investigation_agent`.

---

## 4. Explanation of Gemini Integration

`ChatGoogleGenerativeAI` (configured from `GEMINI_API_KEY` and `GEMINI_MODEL`) is used in two ways:
1. **Tool Selection (`bind_tools`)**: Gemini receives the schemas of the six workspace-bound tools and chooses which tool to call next based on prior tool outputs.
2. **Structured Report Synthesis (`with_structured_output(InvestigationReport)`)**: Gemini outputs a Pydantic-validated `InvestigationReport`. If API credentials are missing, rate limits occur, or validation fails, `_build_fallback_report` returns an honest `partial` or `failed` report.

---

## 5. Why This Is an AI Agent Rather Than a Chatbot

- **Autonomous Tool Loop**: It plans multi-step investigations, inspects real repository artifacts via tools, and decides when to stop.
- **Grounded Evidence & Validation**: Every finding is tied to tool-observed file paths, line numbers, or commit hashes, validated with Pydantic.
- **Bounded & Sandboxed Execution**: Enforces `MAX_TOOL_CALLS`, `recursion_limit`, output truncation, path-traversal blocks, and no code execution.

---

## 6. Possible Viva Questions & Short Answers

1. **Why use a single agent instead of multiple agents?**
   A single LangGraph agent with six focused tools keeps state simple, avoids inter-agent overhead, reduces latency/token cost, and fits a one-day maintainable build.
2. **How do you prevent prompt injection from malicious READMEs or comments?**
   System prompts explicitly mark repository text as untrusted data, tools are restricted to a 6-tool read-only allowlist with no shell/code execution, and `repo_path` is bound internally.
3. **Why not execute the cloned repository's tests or install its dependencies?**
   Executing untrusted code or `pip install` on unknown repositories introduces arbitrary code execution risks; static AST parsing and manifest inspection are safe.
4. **What happens if Gemini enters an infinite tool-calling loop?**
   `route_agent` enforces `tool_call_count < max_tool_calls` (default `15`) alongside LangGraph's `recursion_limit`, forcing termination and report generation.
5. **How does the Streamlit UI avoid redundant Gemini API calls on interaction?**
   `InvestigationReport` and `tool_logs` are stored in `st.session_state`, so UI reruns (such as downloading Markdown/JSON) read from session state without re-running the agent.

