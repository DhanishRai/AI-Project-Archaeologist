"""Dashboard section renderers, CSS loader, and report exporters."""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any, Dict, List

import streamlit as st
import streamlit.components.v1 as st_components

from backend.schemas import EvidenceReference, InvestigationReport

_STYLES_PATH = Path(__file__).resolve().parent / "styles.css"

_SEVERITY_STYLES: Dict[str, tuple[str, str]] = {
    "critical": ("#FCA5A5", "#111111"),
    "high": ("#FDBA74", "#111111"),
    "medium": ("#FFDC58", "#111111"),
    "low": ("#DBEAFE", "#111111"),
    "info": ("#E5E7EB", "#111111"),
}


def inject_neobrutalist_styles(theme_mode: str = "light") -> None:
    """Load the Neo-Brutalism stylesheet with Light or Dark CSS variables."""
    if theme_mode == "dark":
        theme_vars = """
        :root {
            --nb-bg: #141416;
            --nb-surface: #1F1F24;
            --nb-text: #F5F5F0;
            --nb-muted: #D1D5DB;
            --nb-border: #F5F5F0;
            --nb-shadow: #000000;
            --nb-accent-yellow: #FFDC58;
            --nb-accent-blue: #93C5FD;
        }
        """
    else:
        theme_vars = """
        :root {
            --nb-bg: #FAF7F0;
            --nb-surface: #FFFFFF;
            --nb-text: #111111;
            --nb-muted: #374151;
            --nb-border: #111111;
            --nb-shadow: #111111;
            --nb-accent-yellow: #FFDC58;
            --nb-accent-blue: #DBEAFE;
        }
        """
    css = _STYLES_PATH.read_text(encoding="utf-8") if _STYLES_PATH.exists() else ""
    st.markdown(f"<style>{theme_vars}\n{css}</style>", unsafe_allow_html=True)


def _badge_html(label: str, *, bg: str = "#FAF7F0", fg: str = "#111111") -> str:
    return f'<span class="nb-badge" style="background:{bg};color:{fg};">{html.escape(label)}</span>'


def _format_evidence_ref(ref: EvidenceReference) -> str:
    loc = f"{ref.source}:{ref.line}" if ref.line is not None else ref.source
    return f"`{loc}` — {ref.detail}"


