"""Medical-policy criteria engine: turns extracted documents into one reviewed case per request.

For each request it
1. assembles the request form and every supporting document (clinical note, additional info),
2. resolves the provider and organization (form first, then the note author, then the provider
   directory from the Copilot connector),
3. checks the diagnosis against the policy's covered list and looks for duplicate requests,
4. evaluates every policy criterion as met / not met / not documented, with the document that
   proves it,
5. computes the decision deadline (72 hours expedited, 7 calendar days standard),
6. recommends the next step. Only a medical director may issue an adverse determination, so the
   engine never recommends a denial: it routes those cases to a physician.
"""

from __future__ import annotations

from datetime import datetime

from priorauth.data import catalog as C
from priorauth.extraction.schema import ExtractedDoc

RECOMMENDATION = {
    "meets_criteria": "Approve: criteria met (a nurse reviewer may approve)",
    "missing_information": "Pend: request the missing documentation from the provider",
    "does_not_meet": "Refer to medical director: criteria not met (only a physician may deny)",
    "dx_not_covered": "Refer to medical director: diagnosis not covered by the policy",
    "duplicate": "Close as duplicate after confirming with the provider",
    "needs_review": "Manual intake review: request form could not be read completely",
}
AT_RISK_HOURS = {"expedited": 12, "standard": 24}


def _check(cond: list, facts: dict) -> str:
    key, op, val = cond
    got = facts.get(key)
    if got is None:
        return "not_documented"
    if op == "present":
        ok = str(got).lower() not in ("none", "no", "")
    elif op == ">=":
        ok = float(got) >= float(val)
    elif op == "==":
        ok = str(got).lower() == str(val)
    elif op == "in":
        ok = str(got).lower() in val
    else:  # pragma: no cover
        raise ValueError(op)
    return "met" if ok else "not_met"


def evaluate_criteria(policy_id: str, facts: dict, sources: dict) -> tuple[list[dict], str]:
    """Return per-criterion results and the overall criteria status (met / not_met / not_documented)."""
    results, groups = [], {}
    for cr in C.POLICIES[policy_id]["criteria"]:
        states = [_check(c, facts) for c in cr["conds"]]
        status = "not_met" if "not_met" in states else "not_documented" if "not_documented" in states else "met"
        ev = sorted({sources[c[0]] for c in cr["conds"] if c[0] in sources})
        results.append({"criterion": cr["id"], "group": cr["group"], "text": cr["text"], "status": status, "evidence": ev})
        groups.setdefault(cr["group"], []).append(status)
    group_status = ["met" if "met" in g else "not_documented" if "not_documented" in g else "not_met" for g in groups.values()]
    overall = "not_met" if "not_met" in group_status else "not_documented" if "not_documented" in group_status else "met"
    return results, overall


def sla(received_at: str | None, urgency: str | None, as_of: str = C.AS_OF) -> dict:
    urg = urgency if urgency in C.SLA_HOURS else "standard"
    if not received_at:
        return {"deadline_hours": C.SLA_HOURS[urg], "hours_elapsed": None, "hours_left": None, "sla_status": "unknown"}
    elapsed = (datetime.fromisoformat(as_of) - datetime.fromisoformat(received_at)).total_seconds() / 3600
    left = C.SLA_HOURS[urg] - elapsed
    status = "breached" if left < 0 else "at risk" if left <= AT_RISK_HOURS[urg] else "on track"
    return {"deadline_hours": C.SLA_HOURS[urg], "hours_elapsed": round(elapsed, 1), "hours_left": round(left, 1), "sla_status": status}


