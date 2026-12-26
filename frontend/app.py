"""Streamlit welcome page for AI Project Archaeologist."""

import sys
from pathlib import Path

import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.services.repository_service import RepositoryService

st.set_page_config(
    page_title="AI Project Archaeologist",
    page_icon="🏛️",
    layout="centered",
)

st.title("AI Project Archaeologist")
st.caption(
    "Investigate unfinished software projects and generate evidence-based recovery roadmaps."
)

if "cloned_metadata" not in st.session_state:
    st.session_state.cloned_metadata = None

service = RepositoryService()

repo_url = st.text_input(
    "GitHub Repository URL",
    placeholder="https://github.com/owner/repository",
    help="Enter a public HTTPS GitHub repository URL.",
)

if st.button("Validate & Clone Repository", type="primary"):
    if not repo_url.strip():
        st.error("Please enter a GitHub repository URL.")
    else:
        with st.spinner("Validating and cloning repository..."):
            result = service.clone_repository(repo_url)

        if result.success and result.metadata is not None:
            st.session_state.cloned_metadata = result.metadata
            st.success(
                f"Repository `{result.metadata.owner}/{result.metadata.name}` "
                "validated and cloned successfully."
            )
        else:
            st.session_state.cloned_metadata = None
            st.error(result.error or "Failed to validate or clone repository.")

if st.session_state.cloned_metadata is not None:
    meta = st.session_state.cloned_metadata
    with st.expander("Cloned Repository Details", expanded=True):
        st.write(f"**Repository:** `{meta.owner}/{meta.name}`")
        st.write(f"**Workspace ID:** `{meta.workspace_id}`")
        st.write(f"**Branch:** `{meta.default_branch or 'N/A'}`")
        st.write(f"**Latest Commit:** `{meta.latest_commit_sha or 'N/A'}`")
        st.write(f"**Local Path:** `{meta.local_path}`")

        if st.button("Clean Up Workspace"):
            removed = service.cleanup_workspace(meta.local_path)
            st.session_state.cloned_metadata = None
            if removed:
                st.info("Temporary workspace removed.")
            else:
                st.warning("Workspace was already removed.")

