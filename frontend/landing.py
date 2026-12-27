"""Dedicated Neo-Brutalist landing page for AI Project Archaeologist."""

from __future__ import annotations

import streamlit as st


def _build_archaeology_svg(theme_mode: str = "light") -> str:
    surface = "#1F1F24" if theme_mode == "dark" else "#FFFFFF"
    bg_line = "#2C2C34" if theme_mode == "dark" else "#FAF7F0"
    stroke = "#F5F5F0" if theme_mode == "dark" else "#111111"
    return f"""
<svg viewBox="0 0 360 240" width="100%" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Repository archaeology illustration">
  <rect x="8" y="8" width="344" height="224" fill="#FFDC58" stroke="{stroke}" stroke-width="4"/>
  <rect x="28" y="28" width="210" height="140" fill="{surface}" stroke="{stroke}" stroke-width="3"/>
  <line x1="28" y1="54" x2="238" y2="54" stroke="{stroke}" stroke-width="3"/>
  <circle cx="44" cy="41" r="5" fill="{stroke}"/>
  <circle cx="60" cy="41" r="5" fill="{stroke}"/>
  <rect x="44" y="72" width="120" height="12" fill="#93C5FD" stroke="{stroke}" stroke-width="2"/>
  <rect x="44" y="96" width="165" height="10" fill="{bg_line}" stroke="{stroke}" stroke-width="2"/>
  <rect x="44" y="116" width="140" height="10" fill="{bg_line}" stroke="{stroke}" stroke-width="2"/>
  <rect x="44" y="136" width="95" height="14" fill="#A7F3D0" stroke="{stroke}" stroke-width="2"/>
  <circle cx="268" cy="142" r="46" fill="{surface}" stroke="{stroke}" stroke-width="4"/>
  <circle cx="268" cy="142" r="30" fill="#DBEAFE" stroke="{stroke}" stroke-width="3"/>
  <line x1="300" y1="174" x2="332" y2="206" stroke="{stroke}" stroke-width="8" stroke-linecap="square"/>
  <text x="256" y="148" font-family="monospace" font-size="18" font-weight="bold" fill="#111111">{{}}</text>
</svg>
"""


def render_landing_page(theme_mode: str = "light") -> None:
    """Render the dedicated landing page and navigate to the dashboard on click."""
    st.markdown(
        '<div class="nb-badge" style="background:#FFDC58;color:#111111;">AI Project Archaeologist</div>',
        unsafe_allow_html=True,
    )

    col_left, col_right = st.columns([1.35, 1], gap="large")
    with col_left:
        st.markdown(
            '<div class="nb-hero-title">Every repository has a story. Dig deeper.</div>'
            '<div class="nb-hero-sub">'
            "Understand unfamiliar codebases, uncover hidden problems and build "
            "a clear roadmap to make any software project better."
            "</div>",
            unsafe_allow_html=True,
        )
        if st.button("Get Started", type="primary", key="landing_get_started"):
            st.session_state.page = "dashboard"
            st.rerun()

    with col_right:
        st.markdown(_build_archaeology_svg(theme_mode), unsafe_allow_html=True)

    st.markdown("### How It Works")
    c1, c2, c3 = st.columns(3, gap="medium")
    with c1:
        st.markdown(
            '<div class="nb-step-card">'
            '<div><span class="nb-badge" style="background:#FFDC58;color:#111111;">Step 1</span></div>'
            '<h4 style="margin:0.55rem 0 0.35rem 0;">Clone Safely</h4>'
            '<p class="nb-muted" style="margin:0;">Paste any public HTTPS GitHub URL. '
            "The repo is isolated in a temporary workspace without running its code.</p>"
            "</div>",
            unsafe_allow_html=True,
        )
    with c2:
        st.markdown(
            '<div class="nb-step-card">'
            '<div><span class="nb-badge" style="background:#DBEAFE;color:#111111;">Step 2</span></div>'
            '<h4 style="margin:0.55rem 0 0.35rem 0;">Two-Agent Analysis</h4>'
            '<p class="nb-muted" style="margin:0;">Agent 1 inspects files, dependencies, syntax, and Git history. '
            "Agent 2 reviews findings and plans practical fixes.</p>"
            "</div>",
            unsafe_allow_html=True,
        )
    with c3:
        st.markdown(
            '<div class="nb-step-card">'
            '<div><span class="nb-badge" style="background:#A7F3D0;color:#111111;">Step 3</span></div>'
            '<h4 style="margin:0.55rem 0 0.35rem 0;">Clear Roadmap</h4>'
            '<p class="nb-muted" style="margin:0;">Explore issues in plain English, browse a phase-by-phase '
            "roadmap, and export Markdown or JSON.</p>"
            "</div>",
            unsafe_allow_html=True,
        )