def build_cases(docs: list[ExtractedDoc], directory: list[dict] | None = None, as_of: str = C.AS_OF) -> list[dict]:
    directory_by_id = {d["id"]: d.get("properties", {}) for d in (directory or [])}
    forms = sorted([d for d in docs if d.doc_type == "pa_request" and d.request_id], key=lambda d: d.request_id)
    support: dict[str, list[ExtractedDoc]] = {}
    for d in docs:
        if d.doc_type in ("clinical_note", "additional_info") and d.request_id:
            support.setdefault(d.request_id, []).append(d)

    cases = []
    for f in forms:
        sup = sorted(support.get(f.request_id, []), key=lambda d: d.doc_id)
        sup = [d for d in sup if d.doc_type == "clinical_note"] + [d for d in sup if d.doc_type == "additional_info"]
        facts, sources = {}, {}
        for d in sup:  # later documents fill gaps the clinical note left
            for k, v in d.facts.items():
                if v is not None and facts.get(k) is None:
                    facts[k], sources[k] = v, d.doc_id
        provider = f.provider_id or next((d.provider_id for d in sup if d.provider_id), None)
        org = f.org_id or directory_by_id.get(provider or "", {}).get("organizationId")
        network = directory_by_id.get(provider or "", {}).get("networkStatus") or C.ORGS.get(org or "", {}).get("network", "unknown")
        policy_id = C.CPT_TO_POLICY.get(f.cpt_code or "")
        case = {"request_id": f.request_id, "member_id": f.member_id, "provider_id": provider, "org_id": org,
                "network": network, "cpt_code": f.cpt_code, "service": C.CPT.get(f.cpt_code or "", "unknown"),
                "icd10_code": f.icd10_code, "policy_id": policy_id,
                "service_line": C.POLICIES[policy_id]["service_line"] if policy_id else "unknown",
                "urgency": f.urgency or "standard", "urgency_read": f.urgency is not None, "received_at": f.received_at,
                "documents": [f.doc_id] + [d.doc_id for d in sup], "facts": facts, "fact_sources": sources,
                "form_needs_review": f.needs_review, "duplicate_of": None, "criteria": [], **sla(f.received_at, f.urgency, as_of)}
        if policy_id:
            needed = C.POLICY_FACTS[policy_id]
            case["doc_completeness"] = round(sum(1 for k in needed if facts.get(k) is not None) / len(needed), 2)
        else:
            case["doc_completeness"] = 0.0
        cases.append(case)

    # duplicates: same member and service, an earlier request within the window
    for c in cases:
        for o in cases:
            if (o is not c and o["member_id"] == c["member_id"] and o["cpt_code"] == c["cpt_code"]
                    and c["received_at"] and o["received_at"] and o["received_at"] < c["received_at"]
                    and (datetime.fromisoformat(c["received_at"]) - datetime.fromisoformat(o["received_at"])).days
                    <= C.DUPLICATE_WINDOW_DAYS):
                c["duplicate_of"] = o["request_id"]

    for c in cases:
        pid = c["policy_id"]
        if pid:
            c["criteria"], c["criteria_status"] = evaluate_criteria(pid, c["facts"], c["fact_sources"])
        else:
            c["criteria_status"] = "not_documented"
        if c["duplicate_of"]:
            det = "duplicate"
        elif not pid or not c["icd10_code"]:
            det = "needs_review"
        elif c["icd10_code"] not in C.POLICIES[pid]["covered_dx"]:
            det = "dx_not_covered"
        else:
            det = {"met": "meets_criteria", "not_met": "does_not_meet", "not_documented": "missing_information"}[c["criteria_status"]]
        c["determination"], c["recommendation"] = det, RECOMMENDATION[det]
        c["evidence_ids"] = list(dict.fromkeys(c["documents"] + ([pid] if pid else []) + ([c["duplicate_of"]] if c["duplicate_of"] else [])))
    return cases


def reference_cases(as_of: str = C.AS_OF) -> list[dict]:
    """The same engine run on the true document contents: the answer key for determinations."""
    docs = []
    for c in C.all_cases():
        docs.append(ExtractedDoc(doc_id=c["request_id"], file_name="", doc_type="pa_request", request_id=c["request_id"],
                                 member_id=c["member_id"], provider_id=c["provider_id"], org_id=c["org_id"],
                                 cpt_code=c["cpt_code"], icd10_code=c["icd10_code"], urgency=c["urgency"],
                                 received_at=c["received_at"]))
        if c["note_template"]:
            docs.append(ExtractedDoc(doc_id=c["request_id"].replace("PAR_", "CLN_"), file_name="", doc_type="clinical_note",
                                     request_id=c["request_id"], member_id=c["member_id"],
                                     facts={k: v for k, v in c["facts"].items() if v is not None}))
    for a in C.ADDITIONAL_INFO:
        docs.append(ExtractedDoc(doc_id=a["doc_id"], file_name="", doc_type="additional_info", request_id=a["request_id"],
                                 member_id=a["member_id"], facts=dict(a["facts"])))
    return build_cases(docs, as_of=as_of)


def determination_agreement(cases: list[dict], reference: list[dict]) -> dict:
    """How often the pipeline's determination matches the answer key, and whether misses are safe.

    Unsafe = the pipeline says 'meets_criteria' when the answer key does not: an approval that a
    reviewer might trust. Every other disagreement routes the case to a person, which is safe.
    """
    ref = {c["request_id"]: c["determination"] for c in reference}
    rows = [{"request_id": c["request_id"], "pipeline": c["determination"], "reference": ref.get(c["request_id"])} for c in cases]
    agree = sum(r["pipeline"] == r["reference"] for r in rows)
    unsafe = [r["request_id"] for r in rows if r["pipeline"] == "meets_criteria" and r["reference"] != "meets_criteria"]
    return {"agreement": round(agree / len(rows), 3), "n": len(rows), "unsafe_approvals": unsafe,
            "disagreements": [r for r in rows if r["pipeline"] != r["reference"]]}
