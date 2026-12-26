"""Static dependency manifest analyzer for Python and JavaScript/TypeScript projects."""

from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path
from typing import Dict, List, Set

from backend.schemas import EvidenceItem, ToolResult
from backend.tools._safety import UnsafePathError, iter_safe_repo_files, validate_repo_root

_FRAMEWORK_PACKAGES: Dict[str, str] = {
    "streamlit": "Streamlit",
    "fastapi": "FastAPI",
    "flask": "Flask",
    "django": "Django",
    "langgraph": "LangGraph",
    "langchain": "LangChain",
    "langchain-google-genai": "LangChain Google GenAI",
    "google-genai": "Google GenAI SDK",
    "pydantic": "Pydantic",
    "pytest": "Pytest",
    "sqlalchemy": "SQLAlchemy",
    "react": "React",
    "next": "Next.js",
    "express": "Express",
    "vue": "Vue",
    "vite": "Vite",
    "tailwindcss": "Tailwind CSS",
}

_REQ_NAME_RE = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)(.*)$")


def _parse_requirements_txt(content: str) -> tuple[List[Dict[str, str]], List[str]]:
    deps: List[Dict[str, str]] = []
    issues: List[str] = []
    seen: Dict[str, str] = {}

    for line_no, raw_line in enumerate(content.splitlines(), start=1):
        line = raw_line.split("#", 1)[0].strip()
        if not line:
            continue
        if line.startswith(("-r ", "--requirement", "-e ", "--editable", "-c ", "--")):
            deps.append({"name": line, "spec": "pip-option", "source": "requirements.txt"})
            continue

        match = _REQ_NAME_RE.match(line)
        if not match:
            issues.append(f"Line {line_no}: unrecognized requirement format '{raw_line.strip()}'")
            continue

        pkg_name = match.group(1).strip()
        spec = match.group(2).strip() or "unspecified"
        norm_name = pkg_name.lower()
        if norm_name in seen and seen[norm_name] != spec:
            issues.append(
                f"Line {line_no}: duplicate package '{pkg_name}' with differing specifiers "
                f"('{seen[norm_name]}' vs '{spec}')"
            )
        seen[norm_name] = spec
        deps.append({"name": pkg_name, "spec": spec, "source": "requirements.txt"})

    return deps, issues


def _parse_pyproject_toml(content: str) -> tuple[List[Dict[str, str]], List[str]]:
    deps: List[Dict[str, str]] = []
    issues: List[str] = []

    try:
        data = tomllib.loads(content)
    except tomllib.TOMLDecodeError as exc:
        return [], [f"Malformed pyproject.toml: {exc}"]

    if not isinstance(data, dict):
        return [], ["Malformed pyproject.toml: root is not a TOML table."]

    project_section = data.get("project")
    if isinstance(project_section, dict):
        raw_deps = project_section.get("dependencies", [])
        if isinstance(raw_deps, list):
            for item in raw_deps:
                if isinstance(item, str):
                    match = _REQ_NAME_RE.match(item.strip())
                    if match:
                        deps.append({
                            "name": match.group(1),
                            "spec": match.group(2).strip() or "unspecified",
                            "source": "pyproject.toml",
                        })
                    else:
                        issues.append(f"Unrecognized PEP 621 dependency entry: '{item}'")
        else:
            issues.append("[project].dependencies is not a list.")

        opt_deps = project_section.get("optional-dependencies", {})
        if isinstance(opt_deps, dict):
            for group_name, group_list in opt_deps.items():
                if isinstance(group_list, list):
                    for item in group_list:
                        if isinstance(item, str):
                            match = _REQ_NAME_RE.match(item.strip())
                            if match:
                                deps.append({
                                    "name": match.group(1),
                                    "spec": match.group(2).strip() or "unspecified",
                                    "source": f"pyproject.toml[{group_name}]",
                                })

    poetry_deps = data.get("tool", {}).get("poetry", {}).get("dependencies")
    if isinstance(poetry_deps, dict):
        for pkg_name, spec in poetry_deps.items():
            if str(pkg_name).lower() == "python":
                continue
            deps.append({
                "name": str(pkg_name),
                "spec": str(spec),
                "source": "pyproject.toml[tool.poetry]",
            })

    return deps, issues


