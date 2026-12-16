"""Azure AI Document Intelligence: prebuilt-layout with the free keyValuePairs add-on (v4 GA API).

Request forms arrive as portal PDFs, ePA summaries and faxes with different labels. The layout
model returns OCR text plus key-value pairs ("Member ID" -> "MBR_00412") from any layout, and the
F0 tier gives 500 free pages a month. Pairs are mapped to our schema; anything still empty is
filled from the OCR text with the same rules the offline parser uses.
"""

from __future__ import annotations

import os
import re
import time
from pathlib import Path

from priorauth.extraction.local_extractor import _norm_field, parse_text
from priorauth.extraction.schema import ExtractedDoc

MODEL_ID = "prebuilt-layout"
KEY_MAP = {  # normalized key text -> our field
    "request id": "request_id", "ref": "request_id", "ref no": "request_id",
    "member id": "member_id", "patient": "member_id", "mbr": "member_id",
    "requesting provider": "provider_id", "ordering": "provider_id", "prov": "provider_id", "author": "provider_id",
    "provider organization": "org_id", "grp": "org_id",
    "service requested": "cpt_code", "proc": "cpt_code", "cpt": "cpt_code",
    "diagnosis": "icd10_code", "dx": "icd10_code",
    "urgency": "urgency", "priority": "urgency", "pri": "urgency",
    "received": "received_at", "recv": "received_at", "rcvd": "received_at",
}
URGENCY = {"urg": "expedited", "urgent": "expedited", "expedited": "expedited", "std": "standard", "standard": "standard"}


def _client():
    from azure.ai.documentintelligence import DocumentIntelligenceClient
    from azure.core.credentials import AzureKeyCredential

    endpoint, key = os.getenv("DOCINTEL_ENDPOINT", ""), os.getenv("DOCINTEL_KEY", "")
    if not endpoint or not key:
        raise RuntimeError("Set DOCINTEL_ENDPOINT and DOCINTEL_KEY in .env to use Document Intelligence")
    return DocumentIntelligenceClient(endpoint=endpoint, credential=AzureKeyCredential(key))


def map_pair(key: str, value: str) -> tuple[str, str] | None:
    """Turn one key-value pair into (field, normalized value), or None if we do not use it."""
    k = re.sub(r"[^a-z0-9 ]", "", (key or "").lower()).strip()
    fld = KEY_MAP.get(k)
    v = (value or "").strip()
    if not fld or not v:
        return None
    if fld == "cpt_code":
        m = re.search(r"\b(\d{5})\b", v)
        return (fld, m.group(1)) if m else None
    if fld == "icd10_code":
        m = re.search(r"\b([A-Z]\d{2}\.\w+)", v)
        return (fld, m.group(1)) if m else None
    if fld == "provider_id":
        m = re.search(r"(?:PRV_)?(\d{4})", v)
        return (fld, f"PRV_{m.group(1)}") if m else None
    if fld == "org_id":
        m = re.search(r"(?:ORG_)?(\d{3})", v)
        return (fld, f"ORG_{m.group(1)}") if m else None
    if fld == "urgency":
        return (fld, URGENCY.get(v.lower().split()[0], v.lower()))
    if fld == "received_at":
        try:
            return (fld, _norm_field(fld, v[:16]))
        except ValueError:
            return None
    return fld, v.split()[0]


def extract(path: Path, client=None, throttle_sec: float = 3.5) -> ExtractedDoc:
    from azure.ai.documentintelligence.models import DocumentAnalysisFeature

    client = client or _client()
    poller = client.begin_analyze_document(MODEL_ID, body=path.read_bytes(), content_type="application/pdf",
                                           features=[DocumentAnalysisFeature.KEY_VALUE_PAIRS])
    result = poller.result()
    doc = ExtractedDoc(doc_id=path.stem, file_name=path.name, provider="docintel", content=result.content or "")
    from priorauth.extraction.local_extractor import classify

    doc.doc_type = classify(doc.content)
    for kv in getattr(result, "key_value_pairs", None) or []:
        key = kv.key.content if kv.key is not None else ""
        value = kv.value.content if kv.value is not None else ""
        hit = map_pair(key, value)
        if hit and getattr(doc, hit[0]) in (None, ""):
            setattr(doc, hit[0], hit[1])
    doc = parse_text(doc.content, doc).score()
    if throttle_sec:
        time.sleep(throttle_sec)  # the F0 tier allows a small number of calls per minute
    return doc
