"""Pick an extraction provider per document and fall back safely.

auto = request forms go to Document Intelligence (free F0, layout + key-value pairs); clinical
notes go to Content Understanding (custom schema with generated clinical facts). Any cloud error
falls back to the offline parser so the pipeline never stops, and the record says which ran.
"""

from __future__ import annotations

import json
from pathlib import Path

from priorauth.config import Settings
from priorauth.extraction import local_extractor
from priorauth.extraction.schema import ExtractedDoc


def _cloud(provider: str, path: Path) -> ExtractedDoc:
    if provider == "docintel":
        from priorauth.extraction import docintel_extractor

        return docintel_extractor.extract(path)
    if provider == "contentunderstanding":
        from priorauth.extraction import cu_extractor

        return cu_extractor.extract(path)
    raise ValueError(f"Unknown extract provider: {provider}")


def choose_provider(setting: str, path: Path) -> str:
    if setting != "auto":
        return setting
    kind = local_extractor.classify(local_extractor.pdf_text(path))
    return "docintel" if kind == "pa_request" else "contentunderstanding"


def extract_one(path: Path, setting: str = "local") -> ExtractedDoc:
    provider = choose_provider(setting, path)
    if provider == "local":
        return local_extractor.extract(path)
    try:
        return _cloud(provider, path)
    except Exception as exc:  # network, quota, missing key: keep going offline
        doc = local_extractor.extract(path)
        doc.notes.append(f"{provider} failed ({type(exc).__name__}: {str(exc)[:120]}); used offline parser")
        return doc


def extract_all(settings: Settings) -> list[ExtractedDoc]:
    paths = sorted(settings.docs_dir.glob("*.pdf"))
    docs = [extract_one(p, settings.extract_provider) for p in paths]
    out = settings.processed_dir / "extracted_documents.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps([d.to_dict() for d in docs], indent=2), encoding="utf-8")
    return docs


def _same(got, want) -> bool:
    if isinstance(want, float) or isinstance(got, float):
        try:
            return abs(float(got) - float(want)) < 0.01
        except (TypeError, ValueError):
            return False
    return got == want


def field_accuracy(docs: list[ExtractedDoc], truth: dict) -> dict:
    """Compare extracted fields with ground truth: overall, per field, per template and per document type.

    An undocumented fact (truth None) counts as correct only if nothing was extracted, so made-up
    values are penalized as well as misses.
    """
    rows = []
    for d in docs:
        gt = truth["documents"].get(d.doc_id)
        if not gt:
            continue
        for k, v in gt.items():
            if k in ("template", "doc_type"):
                continue
            if k == "facts":
                for fk, fv in v.items():
                    rows.append((f"facts.{fk}", gt["template"], gt["doc_type"], int(_same(d.facts.get(fk), fv))))
            else:
                rows.append((k, gt["template"], gt["doc_type"], int(_same(getattr(d, k, None), v))))

    def agg(idx: int) -> dict:
        out: dict[str, list[int]] = {}
        for r in rows:
            out.setdefault(r[idx], []).append(r[3])
        return {k: round(sum(v) / len(v), 3) for k, v in sorted(out.items())}

    return {"overall": round(sum(r[3] for r in rows) / len(rows), 3), "n_fields": len(rows), "by_field": agg(0),
            "by_template": agg(1), "by_doc_type": agg(2)}