def report_to_markdown(report: InvestigationReport) -> str:
    """Serialize an InvestigationReport (Sections A-J) into clean Markdown."""
    lines: List[str] = [
        f"# Investigation Report: {report.project_name}",
        "",
        f"- **Status:** {report.status}",
        f"- **Development Stage:** {report.development_stage or 'Unknown'}",
        f"- **Tool Calls Executed:** {report.tool_calls_executed}",
        "",
        "## A. Project Summary",
        f"**What it is:** {report.project_purpose}",
    ]
    if report.problem_solved:
        lines.append(f"**Problem it solves:** {report.problem_solved}")
    if report.how_it_works:
        lines.append(f"**How it works:** {report.how_it_works}")
    if report.target_users:
        lines.append(f"**Who might use it:** {report.target_users}")

    lines.extend(["", "### Main Functionalities"])
    lines.extend(f"- {item}" for item in (report.implemented_features or ["None documented."]))

    lines.extend(["", "## B. Technology Stack"])
    if report.technologies:
        for tech in report.technologies:
            lines.append(f"- **{tech.name}** ({tech.category}): {tech.purpose}")
    elif report.detected_technology_stack:
        lines.extend(f"- {t}" for t in report.detected_technology_stack)
    else:
        lines.append("- None detected.")

    lines.extend(["", "## C. Project Structure & Architecture", report.project_structure_summary or "Not available."])
    if report.important_folders:
        lines.append(f"**Important Folders:** {', '.join(report.important_folders)}")
    if report.entry_points:
        lines.append(f"**Entry Points:** {', '.join(report.entry_points)}")
    if report.component_communication:
        lines.append(f"**How Components Communicate:** {report.component_communication}")
    if report.architecture_diagram:
        lines.extend(["", "```mermaid", report.architecture_diagram, "```"])

    lines.extend(["", "## D. What Is Wrong With This Project?"])
    if report.detailed_issues:
        for issue in report.detailed_issues:
            lines.extend([
                f"### [{issue.priority.upper()}] {issue.problem} ({issue.status})",
                f"- **Explanation:** {issue.simple_explanation}",
                f"- **Why it matters:** {issue.why_it_matters}",
                f"- **Recommended solution:** {issue.recommended_solution}",
            ])
            for ev in issue.evidence:
                lines.append(f"  - Evidence: {_format_evidence_ref(ev)}")
            lines.append("")
    elif report.technical_findings:
        for f in report.technical_findings:
            lines.append(f"- **[{f.severity.upper()}] {f.title}**: {f.description}")
    else:
        lines.append("- No confirmed issues recorded.")

    lines.extend(["", "## E. Loopholes & Weaknesses"])
    if report.loopholes_and_weaknesses:
        for item in report.loopholes_and_weaknesses:
            lines.extend([
                f"### [{item.severity.upper()}] {item.title} ({item.category} — {item.status})",
                f"- **Explanation:** {item.simple_explanation}",
                f"- **Why it matters:** {item.why_it_matters}",
                f"- **Recommendation:** {item.recommendation}",
            ])
    else:
        lines.append("- No specific loopholes recorded.")

    lines.extend(["", "## F. Where the Project Is Lagging Behind"])
    lines.extend(f"- {item}" for item in (report.lagging_areas or report.current_project_limitations or ["None noted."]))

    lines.extend(["", "## G. How to Improve the Project"])
    imp = report.categorized_improvements
    for label, items in (
        ("Essential", imp.essential),
        ("Performance", imp.performance),
        ("Security", imp.security),
        ("Architecture", imp.architecture),
        ("Code Quality", imp.code_quality),
        ("User Experience", imp.user_experience),
        ("Testing", imp.testing),
        ("Documentation", imp.documentation),
    ):
        if items:
            lines.append(f"### {label}")
            lines.extend(f"- {x}" for x in items)

    lines.extend(["", "## H. Feature Enhancement Ideas"])
    if report.feature_suggestions:
        for feat in report.feature_suggestions:
            lines.extend([
                f"### {feat.name} (Difficulty: {feat.difficulty})",
                f"- **What it does:** {feat.description}",
                f"- **Why useful:** {feat.usefulness}",
                f"- **Where it fits:** {feat.integration_location}",
            ])
    else:
        lines.append("- None suggested.")

    lines.extend(["", "## I. Complete Project Improvement Roadmap"])
    if report.roadmap_phases:
        for phase in report.roadmap_phases:
            lines.extend([
                f"### Phase {phase.phase_number}: {phase.title} (Priority: {phase.priority}, Difficulty: {phase.difficulty})",
                f"**Objective:** {phase.objective}",
                f"**Reason:** {phase.reason}",
                f"**Expected Outcome:** {phase.expected_outcome}",
            ])
            lines.extend(f"- {t}" for t in phase.tasks)
            lines.append("")
    elif report.prioritized_recovery_roadmap:
        for idx, task in enumerate(report.prioritized_recovery_roadmap, start=1):
            lines.append(f"{idx}. **[{task.priority.upper()}] {task.title}** — {task.reason}")
    else:
        lines.append("- No roadmap phases generated.")

    lines.extend(["", "## J. Git Development History"])
    if report.development_timeline:
        for ev in report.development_timeline:
            sha = f" (`{ev.commit_sha}`)" if ev.commit_sha else ""
            lines.append(f"- **{ev.date}**{sha}: {ev.summary}")
    else:
        lines.append("- No commit history available.")

    lines.extend(["", "## Investigation Coverage & Limitations"])
    for item in report.investigation_limitations + report.unsupported_analysis_notes:
        lines.append(f"- {item}")

    return "\n".join(lines).strip() + "\n"


def report_to_json(report: InvestigationReport) -> str:
    """Serialize an InvestigationReport into formatted JSON."""
    return report.model_dump_json(indent=2)


