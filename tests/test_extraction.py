from priorauth.extraction.local_extractor import extract
from priorauth.extraction.router import extract_one, field_accuracy


def test_portal_form_reads_every_field(settings, summary):
    d = extract(settings.docs_dir / "PAR_0001.pdf")
    assert (d.doc_type, d.member_id, d.provider_id, d.org_id, d.cpt_code, d.icd10_code, d.urgency, d.received_at) == (
        "pa_request", "MBR_00412", "PRV_0101", "ORG_011", "72148", "M54.16", "standard", "2026-12-02T10:15")
    assert d.confidence == 1.0 and not d.needs_review


def test_fax_goes_to_human_review(settings, summary):
    d = extract(settings.docs_dir / "PAR_0006.pdf")
    assert d.cpt_code == "72148" and d.provider_id is None and d.needs_review


def test_clinical_facts(settings, summary):
    d = extract(settings.docs_dir / "CLN_0025.pdf")
    assert d.facts == {"bmi": 42.3, "comorbidity": "type 2 diabetes", "supervised_diet_months": 6, "psych_eval": "yes"}
    narrative = extract(settings.docs_dir / "CLN_0007.pdf")
    assert "conservative_weeks" not in narrative.facts  # "about 7 wks" defeats the label rules


def test_cloud_provider_without_keys_falls_back(settings, summary, monkeypatch):
    monkeypatch.delenv("DOCINTEL_ENDPOINT", raising=False)
    d = extract_one(settings.docs_dir / "PAR_0001.pdf", "docintel")
    assert d.provider == "local" and "docintel failed" in d.notes[0]


def test_field_accuracy(settings, summary, truth):
    import json

    from priorauth.extraction.schema import ExtractedDoc

    docs = [ExtractedDoc.from_dict(d) for d in json.loads((settings.processed_dir / "extracted_documents.json").read_text(encoding="utf-8"))]
    acc = field_accuracy(docs, truth)
    assert acc["overall"] == summary["field_accuracy"] and 0.9 < acc["overall"] < 1.0
    assert acc["by_template"]["A"] == 1.0 and acc["by_template"]["C"] < 0.8
