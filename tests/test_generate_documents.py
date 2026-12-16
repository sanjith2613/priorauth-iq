import json

from priorauth.data import catalog as C


def test_document_set(settings, summary, truth):
    pdfs = sorted(p.stem for p in settings.docs_dir.glob("*.pdf"))
    assert len(pdfs) == 60 and len(truth["documents"]) == 60
    assert "ADD_0010" in pdfs and "CLN_0016" not in pdfs  # one request arrived with no clinical note


def test_mock_tenant_matches_graph_shapes(settings, summary):
    msgs = json.loads((settings.m365_dir / "messages.json").read_text(encoding="utf-8"))
    assert {"id", "subject", "bodyPreview", "from", "receivedDateTime"} <= set(msgs[0])
    assert msgs[0]["from"]["emailAddress"]["address"].endswith(".example")
    items = json.loads((settings.m365_dir / "externalItems.json").read_text(encoding="utf-8"))
    assert len(items) == len(C.PROVIDERS) and "networkStatus" in items[0]["properties"]


def test_history_table(settings, summary):
    import pandas as pd

    h = pd.read_csv(settings.history_dir / "pa_history.csv")
    assert len(h) == 2400 and 0.2 < h["pended"].mean() < 0.5