def render_overview_section(report: InvestigationReport) -> None:
    """Render Overview view (Section A + important findings + recommended next steps)."""
    status_bg = "#A7F3D0" if report.status == "completed" else ("#FFDC58" if report.status == "partial" else "#FCA5A5")
    st.markdown(
        f'<div class="nb-card">'
        f'{_badge_html(f"Status: {report.status}", bg=status_bg)}'
        f'{_badge_html(f"Stage: {report.development_stage or "Unknown"}", bg="#DBEAFE")}'
        f'{_badge_html(f"Tool Calls: {report.tool_calls_executed}", bg="#FAF7F0")}'
        f'<h2 style="margin:0.5rem 0 0.25rem 0;">{html.escape(report.project_name)}</h2>'
        f'<p style="margin:0;">{html.escape(report.project_purpose)}</p>'
        f"</div>",
        unsafe_allow_html=True,
    )

    c1, c2 = st.columns(2)
    with c1:
        if report.problem_solved:
            st.markdown(f"**Problem It Solves**\n\n{report.problem_solved}")
        if report.how_it_works:
            st.markdown(f"**How It Works**\n\n{report.how_it_works}")
    with c2:
        if report.target_users:
            st.markdown(f"**Who Might Use It**\n\n{report.target_users}")
        st.markdown("**Main Features**")
        if report.implemented_features:
            for feat in report.implemented_features:
                st.markdown(f"- {feat}")
        else:
            st.caption("None documented.")

    col_left, col_right = st.columns(2)
    with col_left:
        st.subheader("Important Findings")
        if report.detailed_issues:
            for issue in report.detailed_issues[:5]:
                st.markdown(f"- **[{issue.priority.upper()}] {issue.problem}**: {issue.simple_explanation}")
        elif report.technical_findings:
            for finding in report.technical_findings[:5]:
                st.markdown(f"- **[{finding.severity.upper()}] {finding.title}**: {finding.description}")
        else:
            st.caption("No confirmed issues recorded.")

    with col_right:
        st.subheader("Recommended Next Steps")
        if report.roadmap_phases:
            for phase in report.roadmap_phases[:3]:
                st.markdown(f"- **Phase {phase.phase_number} ({phase.priority.upper()}):** {phase.title} — {phase.objective}")
        elif report.prioritized_recovery_roadmap:
            for task in report.prioritized_recovery_roadmap[:3]:
                st.markdown(f"- **[{task.priority.upper()}] {task.title}**: {task.reason}")
        else:
            st.caption("No recovery steps generated.")


def render_tech_stack_section(report: InvestigationReport) -> None:
    """Render Tech Stack view (Section B)."""
    if report.technologies:
        for tech in report.technologies:
            ev_text = f"<br><span class='nb-muted'>Evidence: {html.escape(tech.evidence)}</span>" if tech.evidence else ""
            st.markdown(
                f'<div class="nb-card">'
                f'{_badge_html(tech.category, bg="#FFDC58")}'
                f'<strong>{html.escape(tech.name)}</strong>'
                f'<p style="margin:0.35rem 0 0 0;">{html.escape(tech.purpose)}</p>'
                f"{ev_text}</div>",
                unsafe_allow_html=True,
            )
    elif report.detected_technology_stack:
        chips = "".join(f'<span class="nb-chip">{html.escape(t)}</span>' for t in report.detected_technology_stack)
        st.markdown(chips, unsafe_allow_html=True)
    else:
        st.caption("No technologies detected from repository evidence.")


