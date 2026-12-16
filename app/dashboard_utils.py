"""Shared helpers for every dashboard page: secrets, first-run build, cached loaders, disclaimer."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:  # lets Streamlit Community Cloud import the package without pip install -e
    sys.path.insert(0, str(ROOT / "src"))

DISCLAIMER = ("All data shown in this dashboard was generated for demonstration purposes. "
              "No real personal information or customer data was used.")
SECRET_KEYS = ["EXTRACT_PROVIDER", "SEARCH_PROVIDER", "GRAPH_PROVIDER", "LLM_PROVIDER", "DOCINTEL_ENDPOINT", "DOCINTEL_KEY",
               "CONTENTUNDERSTANDING_ENDPOINT", "CONTENTUNDERSTANDING_KEY", "CU_ANALYZER_ID", "SEARCH_ENDPOINT",
               "SEARCH_KEY", "SEARCH_INDEX", "LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL"]


def _load_secrets() -> None:
    """Streamlit Community Cloud keeps keys in st.secrets; copy them to env so the package sees them."""
    try:
        for k in SECRET_KEYS:
            if k in st.secrets and not os.getenv(k):
                os.environ[k] = str(st.secrets[k])
    except Exception:  # no secrets file locally: fine, offline mode
        pass


_load_secrets()

from priorauth import pipeline  # noqa: E402
from priorauth.config import Settings  # noqa: E402

# The hosted demo never signs in to Microsoft Graph (device-code sign-in needs a person).
SETTINGS = Settings()
if SETTINGS.graph_provider == "msgraph" and os.getenv("STREAMLIT_RUNTIME_ENV") == "cloud":
    SETTINGS.graph_provider = "mock"


@st.cache_resource(show_spinner="First run: generating documents, extracting fields, building the graph and models...")
def ensure_artifacts() -> bool:
    if not (SETTINGS.reports_dir / "pipeline_summary.json").exists():
        pipeline.run(SETTINGS, verbose=False)
    return True


@st.cache_data
def load_json(rel_path: str):
    ensure_artifacts()
    return json.loads((SETTINGS.root / rel_path).read_text(encoding="utf-8"))


@st.cache_resource
def get_toolbox():
    ensure_artifacts()
    return pipeline.load_toolbox(SETTINGS)


def page_header(title: str, subtitle: str) -> None:
    st.set_page_config(page_title=f"PriorAuth IQ | {title}", layout="wide")
    st.sidebar.markdown("**PriorAuth IQ**")
    st.sidebar.caption(DISCLAIMER)
    st.title(title)
    st.caption(subtitle)


def provider_badges() -> str:
    d = SETTINGS.describe()
    return " | ".join(f"{k.replace('_provider', '')}: `{v}`" for k, v in d.items())


def pct(x: float) -> str:
    return f"{x:.1%}"
