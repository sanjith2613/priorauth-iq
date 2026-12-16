from priorauth.search.retrieval_eval import metrics_for


def test_metrics_for():
    m = metrics_for(["A", "B", "C"], ["B", "D"], k=5)
    assert m["hit@1"] == 0 and m["recall@5"] == 0.5 and m["mrr"] == 0.5


def test_enrichment_improves_recall(settings, summary):
    import json

    ev = json.loads((settings.reports_dir / "retrieval_eval.json").read_text(encoding="utf-8"))
    s = {r["config"]: r for r in ev["summary"]}
    assert s["content_plus_enrichment"]["recall@5"] > s["content_only"]["recall@5"]
    assert s["content_plus_enrichment"]["mrr"] >= s["content_only"]["mrr"]


def test_search_tool(toolbox):
    out = toolbox.search_documents("sleep study", doc_type="pa_request")
    assert out["hits"] and all(h["doc_type"] == "pa_request" for h in out["hits"])
