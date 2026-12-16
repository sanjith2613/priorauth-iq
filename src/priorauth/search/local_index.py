"""Offline document index (BM25) with the same interface as the Azure AI Search provider.

Two text views per document:
- content:    the raw OCR text, exactly as the provider sent it
- enrichment: what extraction learned (codes AND their plain-English descriptions, the policy
              title, documented clinical facts). An ePA summary only says "Proc 95810"; the
              enrichment adds "attended in-lab polysomnography (sleep study)", so a reviewer's
              search for "sleep study" finds it. retrieval_eval.py measures the gain.
"""

from __future__ import annotations

import json
from pathlib import Path

from priorauth.data import catalog as C
from priorauth.extraction.schema import ExtractedDoc
from priorauth.search.bm25 import BM25

FIELDS = ("content", "enrichment")


def enrichment_text(d: ExtractedDoc, request: ExtractedDoc | None = None) -> str:
    """Searchable description built from extracted fields (and the parent request for notes)."""
    src = request or d
    parts = [d.doc_type.replace("_", " "), d.request_id or "", d.member_id or "", src.provider_id or "", src.org_id or ""]
    if src.cpt_code:
        parts += [f"CPT {src.cpt_code}", C.CPT.get(src.cpt_code, "")]
        pid = C.CPT_TO_POLICY.get(src.cpt_code)
        if pid:
            parts += [pid, C.POLICIES[pid]["title"], C.POLICIES[pid]["service_line"]]
    if src.icd10_code:
        parts += [src.icd10_code, C.ICD10.get(src.icd10_code, "")]
    if src.urgency:
        parts.append(src.urgency)
    parts += [f"{k.replace('_', ' ')} {v}" for k, v in d.facts.items()]
    return " ".join(p for p in parts if p)


def to_search_docs(docs: list[ExtractedDoc]) -> list[dict]:
    """The exact records we push to Azure AI Search (and index locally)."""
    forms = {d.request_id: d for d in docs if d.doc_type == "pa_request" and d.request_id}
    rows = []
    for d in docs:
        req = forms.get(d.request_id) if d.doc_type != "pa_request" else None
        rows.append({"id": d.doc_id, "doc_id": d.doc_id, "doc_type": d.doc_type, "request_id": d.request_id or "",
                     "member_id": d.member_id or "", "cpt_code": (req or d).cpt_code or "",
                     "urgency": (req or d).urgency or "", "content": d.content, "enrichment": enrichment_text(d, req)})
    return rows


class LocalIndex:
    name = "local"

    def __init__(self, rows: list[dict], fields: tuple[str, ...] = FIELDS):
        self.rows, self.fields = rows, fields
        self.bm25 = BM25([" ".join(r[f] for f in fields) for r in rows])

    @classmethod
    def from_file(cls, path: Path, fields: tuple[str, ...] = FIELDS) -> "LocalIndex":
        return cls(json.loads(Path(path).read_text(encoding="utf-8")), fields)

    def search(self, query: str, top: int = 5, doc_type: str | None = None) -> list[dict]:
        hits = []
        for i, score in self.bm25.top(query, k=len(self.rows)):
            r = self.rows[i]
            if doc_type and r["doc_type"] != doc_type:
                continue
            hits.append({**{k: v for k, v in r.items() if k not in FIELDS}, "score": score,
                         "snippet": " ".join(r["content"].split())[:200]})
            if len(hits) >= top:
                break
        return hits