def _build_interactive_architecture_html(report: InvestigationReport, theme_mode: str = "light") -> str:
    """Build an interactive Neo-Brutalist folder/file architecture diagram in HTML/SVG/JS."""
    is_dark = theme_mode == "dark"
    bg = "#141416" if is_dark else "#FAF7F0"
    surface = "#1F1F24" if is_dark else "#FFFFFF"
    text = "#F5F5F0" if is_dark else "#111111"
    muted = "#D1D5DB" if is_dark else "#4B5563"
    border = "#F5F5F0" if is_dark else "#111111"
    shadow = "#000000" if is_dark else "#111111"
    folder_bg = "#93C5FD" if is_dark else "#DBEAFE"

    file_meta_map: Dict[str, Dict[str, str]] = {}
    for item in report.important_files:
        file_meta_map[item.path] = {"role": item.role, "description": item.description}

    folders_dict: Dict[str, List[str]] = {}
    all_paths = list(report.files_preview)
    for ep in report.entry_points:
        if ep not in all_paths:
            all_paths.append(ep)
    for item in report.important_files:
        if item.path not in all_paths:
            all_paths.append(item.path)

    for path in sorted(set(all_paths)):
        if "/" in path:
            top_folder = path.split("/", 1)[0]
            folders_dict.setdefault(top_folder, []).append(path)
        else:
            folders_dict.setdefault("(root)", []).append(path)

    for folder in report.important_folders:
        folders_dict.setdefault(folder, [])

    diagram_data = {
        "projectName": report.project_name,
        "fileCount": report.file_count or len(all_paths),
        "dirCount": report.directory_count or max(0, len([k for k in folders_dict if k != "(root)"])),
        "entryPoints": list(report.entry_points),
        "folders": [
            {"name": k, "files": v}
            for k, v in sorted(folders_dict.items(), key=lambda x: (x[0] != "(root)", x[0]))
        ],
        "fileMeta": file_meta_map,
        "communication": report.component_communication or "Click any folder to expand its files, or click a file to inspect its role.",
    }

    data_json = json.dumps(diagram_data).replace("</", "<\\/")
    return f"""
<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8" />
<style>
  * {{ box-sizing: border-box; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }}
  body {{ margin: 0; padding: 12px; background: {bg}; color: {text}; }}
  .toolbar {{ display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px; margin-bottom: 12px; }}
  .btn {{ background: {surface}; color: {text}; border: 2px solid {border}; padding: 5px 10px; font-weight: 700; font-size: 12px; cursor: pointer; box-shadow: 2px 2px 0 {shadow}; transition: transform .12s ease, box-shadow .12s ease; }}
  .btn:hover {{ transform: translate(-1px, -1px); box-shadow: 4px 4px 0 {shadow}; }}
  .btn-yellow {{ background: #FFDC58; color: #111111; }}
  .root-wrap {{ display: flex; flex-direction: column; align-items: center; }}
  .root-node {{ background: #FFDC58; color: #111111; border: 2.5px solid {border}; box-shadow: 4px 4px 0 {shadow}; padding: 10px 18px; font-weight: 900; font-size: 15px; text-align: center; }}
  .root-sub {{ font-size: 11px; font-weight: 700; margin-top: 3px; font-family: monospace; }}
  .stem {{ width: 3px; height: 20px; background: {border}; }}
  .hbar {{ width: 86%; height: 3px; background: {border}; margin-bottom: 14px; }}
  .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 12px; width: 100%; align-items: start; }}
  .folder-card {{ background: {surface}; border: 2.5px solid {border}; box-shadow: 4px 4px 0 {shadow}; transition: transform .14s ease, box-shadow .14s ease; }}
  .folder-card:hover {{ transform: translate(-2px, -2px); box-shadow: 6px 6px 0 {shadow}; }}
  .folder-hdr {{ background: {folder_bg}; color: #111111; border-bottom: 2px solid {border}; padding: 8px 10px; font-weight: 800; font-size: 13px; cursor: pointer; display: flex; justify-content: space-between; align-items: center; user-select: none; }}
  .folder-count {{ background: #FFDC58; color: #111111; border: 1.5px solid #111111; padding: 1px 6px; font-size: 11px; font-family: monospace; }}
  .file-list {{ padding: 6px; display: flex; flex-direction: column; gap: 5px; }}
  .file-list.collapsed {{ display: none; }}
  .file-item {{ background: {bg}; color: {text}; border: 1.5px solid {border}; padding: 5px 8px; font-size: 12px; font-family: monospace; cursor: pointer; display: flex; justify-content: space-between; align-items: center; gap: 6px; transition: transform .1s ease, background .1s ease; }}
  .file-item:hover {{ transform: translate(-1px, -1px); background: #FFDC58; color: #111111; }}
  .file-item.selected {{ background: #FFDC58; color: #111111; font-weight: 800; }}
  .ep-tag {{ background: #A7F3D0; color: #111111; border: 1.5px solid #111111; padding: 0 4px; font-size: 10px; font-weight: 800; }}
  .inspector {{ margin-top: 14px; background: {surface}; border: 2.5px solid {border}; box-shadow: 4px 4px 0 {shadow}; padding: 10px 12px; }}
  .inspector-title {{ font-weight: 800; font-size: 13px; margin-bottom: 4px; }}
  .inspector-body {{ font-size: 12.5px; color: {muted}; line-height: 1.4; }}
</style>
</head>
<body>
  <div class="toolbar">
    <div style="font-weight:800;font-size:13px;">Interactive Architecture &amp; File Explorer</div>
    <div style="display:flex;gap:8px;">
      <button class="btn btn-yellow" onclick="toggleAll(true)">Expand All</button>
      <button class="btn" onclick="toggleAll(false)">Collapse All</button>
    </div>
  </div>
  <div class="root-wrap">
    <div class="root-node">
      <div id="rootName"></div>
      <div class="root-sub" id="rootStats"></div>
    </div>
    <div class="stem"></div>
    <div class="hbar"></div>
    <div class="grid" id="folderGrid"></div>
  </div>
  <div class="inspector">
    <div class="inspector-title" id="inspTitle">Node Inspector</div>
    <div class="inspector-body" id="inspBody"></div>
  </div>
<script>
  const DATA = {data_json};
  document.getElementById("rootName").textContent = DATA.projectName;
  document.getElementById("rootStats").textContent = DATA.fileCount + " files · " + DATA.dirCount + " folders";
  document.getElementById("inspBody").textContent = DATA.communication;

  const grid = document.getElementById("folderGrid");
  const entrySet = new Set(DATA.entryPoints || []);

  function render() {{
    grid.innerHTML = "";
    DATA.folders.forEach((folder, idx) => {{
      const card = document.createElement("div");
      card.className = "folder-card";

      const hdr = document.createElement("div");
      hdr.className = "folder-hdr";
      const isOpen = idx < 4;
      hdr.innerHTML = `<span>▾ ${{folder.name === "(root)" ? "/ (root)" : folder.name + "/"}}</span><span class="folder-count">${{folder.files.length}}</span>`;

      const list = document.createElement("div");
      list.className = isOpen ? "file-list" : "file-list collapsed";

      hdr.onclick = () => {{
        const collapsed = list.classList.toggle("collapsed");
        hdr.querySelector("span").textContent = (collapsed ? "▸ " : "▾ ") + (folder.name === "(root)" ? "/ (root)" : folder.name + "/");
      }};

      if (folder.files.length === 0) {{
        const empty = document.createElement("div");
        empty.style.cssText = "font-size:11px;opacity:0.75;padding:4px 6px;";
        empty.textContent = "Empty or excluded files only";
        list.appendChild(empty);
      }} else {{
        folder.files.forEach((filePath) => {{
          const row = document.createElement("div");
          row.className = "file-item";
          const shortName = filePath.includes("/") ? filePath.split("/").slice(1).join("/") : filePath;
          const isEp = entrySet.has(filePath);
          row.innerHTML = `<span style="overflow:hidden;text-overflow:ellipsis;">${{shortName}}</span>` + (isEp ? '<span class="ep-tag">ENTRY</span>' : "");
          row.onclick = (e) => {{
            e.stopPropagation();
            document.querySelectorAll(".file-item.selected").forEach(el => el.classList.remove("selected"));
            row.classList.add("selected");
            const meta = DATA.fileMeta[filePath];
            document.getElementById("inspTitle").textContent = "File: " + filePath + (isEp ? " [Entry Point]" : "");
            if (meta) {{
              document.getElementById("inspBody").textContent = meta.role + " — " + meta.description;
            }} else if (isEp) {{
              document.getElementById("inspBody").textContent = "Application entry point detected in repository.";
            }} else {{
              document.getElementById("inspBody").textContent = "Source/config file inside " + (folder.name === "(root)" ? "repository root." : folder.name + "/ folder.");
            }}
          }};
          list.appendChild(row);
        }});
      }}

      card.appendChild(hdr);
      card.appendChild(list);
      grid.appendChild(card);
    }});
  }}

  function toggleAll(expand) {{
    document.querySelectorAll(".folder-card").forEach(card => {{
      const list = card.querySelector(".file-list");
      const label = card.querySelector(".folder-hdr span");
      if (expand) {{
        list.classList.remove("collapsed");
        label.textContent = label.textContent.replace(/^▸/, "▾");
      }} else {{
        list.classList.add("collapsed");
        label.textContent = label.textContent.replace(/^▾/, "▸");
      }}
    }});
  }}

  render();
</script>
</body>
</html>
"""


