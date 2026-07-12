from __future__ import annotations

from pathlib import Path

import streamlit as st

from qros.config import PROJECT_ROOT
from qros.dashboard.components import section_header
from qros.research.report_generator import generate_daily_report


def render() -> None:
    section_header("Report Vault", "Markdown research briefs generated from the local warehouse.")
    if st.button("Generate daily brief", key="generate_report"):
        path = generate_daily_report()
        st.success(f"Generated {path.name}")
    reports = sorted((PROJECT_ROOT / "data/reports").glob("daily_report_*.md"), reverse=True)
    if not reports:
        st.info("No reports generated yet.")
        return
    selected = st.selectbox("Research archive", reports, format_func=lambda path: path.name)
    content = Path(selected).read_text(encoding="utf-8")
    st.download_button("Download markdown", content, file_name=Path(selected).name)
    st.markdown(content)


if __name__ == "__main__":
    from qros.dashboard.page_context import bootstrap_page

    bootstrap_page("Reports")
    render()
