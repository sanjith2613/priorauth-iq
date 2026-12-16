from collections import Counter

from priorauth.graph.criteria_engine import evaluate_criteria, reference_cases, sla


def test_answer_key_mix():
    ref = Counter(c["determination"] for c in reference_cases())
    assert ref == {"meets_criteria": 15, "does_not_meet": 7, "missing_information": 5, "dx_not_covered": 2, "duplicate": 1}


def test_pipeline_agreement_is_safe(summary):
    assert summary["determination_agreement"] == 0.933 and summary["unsafe_approvals"] == 0


def test_alternative_criteria():
    _, status = evaluate_criteria("POL_105", {"bmi": 36.0, "comorbidity": "hypertension", "supervised_diet_months": 6,
                                              "psych_eval": "yes"}, {})
    assert status == "met"
    _, status = evaluate_criteria("POL_105", {"bmi": 36.0, "comorbidity": "none", "supervised_diet_months": 6, "psych_eval": "yes"}, {})
    assert status == "not_met"
    _, status = evaluate_criteria("POL_101", {"red_flag": "none"}, {})
    assert status == "not_documented"


def test_deadlines():
    assert sla("2026-12-04T10:00", "expedited", "2026-12-07T09:00")["sla_status"] == "at risk"
    assert sla("2026-12-03T08:00", "expedited", "2026-12-07T09:00")["hours_left"] == -25.0
    assert sla("2026-12-06T09:00", "standard", "2026-12-07T09:00")["sla_status"] == "on track"


def test_cases(cases):
    by = {c["request_id"]: c for c in cases}
    assert by["PAR_0023"]["duplicate_of"] == "PAR_0005"
    assert by["PAR_0010"]["determination"] == "meets_criteria" and "ADD_0010" in by["PAR_0010"]["evidence_ids"]
    assert by["PAR_0029"]["determination"] == "dx_not_covered"
    assert by["PAR_0006"]["provider_id"] == "PRV_0105"  # fax form missed it; resolved from the clinical note
    assert by["PAR_0007"]["network"] == "out of network"
