"""Pipeline smoke test + every Streamlit page renders headless without an exception."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP_DIR = Path(__file__).resolve().parents[1] / "app"
PAGES = [APP_DIR / "priorauth_dashboard.py", *sorted((APP_DIR / "pages").glob("*.py"))]
OFFLINE = {"EXTRACT_PROVIDER": "local", "SEARCH_PROVIDER": "local", "GRAPH_PROVIDER": "mock", "LLM_PROVIDER": "offline"}
DISCLAIMER = ("All data shown in this dashboard was generated for demonstration purposes. "
              "No real personal information or customer data was used.")


def test_pipeline_outputs(settings, summary):
    for rel in ("reports/pipeline_summary.json", "reports/harness_comparison.csv", "reports/review_brief.md",
                "reports/retrieval_eval.json", "reports/model_metrics.json", "data/processed/knowledge_graph.json",
                "data/processed/work_queue.json"):
        assert (settings.root / rel).exists(), rel
    assert summary["documents"] == 60 and summary["requests"] == 30


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.stem)
def test_page_renders_with_disclaimer(page, monkeypatch):
    monkeypatch.syspath_prepend(str(APP_DIR))
    for k, v in OFFLINE.items():
        monkeypatch.setenv(k, v)
    at = AppTest.from_file(str(page), default_timeout=180).run()
    assert not at.exception, at.exception
    assert any(DISCLAIMER in c.value for c in at.sidebar.caption)


def test_review_agent_button(monkeypatch):
    monkeypatch.syspath_prepend(str(APP_DIR))
    for k, v in OFFLINE.items():
        monkeypatch.setenv(k, v)
    at = AppTest.from_file(str(APP_DIR / "pages" / "6_Review_Agent.py"), default_timeout=180).run()
    at.button[0].click().run()
    assert not at.exception and any("PAR_0004" in m.value for m in at.markdown)