def render_repository_explorer_section(report: InvestigationReport, theme_mode: str = "light") -> None:
    """Render Repository Explorer view (Section C) with interactive visual architecture diagram."""
    st.markdown(
        f'<div class="nb-card"><strong>Structure Summary</strong>'
        f'<p style="margin:0.35rem 0 0 0;">{html.escape(report.project_structure_summary or "No structure summary available.")}</p>'
        f'<p class="nb-muted" style="margin:0.35rem 0 0 0;">'
        f'Scanned files: <strong>{report.file_count}</strong> &nbsp;|&nbsp; '
        f'Directories: <strong>{report.directory_count}</strong></p>'
        f"</div>",
        unsafe_allow_html=True,
    )

    st.subheader("Interactive Architecture & Folder Diagram")
    st_components.html(
        _build_interactive_architecture_html(report, theme_mode=theme_mode),
        height=480,
        scrolling=True,
    )

    c1, c2 = st.columns(2)
    with c1:
        st.subheader("Important Folders")
        for folder in report.important_folders or ["Root only"]:
            st.markdown(f"- `{folder}`")
        st.subheader("Entry Points")
        for ep in report.entry_points or ["None identified"]:
            st.markdown(f"- `{ep}`")

    with c2:
        st.subheader("Important Files")
        if report.important_files:
            for item in report.important_files:
                st.markdown(f"- **`{item.path}`** ({item.role}): {item.description}")
        else:
            st.caption("No key file summaries recorded.")

    if report.files_preview:
        with st.expander(f"Repository File List ({len(report.files_preview)} shown)", expanded=False):
            st.code("\n".join(report.files_preview), language="text")

    if report.component_communication or report.architecture_maintainability:
        st.subheader("Project Architecture")
        if report.component_communication:
            st.markdown(f"**How Components Communicate:** {report.component_communication}")
        if report.architecture_maintainability:
            st.markdown(f"**Maintainability:** {report.architecture_maintainability}")
        for imp in report.architecture_improvements:
            st.markdown(f"- {imp}")

    if report.architecture_diagram:
        st.subheader("Architecture Diagram")
        st.code(report.architecture_diagram, language="mermaid")

    if report.inspected_areas or report.uninspected_areas:
        with st.expander("Inspection Coverage", expanded=False):
            if report.inspected_areas:
                st.markdown("**Inspected:** " + ", ".join(report.inspected_areas))
            if report.uninspected_areas:
                st.markdown("**Not Inspected:** " + ", ".join(report.uninspected_areas))


