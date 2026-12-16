"""Retrieval quality on a labelled query set: hit@1, recall@5, MRR and nDCG@5.

Each query in config/retrieval_queries.json lists its relevant document ids. We run every
query against two index configurations (raw content only vs content + extraction enrichment)
and report the metrics per configuration and per query.
"""

from __future__ import annotations

import json
import math
from pathlib import Path


def metrics_for(ranked: list[str], relevant: list[str], k: int = 5) -> dict:
    rel = set(relevant)
    first = next((i for i, d in enumerate(ranked, start=1) if d in rel), None)
    dcg = sum(1 / math.log2(i + 1) for i, d in enumerate(ranked[:k], start=1) if d in rel)
    idcg = sum(1 / math.log2(i + 1) for i in range(1, min(len(rel), k) + 1))
    return {"hit@1": int(bool(ranked) and ranked[0] in rel),
            f"recall@{k}": round(len(rel & set(ranked[:k])) / len(rel), 3),
            "mrr": round(1 / first, 3) if first else 0.0,
            f"ndcg@{k}": round(dcg / idcg, 3) if idcg else 0.0}


def evaluate(index_factory, queries_path: Path, configs: dict[str, tuple[str, ...]], k: int = 5) -> dict:
    """index_factory(fields) -> an index with .search(query, top). Returns summary + per-query rows."""
    queries = json.loads(Path(queries_path).read_text(encoding="utf-8"))
    rows = []
    for name, fields in configs.items():
        idx = index_factory(fields)
        for q in queries:
            ranked = [h["doc_id"] for h in idx.search(q["query"], top=10)]
            rows.append({"config": name, "id": q["id"], "query": q["query"], **metrics_for(ranked, q["relevant"], k),
                         "top3": ranked[:3]})
    summary = []
    for name in configs:
        rs = [r for r in rows if r["config"] == name]
        summary.append({"config": name, "queries": len(rs),
                        **{m: round(sum(r[m] for r in rs) / len(rs), 3) for m in ("hit@1", f"recall@{k}", "mrr", f"ndcg@{k}")}})
    return {"summary": summary, "rows": rows}
