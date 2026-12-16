"""Offline extractor: pypdf text + labelled-field rules.

It runs with no keys (tests, CI, the free demo) and it is the honest baseline. It reads the
labelled templates well and misses abbreviations and indirect wording in faxes and narrative
notes, which is exactly the gap Azure Document Intelligence and Content Understanding close.
"""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

from pypdf import PdfReader

from priorauth.extraction.schema import ExtractedDoc

FIELD_PATTERNS: dict[str, list[str]] = {
    "request_id": [r"\b(PAR_\d{4})\b"],
    "member_id": [r"\b(MBR_\d{5})\b"],
    "provider_id": [r"\b(PRV_\d{4})\b"],
    "org_id": [r"\b(ORG_\d{3})\b"],
    "cpt_code": [r"\bCPT (\d{5})\b", r"^Proc (\d{5})\b", r"\bcpt(\d{5})\b"],
    "icd10_code": [r"ICD-10 ([A-Z]\d{2}\.\w+)", r"^Dx ([A-Z]\d{2}\.\w+)", r"\bdx ([A-Z]\d{2}\.\w+)"],
    "urgency": [r"^Urgency: (\w+)", r"Priority (\w+)"],
    "received_at": [r"(?:Received|Recv):? (\d{4}-\d{2}-\d{2} \d{2}:\d{2})", r"rcvd (\d{2}/\d{2}/\d{4} \d{2}:\d{2})"],
}

FACT_PATTERNS: dict[str, list[str]] = {
    "conservative_weeks": [r"Conservative therapy: (\d+) weeks", r"Completed (\d+) weeks of physical therapy"],
    "red_flag": [r"^Red flags: (.+)$", r"Red-flag findings: (.+?)\.$", r"(No) red-flag findings"],
    "imaging_confirmed": [r"^Imaging confirms tear: (Yes|No)", r"(No) advanced imaging performed", r"MRI (?:confirms|confirmed) (?:a )?(?:meniscal )?tear"],
    "mechanical_symptoms": [r"^Mechanical symptoms: (Yes|No)", r"(denies) locking or catching", r"(Reports) locking and catching"],
    "hst_result": [r"^Home sleep test:? (positive|negative|inconclusive|not performed)"],
    "comorbidity": [r"^Comorbidity: (.+)$", r"^Comorbid (.+?)\.", r"(No) significant comorbidities"],
    "functional_progress": [r"^Functional progress documented: (Yes|No)", r"(No) measurable functional progress",
                            r"(Measurable) functional progress"],
    "plan_of_care_updated": [r"^Updated plan of care: (Yes|No)", r"(Updated) plan of care signed", r"Plan of care (not) updated"],
    "bmi": [r"^BMI:? (\d+(?:\.\d+)?)"],
    "supervised_diet_months": [r"Supervised diet program: (\d+) months", r"Completed (\d+) months of medically supervised diet"],
    "psych_eval": [r"^Psychological evaluation: (Completed|Not completed)", r"Psychological evaluation (completed|pending)"],
}
YES = {"yes", "yes (mri)", "reports", "measurable", "updated", "completed", "confirms", "confirmed"}
NO = {"no", "denies", "not", "not completed", "pending"}


def classify(text: str) -> str:
    t = text.upper()
    if "ADDITIONAL CLINICAL INFORMATION" in t:
        return "additional_info"
    if "CLINICAL SUMMARY" in t or "OFFICE VISIT NOTE" in t:
        return "clinical_note"
    if "PRIOR AUTHORIZATION" in t or "PRI0R AUTH" in t:
        return "pa_request"
    return "unknown"


def _norm_fact(key: str, raw: str) -> object:
    v = raw.strip().rstrip(".")
    low = v.lower()
    if key in ("conservative_weeks", "supervised_diet_months"):
        return int(v)
    if key == "bmi":
        return float(v)
    if key in ("red_flag", "comorbidity"):
        return "none" if low in ("none", "no") else low
    if key == "hst_result":
        return low
    if low in YES or low.startswith("yes"):
        return "yes"
    if low in NO or low.startswith("no"):
        return "no"
    return low


def _norm_field(key: str, raw: str) -> str:
    v = raw.strip()
    if key == "urgency":
        return "expedited" if v.lower() in ("expedited", "urgent") else "standard" if v.lower() == "standard" else v.lower()
    if key == "received_at":
        fmt = "%m/%d/%Y %H:%M" if "/" in v else "%Y-%m-%d %H:%M"
        return datetime.strptime(v, fmt).strftime("%Y-%m-%dT%H:%M")
    return v


def parse_text(text: str, doc: ExtractedDoc) -> ExtractedDoc:
    """Fill any EMPTY field of `doc` from labelled text. Never overwrites a value a cloud provider found."""
    if doc.doc_type == "unknown":
        doc.doc_type = classify(text)
    for fld, pats in FIELD_PATTERNS.items():
        if getattr(doc, fld) not in (None, ""):
            continue
        if doc.doc_type != "pa_request" and fld not in ("request_id", "member_id", "provider_id"):
            continue  # only request forms define codes, urgency and receipt time
        for p in pats:
            m = re.search(p, text, flags=re.MULTILINE)
            if m:
                setattr(doc, fld, _norm_field(fld, m.group(1)))
                break
    if doc.doc_type in ("clinical_note", "additional_info"):
        for key, pats in FACT_PATTERNS.items():
            if doc.facts.get(key) is not None:
                continue
            for p in pats:
                m = re.search(p, text, flags=re.MULTILINE | re.IGNORECASE)
                if m:
                    raw = m.group(1) if m.groups() else "yes"
                    doc.facts[key] = _norm_fact(key, raw)
                    break
    return doc


def pdf_text(path: Path) -> str:
    return "\n".join((p.extract_text() or "") for p in PdfReader(str(path)).pages)


def extract(path: Path) -> ExtractedDoc:
    text = pdf_text(path)
    doc = ExtractedDoc(doc_id=path.stem, file_name=path.name, provider="local", content=text)
    return parse_text(text, doc).score()