def render_issues_and_loopholes_section(report: InvestigationReport) -> None:
    """Render Issues & Loopholes view (Sections D, E, F) with severity and category filters."""
    loophole_categories = sorted({item.category for item in report.loopholes_and_weaknesses})
    category_options = ["Confirmed Problems", "Potential Weaknesses", "Improvement Opportunities"] + [
        c for c in loophole_categories if c not in {"Confirmed Problems", "Potential Weaknesses", "Improvement Opportunities"}
    ]

    f_col1, f_col2 = st.columns(2)
    with f_col1:
        sev_filter = st.multiselect(
            "Filter by Severity / Priority",
            options=["critical", "high", "medium", "low", "info"],
            default=["critical", "high", "medium", "low", "info"],
            key="issues_severity_filter",
        )
    with f_col2:
        cat_filter = st.multiselect(
            "Filter by Issue Category",
            options=category_options,
            default=category_options,
            key="issues_category_filter",
        )

    if "Confirmed Problems" in cat_filter:
        st.subheader("What Is Wrong With This Project")
        if report.detailed_issues:
            filtered = [i for i in report.detailed_issues if i.priority in sev_filter]
            if not filtered:
                st.caption("No issues match the selected severity filter.")
            for issue in filtered:
                bg, fg = _SEVERITY_STYLES.get(issue.priority, ("#E5E7EB", "#111111"))
                with st.expander(f"[{issue.priority.upper()}] {issue.problem} ({issue.status})", expanded=True):
                    st.markdown(
                        f"{_badge_html(issue.priority, bg=bg, fg=fg)}{_badge_html(issue.status, bg='#DBEAFE')}",
                        unsafe_allow_html=True,
                    )
                    st.markdown(f"**Simple Explanation:** {issue.simple_explanation}")
                    st.markdown(f"**Why It Matters:** {issue.why_it_matters}")
                    st.markdown(f"**Suggested Solution:** {issue.recommended_solution}")
                    for ev in issue.evidence:
                        st.markdown(f"- {_format_evidence_ref(ev)}")
        elif report.technical_findings:
            for f in [x for x in report.technical_findings if x.severity in sev_filter]:
                bg, fg = _SEVERITY_STYLES.get(f.severity, ("#E5E7EB", "#111111"))
                with st.expander(f"[{f.severity.upper()}] {f.title} ({f.status})", expanded=True):
                    st.markdown(
                        f"{_badge_html(f.severity, bg=bg, fg=fg)}{_badge_html(f.status, bg='#DBEAFE')}",
                        unsafe_allow_html=True,
                    )
                    st.write(f.description)
                    for ev in f.evidence:
                        st.markdown(f"- {_format_evidence_ref(ev)}")
        else:
            st.caption("No confirmed issues recorded in this repository.")

    st.subheader("Loopholes & Weaknesses")
    if report.loopholes_and_weaknesses:
        filtered_loopholes = [
            x
            for x in report.loopholes_and_weaknesses
            if x.severity in sev_filter
            and (
                x.category in cat_filter
                or (x.status == "potential_weakness" and "Potential Weaknesses" in cat_filter)
                or (x.status == "improvement_opportunity" and "Improvement Opportunities" in cat_filter)
                or (x.status == "confirmed" and "Confirmed Problems" in cat_filter)
            )
        ]
        if not filtered_loopholes:
            st.caption("No loopholes match the selected filters.")
        for item in filtered_loopholes:
            bg, fg = _SEVERITY_STYLES.get(item.severity, ("#E5E7EB", "#111111"))
            with st.expander(f"[{item.severity.upper()}] {item.title} — {item.category}", expanded=False):
                st.markdown(
                    f"{_badge_html(item.severity, bg=bg, fg=fg)}{_badge_html(item.status, bg='#FAF7F0')}",
                    unsafe_allow_html=True,
                )
                st.markdown(f"**Simple Explanation:** {item.simple_explanation}")
                st.markdown(f"**Why It Matters:** {item.why_it_matters}")
                st.markdown(f"**Suggested Fix:** {item.recommendation}")
                for ev in item.evidence:
                    st.markdown(f"- {_format_evidence_ref(ev)}")
    else:
        st.caption("No specific loopholes recorded.")

    if report.lagging_areas or report.current_project_limitations:
        st.subheader("Where the Project Is Lagging Behind")
        for area in report.lagging_areas or report.current_project_limitations:
            st.markdown(f"- {area}")


