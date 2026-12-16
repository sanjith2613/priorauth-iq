"""Azure providers with FAKE clients shaped like the official SDK results.

This proves our field mapping and fallbacks without keys. It does NOT prove the live service
call; run `python -m priorauth.check_connections` for that once you add keys.
"""

import json
from types import SimpleNamespace as NS

from priorauth.extraction import cu_extractor, docintel_extractor


class Poller:
    def __init__(self, result):
        self._r = result

    def result(self):
        return self._r


def kv(k, v):
    return NS(key=NS(content=k), value=NS(content=v))


def test_docintel_reads_fax_key_value_pairs(settings, summary):
    content = "pri0r auth req (fax copy)\nref no PAR_0006   rcvd 12/05/2026 11:45\nmbr MBR_00440\nprov 0105 / grp 013"
    pairs = [kv("prov", "0105"), kv("grp", "013"), kv("pri", "std"), kv("cpt", "72148"), kv("dx", "M79.18")]
    seen = {}

    def analyze(model_id, body, content_type, features):
        seen.update(model_id=model_id, features=[getattr(f, "value", f) for f in features])
        return Poller(NS(content=content, key_value_pairs=pairs))

    d = docintel_extractor.extract(settings.docs_dir / "PAR_0006.pdf", client=NS(begin_analyze_document=analyze), throttle_sec=0)
    assert seen["model_id"] == "prebuilt-layout" and seen["features"] == ["keyValuePairs"]
    assert (d.provider_id, d.org_id, d.urgency, d.cpt_code, d.icd10_code) == ("PRV_0105", "ORG_013", "standard", "72148", "M79.18")
    assert d.provider == "docintel" and d.confidence == 1.0 and not d.needs_review


def test_content_understanding_reads_narrative_facts(settings, summary):
    fields = {"DocumentType": NS(value="clinical_note"), "RequestId": NS(value="PAR_0007"), "MemberId": NS(value="MBR_00447"),
              "ConservativeTherapyWeeks": NS(value=7), "RedFlag": NS(value="none")}
    result = NS(contents=[NS(markdown="OFFICE VISIT NOTE", fields=fields)])
    fake = NS(begin_analyze_binary=lambda analyzer_id, binary_input, content_type: Poller(result))
    d = cu_extractor.extract(settings.docs_dir / "CLN_0007.pdf", client=fake)
    assert d.provider == "contentunderstanding" and d.facts == {"conservative_weeks": 7, "red_flag": "none"}


def test_cu_analyzer_config_is_valid():
    body = json.loads(cu_extractor.ANALYZER_FILE.read_text(encoding="utf-8"))
    assert body["baseAnalyzerId"] == "prebuilt-document"
    assert set(cu_extractor.FIELD_MAP) | set(cu_extractor.FACT_MAP) == set(body["fieldSchema"]["fields"])