def _parse_package_json(content: str) -> tuple[List[Dict[str, str]], List[str]]:
    deps: List[Dict[str, str]] = []
    issues: List[str] = []

    try:
        data = json.loads(content)
    except json.JSONDecodeError as exc:
        return [], [f"Malformed package.json: {exc}"]

    if not isinstance(data, dict):
        return [], ["Malformed package.json: root JSON value must be an object."]

    for section_name in ("dependencies", "devDependencies", "peerDependencies"):
        section = data.get(section_name)
        if section is None:
            continue
        if not isinstance(section, dict):
            issues.append(f"package.json '{section_name}' is not an object.")
            continue
        for pkg_name, spec in section.items():
            deps.append({
                "name": str(pkg_name),
                "spec": str(spec),
                "source": f"package.json:{section_name}",
            })

    return deps, issues


def analyze_dependencies(repo_path: str | Path) -> ToolResult:
    """Inspect requirements.txt, pyproject.toml, and package.json without installing anything."""
    try:
        root = validate_repo_root(repo_path)
    except UnsafePathError as exc:
        return ToolResult(
            tool_name="dependency_analyzer",
            status="error",
            errors=[str(exc)],
        )

    has_python_files = False
    has_js_files = False
    for file_path in iter_safe_repo_files(root):
        suffix = file_path.suffix.lower()
        if suffix == ".py":
            has_python_files = True
        elif suffix in {".js", ".jsx", ".ts", ".tsx"}:
            has_js_files = True
        if has_python_files and has_js_files:
            break

    manifest_candidates = ("requirements.txt", "pyproject.toml", "package.json")
    found_manifests: List[str] = []
    missing_manifests: List[str] = []
    declared_dependencies: List[Dict[str, str]] = []
    manifest_issues: List[str] = []
    evidence: List[EvidenceItem] = []

    for filename in manifest_candidates:
        candidate = root / filename
        if not candidate.exists() or not candidate.is_file() or candidate.is_symlink():
            missing_manifests.append(filename)
            continue

        found_manifests.append(filename)
        try:
            content = candidate.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            manifest_issues.append(f"Unable to read {filename}: {exc}")
            continue

        if filename == "requirements.txt":
            deps, issues = _parse_requirements_txt(content)
        elif filename == "pyproject.toml":
            deps, issues = _parse_pyproject_toml(content)
        else:
            deps, issues = _parse_package_json(content)

        declared_dependencies.extend(deps)
        manifest_issues.extend(f"{filename}: {issue}" for issue in issues)
        evidence.append(
            EvidenceItem(
                source=filename,
                detail=f"Parsed {len(deps)} declared dependencies with {len(issues)} issue(s).",
            )
        )

    inconsistencies: List[str] = []
    if has_python_files and "requirements.txt" not in found_manifests and "pyproject.toml" not in found_manifests:
        inconsistencies.append(
            "Python source files are present, but neither requirements.txt nor pyproject.toml was found at repository root."
        )
    if has_js_files and "package.json" not in found_manifests:
        inconsistencies.append(
            "JavaScript/TypeScript source files are present, but package.json was not found at repository root."
        )

    # Check if requirements.txt and pyproject.toml both exist and have completely disjoint sets.
    if "requirements.txt" in found_manifests and "pyproject.toml" in found_manifests:
        req_names = {d["name"].lower() for d in declared_dependencies if d["source"] == "requirements.txt"}
        pyp_names = {d["name"].lower() for d in declared_dependencies if d["source"].startswith("pyproject.toml")}
        if req_names and pyp_names and req_names != pyp_names:
            only_req = sorted(req_names - pyp_names)
            only_pyp = sorted(pyp_names - req_names)
            inconsistencies.append(
                f"requirements.txt and pyproject.toml declare different packages "
                f"(only in requirements.txt: {only_req[:5]}; only in pyproject.toml: {only_pyp[:5]})."
            )

    framework_packages: Set[str] = set()
    for dep in declared_dependencies:
        pkg_lower = dep["name"].lower()
        for sig, label in _FRAMEWORK_PACKAGES.items():
            if pkg_lower == sig or pkg_lower.startswith(f"@{sig}/"):
                framework_packages.add(label)

    for item in inconsistencies:
        evidence.append(EvidenceItem(source="manifests", detail=item))

    status = "partial" if manifest_issues else "success"
    return ToolResult(
        tool_name="dependency_analyzer",
        status=status,
        findings={
            "found_manifests": found_manifests,
            "missing_manifests": missing_manifests,
            "declared_dependency_count": len(declared_dependencies),
            "declared_dependencies": declared_dependencies[:150],
            "framework_packages": sorted(framework_packages),
            "manifest_issues": manifest_issues,
            "inconsistencies": inconsistencies,
        },
        evidence=evidence,
        errors=manifest_issues,
    )
