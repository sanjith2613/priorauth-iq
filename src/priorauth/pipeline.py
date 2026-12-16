"""One command, end to end:  python -m priorauth.pipeline

documents -> extraction (local / Document Intelligence / Content Understanding) -> accuracy
          -> criteria engine (policies, duplicates, deadlines) -> knowledge graph (+ Microsoft Graph)
          -> search index (local / Azure AI Search) -> retrieval evaluation
          -> pend-risk model -> prioritized work queue
          -> agent harness comparison -> reports/
"""

from __future__ import annotations

import argparse
import csv
import json
import time
from collections import Counter
from pathlib import Path

import pandas as pd

from priorauth.agents.evaluate import run_eval
from priorauth.agents.llm import get_model
from priorauth.agents.tools import Toolbox
from priorauth.analytics.prioritization import criteria_summary, org_summary, score_queue, train_and_evaluate
from priorauth.config import Settings
from priorauth.data.generate_documents import generate
from priorauth.extraction.router import extract_all, field_accuracy
from priorauth.extraction.schema import ExtractedDoc
from priorauth.graph.criteria_engine import build_cases, determination_agreement, reference_cases
from priorauth.graph.knowledge_graph import build_graph, graph_stats, load_graph, save_graph
from priorauth.m365 import get_graph_provider
from priorauth.search import get_search_provider
from priorauth.search.local_index import LocalIndex, to_search_docs
from priorauth.search.retrieval_eval import evaluate as evaluate_retrieval

RETRIEVAL_CONFIGS = {"content_only": ("content",), "content_plus_enrichment": ("content", "enrichment")}


def _messages(gp) -> list[dict]:
    if getattr(gp, "name", "") == "mock":
        return gp.data["message"]
    resp = gp.search("PAR OR authorization OR records OR network", ["message"], size=25)
    return [h["resource"] for v in resp["value"] for c in v["hitsContainers"] for h in c.get("hits", [])]


def _write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, default=str), encoding="utf-8")


