"""Azure Content Understanding (GA API 2025-11-01, SDK azure-ai-contentunderstanding 1.1.x).

Clinical notes are free text: "PT twice weekly since mid-October (about 7 wks)". Label rules miss
that. One custom analyzer CLASSIFIES the document and GENERATES normalized clinical facts from
our schema (weeks of conservative therapy, imaging confirmation, BMI...). It uses a generative
model, so it is pay-as-you-go (use Azure free-account credit) and needs a model deployment in
Microsoft Foundry.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from priorauth.config import PROJECT_ROOT
from priorauth.extraction.local_extractor import _norm_fact, classify, parse_text
from priorauth.extraction.schema import ExtractedDoc

ANALYZER_FILE = PROJECT_ROOT / "config" / "cu_clinical_doc_analyzer.json"
FIELD_MAP = {
    "DocumentType": "doc_type", "RequestId": "request_id", "MemberId": "member_id", "ProviderId": "provider_id",
    "OrganizationId": "org_id", "CptCode": "cpt_code", "Icd10Code": "icd10_code", "Urgency": "urgency",
}
FACT_MAP = {
    "ConservativeTherapyWeeks": "conservative_weeks", "RedFlag": "red_flag", "ImagingConfirmed": "imaging_confirmed",
    "MechanicalSymptoms": "mechanical_symptoms", "HomeSleepTestResult": "hst_result", "Comorbidity": "comorbidity",
    "FunctionalProgress": "functional_progress", "PlanOfCareUpdated": "plan_of_care_updated", "Bmi": "bmi",
    "SupervisedDietMonths": "supervised_diet_months", "PsychEvaluation": "psych_eval",
}


def _client():
    from azure.ai.contentunderstanding import ContentUnderstandingClient
    from azure.core.credentials import AzureKeyCredential

    endpoint = os.getenv("CONTENTUNDERSTANDING_ENDPOINT", "")
    key = os.getenv("CONTENTUNDERSTANDING_KEY", "")
    if not endpoint or not key:
        raise RuntimeError("Set CONTENTUNDERSTANDING_ENDPOINT and CONTENTUNDERSTANDING_KEY in .env")
    return ContentUnderstandingClient(endpoint=endpoint, credential=AzureKeyCredential(key))


def analyzer_id() -> str:
    return os.getenv("CU_ANALYZER_ID", "priorauthClinicalDoc")


def create_analyzer(client=None) -> str:
    """One-time setup: create (or replace) the custom analyzer from config JSON."""
    client = client or _client()
    body = json.loads(ANALYZER_FILE.read_text(encoding="utf-8"))
    client.begin_create_analyzer(analyzer_id=analyzer_id(), resource=body, allow_replace=True).result()
    return analyzer_id()


def extract(path: Path, client=None) -> ExtractedDoc:
    client = client or _client()
    poller = client.begin_analyze_binary(analyzer_id=analyzer_id(), binary_input=path.read_bytes(),
                                         content_type="application/pdf")
    content = poller.result().contents[0]
    doc = ExtractedDoc(doc_id=path.stem, file_name=path.name, provider="contentunderstanding",
                       content=getattr(content, "markdown", "") or "")
    fields = content.fields or {}
    for cu_name, ours in FIELD_MAP.items():
        f = fields.get(cu_name)
        if f is not None and f.value not in (None, ""):
            setattr(doc, ours, str(f.value).strip())
    for cu_name, ours in FACT_MAP.items():
        f = fields.get(cu_name)
        if f is not None and f.value not in (None, ""):
            doc.facts[ours] = _norm_fact(ours, str(int(f.value) if isinstance(f.value, float) and ours != "bmi" else f.value))
    title_type = classify(doc.content)  # the printed title decides the type; the model label is a fallback
    if title_type != "unknown":
        doc.doc_type = title_type
    return parse_text(doc.content, doc).score()


if __name__ == "__main__":
    print("Created analyzer:", create_analyzer())
