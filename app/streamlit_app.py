"""Pakistan Price Tracker dashboard.

    streamlit run app/streamlit_app.py

Needs data/warehouse/prices.duckdb (spark_clean, then dbt build). Runs on this computer only.
Pages are in app/dashboard/views; shared charts, filters and data access sit beside them.
"""
import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
for folder in (ROOT, ROOT / "app"):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

from dashboard import shell  # noqa: E402

st.set_page_config(page_title="Pakistan Price Tracker", page_icon=str(ROOT / "app/assets/icon.png"), layout="wide",
                   initial_sidebar_state="auto")
shell.run()