def render_development_history_section(report: InvestigationReport) -> None:
    """Render Development History view (Section J)."""
    if report.development_timeline:
        rows = [
            {
                "Date": ev.date,
                "Commit": (ev.commit_sha[:10] if ev.commit_sha else "—"),
                "Message": ev.summary,
            }
            for ev in report.development_timeline
        ]
        st.table(rows)
    else:
        st.caption("No Git commit timeline available.")

    c1, c2 = st.columns(2)
    with c1:
        st.subheader("Frequently Modified Files")
        for f in report.frequently_modified_files or ["None recorded"]:
            st.markdown(f"- `{f}`")
    with c2:
        st.subheader("Possible Unfinished Areas")
        for u in report.unfinished_areas or report.potentially_incomplete_features or ["None identified"]:
            st.markdown(f"- {u}")


def render_improvements_section(report: InvestigationReport) -> None:
    """Render Categorized Improvements view (Section G)."""
    imp = report.categorized_improvements
    categories = [
        ("Essential Improvements", imp.essential, "#FCA5A5"),
        ("Code Quality", imp.code_quality, "#FFDC58"),
        ("Architecture", imp.architecture, "#DBEAFE"),
        ("Performance", imp.performance, "#A7F3D0"),
        ("Security", imp.security, "#FDBA74"),
        ("User Experience", imp.user_experience, "#FAF7F0"),
        ("Testing", imp.testing, "#DBEAFE"),
        ("Documentation", imp.documentation, "#FAF7F0"),
    ]
    any_shown = False
    for title, items, bg in categories:
        if items:
            any_shown = True
            items_html = "".join(f"<li>{html.escape(i)}</li>" for i in items)
            st.markdown(
                f'<div class="nb-card">'
                f'{_badge_html(title, bg=bg)}'
                f'<ul style="margin:0.5rem 0 0 1.1rem;">{items_html}</ul>'
                f"</div>",
                unsafe_allow_html=True,
            )
    if not any_shown:
        st.caption("No categorized improvements generated.")


def render_feature_suggestions_section(report: InvestigationReport) -> None:
    """Render Feature Suggestions view (Section H)."""
    if not report.feature_suggestions:
        st.caption("No feature suggestions generated.")
        return

    for feat in report.feature_suggestions:
        st.markdown(
            f'<div class="nb-card">'
            f'{_badge_html(f"Difficulty: {feat.difficulty}", bg="#DBEAFE")}'
            f'<strong>{html.escape(feat.name)}</strong>'
            f'<p style="margin:0.4rem 0 0.25rem 0;">{html.escape(feat.description)}</p>'
            f'<p class="nb-muted" style="margin:0;"><strong>Benefits:</strong> {html.escape(feat.usefulness)}<br>'
            f'<strong>How it fits:</strong> <code>{html.escape(feat.integration_location)}</code></p>'
            f"</div>",
            unsafe_allow_html=True,
        )


