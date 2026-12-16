import json


def test_model_beats_baseline(settings, summary):
    m = json.loads((settings.reports_dir / "model_metrics.json").read_text(encoding="utf-8"))
    assert m["roc_auc"] > m["baseline_roc_auc"] + 0.03 and m["pr_auc"] > m["baseline_pr_auc"]
    assert m["train_rows"] == 1800 and m["test_rows"] == 600


def test_queue_is_ordered(settings, summary):
    q = json.loads((settings.processed_dir / "work_queue.json").read_text(encoding="utf-8"))
    tiers = [{"breached": 0, "at risk": 1, "unknown": 1, "on track": 2}[r["sla_status"]] for r in q]
    assert len(q) == 30 and tiers == sorted(tiers)
    assert all(0 <= r["pend_risk"] <= 1 and 0 <= r["priority"] <= 1 for r in q)
    assert [r["request_id"] for r in q[:2]] == ["PAR_0017", "PAR_0003"]