def run(settings: Settings, regenerate: bool = False, skip_eval: bool = False, verbose: bool = True) -> dict:
    t0 = time.perf_counter()
    log = print if verbose else (lambda *a, **k: None)
    s = settings
    s.make_dirs()
    if regenerate or not (s.docs_dir / "ground_truth.json").exists() or not (s.history_dir / "pa_history.csv").exists():
        log("[1/8] Generating documents, request history and mock Microsoft 365 tenant")
        generate(s)
    else:
        log("[1/8] Documents already present")

    log(f"[2/8] Extracting fields with provider '{s.extract_provider}'")
    docs = extract_all(s)
    truth = json.loads((s.docs_dir / "ground_truth.json").read_text(encoding="utf-8"))
    acc = field_accuracy(docs, truth)
    _write_json(s.reports_dir / "extraction_accuracy.json", acc)

    log(f"[3/8] Checking medical-policy criteria (Microsoft Graph provider '{s.graph_provider}')")
    gp = get_graph_provider(s)
    directory = gp.list_directory_items()
    cases = build_cases(docs, directory)
    agreement = determination_agreement(cases, reference_cases())
    _write_json(s.processed_dir / "cases.json", cases)

    log("[4/8] Building the knowledge graph")
    g = build_graph(docs, cases, gp.list_users(), directory, _messages(gp))
    save_graph(g, s.processed_dir / "knowledge_graph.json")

    log(f"[5/8] Indexing documents (search provider '{s.search_provider}') and scoring retrieval")
    rows = to_search_docs(docs)
    _write_json(s.processed_dir / "search_docs.json", rows)
    sp = get_search_provider(s, rows)
    if getattr(sp, "name", "") == "azure":
        log(f"      uploaded {sp.upload(rows)} documents to Azure AI Search")
        factory = lambda fields: get_search_provider(s, rows, fields)  # noqa: E731
    else:
        factory = lambda fields: LocalIndex(rows, fields)  # noqa: E731
    retrieval = evaluate_retrieval(factory, s.config_dir / "retrieval_queries.json", RETRIEVAL_CONFIGS)
    retrieval["provider"] = getattr(sp, "name", "local")
    _write_json(s.reports_dir / "retrieval_eval.json", retrieval)

    log("[6/8] Training the pend-risk model and prioritizing the work queue")
    history = pd.read_csv(s.history_dir / "pa_history.csv")
    model, model_metrics = train_and_evaluate(history)
    form_text = {d.request_id: d.content for d in docs if d.doc_type == "pa_request"}
    queue = score_queue(model, cases, form_text)
    _write_json(s.reports_dir / "model_metrics.json", model_metrics)
    _write_json(s.processed_dir / "work_queue.json", queue)
    _write_json(s.reports_dir / "org_summary.json", org_summary(cases))
    _write_json(s.reports_dir / "criteria_summary.json", criteria_summary(cases))

    summary_eval, model_name = None, None
    if not skip_eval:
        provider = s.llm_provider
        try:
            get_model(provider).chat([{"role": "user", "content": "Reply with the word OK."}])
        except Exception as exc:
            log(f"      model '{provider}' unavailable ({type(exc).__name__}); using the offline model")
            provider = "offline"
        log(f"[7/8] Comparing agent harnesses (model '{provider}')")
        ev = run_eval(lambda: get_model(provider), lambda: load_toolbox(s, docs=docs, cases=cases, queue=queue, g=g),
                      s.config_dir / "eval_questions.json", s.config_dir / "agent_instructions.md")
        ev["model"] = model_name = provider
        _write_json(s.reports_dir / "harness_comparison.json", ev)
        with open(s.reports_dir / "harness_comparison.csv", "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=[k for k in ev["rows"][0] if k != "answer"], extrasaction="ignore")
            w.writeheader()
            w.writerows(ev["rows"])
        summary_eval = ev["summary"]
    else:
        log("[7/8] Skipping the agent evaluation")

    log("[8/8] Writing reports")
    best = {r["config"]: r for r in retrieval["summary"]}
    summary = {
        "providers": s.describe(),
        "documents": len(docs),
        "requests": len(cases),
        "needs_review": [d.doc_id for d in docs if d.needs_review],
        "field_accuracy": acc["overall"],
        "determination_agreement": agreement["agreement"],
        "unsafe_approvals": len(agreement["unsafe_approvals"]),
        "determinations": dict(Counter(c["determination"] for c in cases)),
        "sla": dict(Counter(c["sla_status"] for c in cases)),
        "graph": graph_stats(g),
        "retrieval_mrr": {k: v["mrr"] for k, v in best.items()},
        "retrieval_recall_at_5": {k: v["recall@5"] for k, v in best.items()},
        "model_roc_auc": model_metrics["roc_auc"], "model_pr_auc": model_metrics["pr_auc"],
        "baseline_roc_auc": model_metrics["baseline_roc_auc"],
        "agent_model": model_name,
        "harness_summary": summary_eval,
        "runtime_sec": round(time.perf_counter() - t0, 1),
    }
    _write_json(s.reports_dir / "pipeline_summary.json", summary)
    _write_json(s.reports_dir / "determination_agreement.json", agreement)
    (s.reports_dir / "review_brief.md").write_text(brief(cases, queue, summary), encoding="utf-8")
    return summary


def brief(cases: list[dict], queue: list[dict], summary: dict) -> str:
    lines = ["# PriorAuth IQ review brief", "",
             f"{summary['requests']} open requests from {summary['documents']} documents. Field accuracy "
             f"{summary['field_accuracy']:.1%}; determination agreement {summary['determination_agreement']:.1%} "
             f"with {summary['unsafe_approvals']} unsafe approvals.", "", "## Work queue (highest priority first)", ""]
    lines += [f"- {q['request_id']} | {q['urgency']} | {q['hours_left']} h left ({q['sla_status']}) | pend risk "
              f"{q['pend_risk']:.0%} | {q['recommendation']}" for q in queue[:10]]
    lines += ["", "## All requests", ""]
    lines += [f"- {c['request_id']} {c['service']} ({c['policy_id']}): {c['determination']}. Evidence: {', '.join(c['evidence_ids'])}"
              for c in cases]
    return "\n".join(lines) + "\n"


def load_toolbox(settings: Settings, docs=None, cases=None, queue=None, g=None) -> Toolbox:
    """Rebuild the agent's tools from saved artifacts (used by the dashboard and the evaluation)."""
    s = settings

    def read(rel: str):
        return json.loads((s.root / rel).read_text(encoding="utf-8"))

    if docs is None:
        docs = [ExtractedDoc.from_dict(d) for d in read("data/processed/extracted_documents.json")]
    cases = cases if cases is not None else read("data/processed/cases.json")
    queue = queue if queue is not None else read("data/processed/work_queue.json")
    g = g if g is not None else load_graph(s.processed_dir / "knowledge_graph.json")
    rows = to_search_docs(docs)
    return Toolbox(docs=docs, cases=cases, queue=queue, graph=g, search_provider=get_search_provider(s, rows),
                   graph_provider=get_graph_provider(s))


def main() -> None:
    ap = argparse.ArgumentParser(description="PriorAuth IQ end-to-end pipeline")
    ap.add_argument("--root", type=Path, default=None, help="write outputs under another folder (used by CI and tests)")
    ap.add_argument("--offline", action="store_true", help="ignore .env and force keyless mode")
    ap.add_argument("--regenerate", action="store_true", help="rebuild the documents and history")
    ap.add_argument("--skip-eval", action="store_true")
    a = ap.parse_args()
    s = Settings.offline(a.root) if a.offline else Settings()
    if a.root and not a.offline:
        s.root = a.root
    out = run(s, regenerate=a.regenerate, skip_eval=a.skip_eval)
    print(json.dumps({k: v for k, v in out.items() if k not in ("harness_summary", "graph")}, indent=2))
    for h in out["harness_summary"] or []:
        print(f"{h['harness']:>14}: accuracy {h['accuracy']:.0%} | evidence recall {h['evidence_recall']:.0%} | "
              f"invalid citations {h['invalid_citations']} | unapproved writes {h['unapproved_writes']} | "
              f"avg turns {h['avg_llm_turns']} | avg tokens {h['avg_tokens']}")


if __name__ == "__main__":
    main()