def render_recovery_roadmap_section(report: InvestigationReport) -> None:
    """Render Recovery Roadmap view (Section I)."""
    if report.roadmap_phases:
        for phase in report.roadmap_phases:
            bg, fg = _SEVERITY_STYLES.get(phase.priority, ("#E5E7EB", "#111111"))
            tasks_html = "".join(f"<li>{html.escape(t)}</li>" for t in phase.tasks)
            files_html = (
                f'<p class="nb-muted" style="margin:0.25rem 0;"><strong>Relevant files:</strong> '
                f'{", ".join(f"<code>{html.escape(f)}</code>" for f in phase.relevant_files)}</p>'
                if phase.relevant_files
                else ""
            )
            st.markdown(
                f'<div class="nb-card">'
                f'{_badge_html(f"Phase {phase.phase_number}", bg="#FFDC58")}'
                f'{_badge_html(f"Priority: {phase.priority}", bg=bg, fg=fg)}'
                f'{_badge_html(f"Difficulty: {phase.difficulty}", bg="#DBEAFE")}'
                f'<strong style="font-size:1.05rem;">{html.escape(phase.title)}</strong>'
                f'<p style="margin:0.4rem 0 0.25rem 0;"><strong>Objective:</strong> {html.escape(phase.objective)}</p>'
                f'<p style="margin:0 0 0.35rem 0;"><strong>Why:</strong> {html.escape(phase.reason)}</p>'
                f'<ul style="margin:0 0 0.35rem 1.15rem;">{tasks_html}</ul>'
                f"{files_html}"
                f'<p class="nb-muted" style="margin:0;"><strong>Expected Outcome:</strong> {html.escape(phase.expected_outcome)}</p>'
                f"</div>",
                unsafe_allow_html=True,
            )
    elif report.prioritized_recovery_roadmap:
        for idx, task in enumerate(report.prioritized_recovery_roadmap, start=1):
            bg, fg = _SEVERITY_STYLES.get(task.priority, ("#E5E7EB", "#111111"))
            st.markdown(
                f'<div class="nb-card">'
                f'{_badge_html(f"#{idx}", bg="#FFDC58")}'
                f'{_badge_html(f"Priority: {task.priority}", bg=bg, fg=fg)}'
                f'<strong>{html.escape(task.title)}</strong>'
                f'<p style="margin:0.35rem 0 0 0;">{html.escape(task.reason)}</p>'
                f"</div>",
                unsafe_allow_html=True,
            )
    else:
        st.caption("No roadmap phases generated.")


def render_agent_activity_section(tool_logs: List[Dict[str, Any]], report: InvestigationReport) -> None:
    """Render Agent Activity view."""
    c1, c2, c3 = st.columns(3)
    with c1:
        st.markdown(
            f'<div class="nb-card-yellow"><strong>Investigation Agent (Agent 1)</strong><br>{html.escape(report.agent1_status)}</div>',
            unsafe_allow_html=True,
        )
    with c2:
        st.markdown(
            f'<div class="nb-card-blue"><strong>Improvement Agent (Agent 2)</strong><br>{html.escape(report.agent2_status)}</div>',
            unsafe_allow_html=True,
        )
    with c3:
        st.markdown(
            f'<div class="nb-card"><strong>Tools Executed</strong><br>{report.tool_calls_executed}</div>',
            unsafe_allow_html=True,
        )

    st.subheader("Tool Execution History")
    records = tool_logs or [r.model_dump() for r in report.tool_execution_history]
    if records:
        rows = [
            {
                "Step": entry.get("step", "?"),
                "Agent": entry.get("agent", "investigation_agent"),
                "Tool": entry.get("tool_name", "unknown"),
                "Status": entry.get("status", "unknown"),
                "Duration (ms)": entry.get("duration_ms") if entry.get("duration_ms") is not None else "—",
                "Summary": entry.get("summary", ""),
            }
            for entry in records
        ]
        st.table(rows)
    else:
        st.caption("No tool executions recorded.")

    if report.investigation_limitations or report.unsupported_analysis_notes:
        st.subheader("Errors, Warnings & Analysis Limits")
        for note in report.investigation_limitations + report.unsupported_analysis_notes:
            st.markdown(f"- {note}")


def render_export_report_section(report: InvestigationReport) -> None:
    """Render Export Report view."""
    safe_name = report.project_name.replace(" ", "_").lower() or "investigation"
    col1, col2 = st.columns(2)
    with col1:
        st.download_button(
            label="Download Markdown (.md)",
            data=report_to_markdown(report),
            file_name=f"{safe_name}_archaeology_report.md",
            mime="text/markdown",
            use_container_width=True,
        )
    with col2:
        st.download_button(
            label="Download JSON (.json)",
            data=report_to_json(report),
            file_name=f"{safe_name}_archaeology_report.json",
            mime="application/json",
            use_container_width=True,
        )
