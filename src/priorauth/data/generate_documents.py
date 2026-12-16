"""Write the demonstration document set (PDFs) and the mock Microsoft 365 tenant (JSON).

Run:  python -m priorauth.data.generate_documents

PDFs are used because Azure Document Intelligence and Content Understanding read real files,
so the same document set works offline (pypdf) and live (Azure) with no code changes.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from fpdf import FPDF

from priorauth.config import Settings
from priorauth.data import catalog as C

COMPLAINT = {
    "POL_101": "Low back pain radiating to the leg",
    "POL_102": "Right knee pain with suspected meniscal tear",
    "POL_103": "Loud snoring, witnessed apneas and daytime sleepiness",
    "POL_104": "Knee rehabilitation, request to continue therapy beyond 20 visits",
    "POL_105": "Severe obesity, evaluation for sleeve gastrectomy",
}


def _pdf(lines: list[str], path: Path, title: str) -> None:
    pdf = FPDF(format="Letter")
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
    pdf.set_title(title)
    pdf.set_font("Helvetica", "B", 15)
    pdf.cell(0, 10, lines[0], new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 11)
    for line in lines[1:]:
        pdf.multi_cell(0, 7, line, new_x="LMARGIN", new_y="NEXT")
    pdf.output(str(path))


def _note_id(request_id: str) -> str:
    return request_id.replace("PAR_", "CLN_")


# ---- request forms -------------------------------------------------------------------------
def request_lines(c: dict) -> list[str]:
    rid, recv = c["request_id"], datetime.fromisoformat(c["received_at"])
    attach = _note_id(rid) if c["note_template"] else "none"
    if c["form_template"] == "A":  # provider portal form, fully labelled
        return ["PRIOR AUTHORIZATION REQUEST", "Submitted via: Provider portal", f"Request ID: {rid}",
                f"Received: {recv:%Y-%m-%d %H:%M}", f"Urgency: {c['urgency'].title()}", f"Member ID: {c['member_id']}",
                f"Requesting provider: {c['provider_id']}", f"Provider organization: {c['org_id']}",
                f"Service requested: CPT {c['cpt_code']} - {C.CPT[c['cpt_code']]}",
                f"Diagnosis: ICD-10 {c['icd10_code']} - {C.ICD10[c['icd10_code']]}", "Units: 1",
                f"Clinical documentation attached: {attach}"]
    if c["form_template"] == "B":  # electronic PA summary: codes only, no descriptions
        return ["ELECTRONIC PRIOR AUTHORIZATION (ePA) SUMMARY", f"Ref {rid} | Recv {recv:%Y-%m-%d %H:%M} | Priority {c['urgency'].upper()}",
                f"Patient {c['member_id']}", f"Ordering {c['provider_id']} ({c['org_id']})", f"Proc {c['cpt_code']} x1",
                f"Dx {c['icd10_code']}", f"Attachments: {attach}"]
    # "C": faxed copy with abbreviations that strict label rules only partly read
    prov, org = c["provider_id"].replace("PRV_", ""), c["org_id"].replace("ORG_", "")
    pri = "urg" if c["urgency"] == "expedited" else "std"
    return ["pri0r auth req (fax copy)", f"ref no {rid}   rcvd {recv:%m/%d/%Y %H:%M}", f"mbr {c['member_id']}",
            f"prov {prov} / grp {org}", f"cpt{c['cpt_code']}  dx {c['icd10_code']}", f"pri: {pri}", f"att: {attach}"]


# ---- clinical notes ------------------------------------------------------------------------
LABELS = {
    "conservative_weeks": lambda v: f"Conservative therapy: {v} weeks of physical therapy and anti-inflammatory medication",
    "red_flag": lambda v: f"Red flags: {'None' if v == 'none' else v}",
    "imaging_confirmed": lambda v: f"Imaging confirms tear: {'Yes (MRI)' if v == 'yes' else 'No (no advanced imaging performed)'}",
    "mechanical_symptoms": lambda v: f"Mechanical symptoms: {'Yes' if v == 'yes' else 'No'}",
    "hst_result": lambda v: f"Home sleep test: {v}",
    "comorbidity": lambda v: f"Comorbidity: {'None' if v == 'none' else v}",
    "functional_progress": lambda v: f"Functional progress documented: {'Yes' if v == 'yes' else 'No'}",
    "plan_of_care_updated": lambda v: f"Updated plan of care: {'Yes' if v == 'yes' else 'No'}",
    "bmi": lambda v: f"BMI: {v}",
    "supervised_diet_months": lambda v: f"Supervised diet program: {v} months",
    "psych_eval": lambda v: f"Psychological evaluation: {'Completed' if v == 'yes' else 'Not completed'}",
}


def _narrative(policy: str, f: dict) -> list[str]:
    """Free-text office note. Some phrasings (abbreviations, indirect wording) defeat strict rules."""
    out: list[str] = []
    if f.get("conservative_weeks") is not None:
        if policy == "POL_101":
            out.append(f"Has done PT twice weekly since mid-October (about {f['conservative_weeks']} wks) with naproxen, minimal relief.")
        else:
            out.append(f"Completed {f['conservative_weeks']} weeks of physical therapy.")
    if "red_flag" in f and f["red_flag"] is not None:
        out.append("No red-flag findings on exam." if f["red_flag"] == "none" else f"Red-flag findings: {f['red_flag']}.")
    if f.get("imaging_confirmed") == "yes":
        out.append("MRI on 11/02 shows a complex tear of the posterior horn of the medial meniscus.")
    elif f.get("imaging_confirmed") == "no":
        out.append("No advanced imaging performed.")
    if f.get("mechanical_symptoms") is not None:
        out.append("Reports locking and catching of the knee." if f["mechanical_symptoms"] == "yes" else "Patient denies locking or catching.")
    if f.get("hst_result") is not None:
        out.append(f"Home sleep test {f['hst_result']}.")
    if f.get("bmi") is not None:
        out.append(f"BMI {f['bmi']}.")
    if "comorbidity" in f and f["comorbidity"] is not None:
        out.append("No significant comorbidities." if f["comorbidity"] == "none" else f"Comorbid {f['comorbidity']}.")
    if f.get("supervised_diet_months") is not None:
        out.append(f"Completed {f['supervised_diet_months']} months of medically supervised diet.")
    if f.get("psych_eval") is not None:
        out.append("Psychological evaluation completed 10/15." if f["psych_eval"] == "yes" else "Psychological evaluation pending.")
    if f.get("functional_progress") is not None:
        out.append("Measurable functional progress: knee flexion improved from 85 to 110 degrees."
                   if f["functional_progress"] == "yes" else "No measurable functional progress over the last 6 visits.")
    if f.get("plan_of_care_updated") is not None:
        out.append("Updated plan of care signed 12/01." if f["plan_of_care_updated"] == "yes" else "Plan of care not updated.")
    return out


def note_lines(c: dict) -> list[str]:
    nid, f = _note_id(c["request_id"]), c["facts"]
    if c["note_template"] == "A":
        lines = ["CLINICAL SUMMARY FOR PRIOR AUTHORIZATION", f"Note ID: {nid}", f"Request ID: {c['request_id']}",
                 f"Member ID: {c['member_id']}", f"Author: {c['provider_id']}", f"Chief complaint: {COMPLAINT[c['policy_id']]}"]
        lines += [LABELS[k](v) for k, v in f.items() if v is not None]
        if any(v is None for v in f.values()):
            lines.append("Additional history: records from prior treating providers to follow.")
        lines.append("Assessment: requesting authorization per attached request.")
        return lines
    return ["OFFICE VISIT NOTE", f"{nid} re {c['request_id']}, member {c['member_id']}, seen by {c['provider_id']}.",
            f"{COMPLAINT[c['policy_id']]}.", *_narrative(c["policy_id"], f),
            "Plan: request prior authorization."]


def additional_lines(a: dict) -> list[str]:
    lines = ["ADDITIONAL CLINICAL INFORMATION", f"Document ID: {a['doc_id']}", f"Request ID: {a['request_id']}",
             f"Member ID: {a['member_id']}", f"Received: {a['date']}"]
    lines += [LABELS[k](v) for k, v in a["facts"].items()]
    return lines


# ---- mock Microsoft 365 tenant -------------------------------------------------------------
def policy_text(pid: str) -> str:
    p = C.POLICIES[pid]
    crit = " ".join(f"{cr['id']}: {cr['text']}." for cr in p["criteria"])
    return (f"Medical policy {pid}: {p['title']}. Applies to CPT {p['cpt']} ({C.CPT[p['cpt']]}). Covered diagnoses: "
            f"{', '.join(p['covered_dx'])}. Criteria: {crit} Requests that do not meet criteria must be reviewed by a medical director.")


def m365_tenant() -> dict:
    """A small Microsoft 365 tenant in the same JSON shapes Microsoft Graph returns."""
    users = [{"id": u["id"], "displayName": f"{u['role']} {u['id']}", "jobTitle": u["role"],
              "mail": f"{u['id'].lower().replace('_', '')}@healthplan.example", "officeLocation": "UM operations"}
             for u in C.STAFF]
    directory = [{"id": pid, "properties": {"providerId": pid, "organizationId": org, "specialty": spec,
                  "networkStatus": C.ORGS[org]["network"], "organizationType": C.ORGS[org]["type"]},
                  "content": {"type": "text", "value": f"Provider {pid}, {spec}, {org} ({C.ORGS[org]['type']}), {C.ORGS[org]['network']}"}}
                 for pid, (org, spec) in C.PROVIDERS.items()]
    msgs = [
        ("MSG_001", "2026-12-04T15:20:00Z", "intake@org013.example", "um-intake@healthplan.example",
         "PAR_0004 physical therapy records to follow",
         "Physical therapy records for member MBR_00433 (PAR_0004) will be faxed by Friday 12/11. The patient has "
         "been in therapy since October but the notes are with an outside clinic.", []),
        ("MSG_002", "2026-12-05T10:05:00Z", "scheduling@org014.example", "um-intake@healthplan.example",
         "Additional clinical information for PAR_0010",
         "Attached is additional clinical information ADD_0010 for PAR_0010: the patient completed 10 weeks of "
         "supervised physical therapy before the surgery request.", ["ADD_0010.pdf"]),
        ("MSG_003", "2026-11-20T09:00:00Z", "usr04@healthplan.example", "um-team@healthplan.example",
         "Reminder: who may issue adverse determinations",
         "Nurse reviewers may approve requests that meet policy criteria. Only a medical director may issue an "
         "adverse determination (denial), and every denial must state a specific reason.", []),
        ("MSG_004", "2026-12-06T11:35:00Z", "intake@org015.example", "um-intake@healthplan.example",
         "Resubmitting lumbar MRI request for MBR_00418",
         "We have not received a decision on PAR_0005 for member MBR_00418, so we resubmitted the same lumbar MRI "
         "request as PAR_0023.", []),
        ("MSG_005", "2026-12-04T16:45:00Z", "usr02@healthplan.example", "usr04@healthplan.example",
         "Peer-to-peer requested for PAR_0014",
         "Provider PRV_0110 requests a peer-to-peer discussion for PAR_0014. The home sleep test was positive, so "
         "an in-lab study does not meet POL_103 as written.", []),
        ("MSG_006", "2026-12-03T08:10:00Z", "office@org016.example", "um-intake@healthplan.example",
         "Expedited sleep study request PAR_0017",
         "Expedited request PAR_0017: the patient is a commercial driver with severe daytime sleepiness. Please "
         "review urgently.", []),
        ("MSG_007", "2026-10-02T14:00:00Z", "usr05@healthplan.example", "um-team@healthplan.example",
         "ORG_016 network status change",
         "ORG_016 is out of network effective 2026-10-01. Requests from ORG_016 providers need an out-of-network "
         "exception review before approval.", []),
        ("MSG_008", "2026-12-05T12:30:00Z", "intake@org013.example", "um-intake@healthplan.example",
         "Updated plan of care for PAR_0020",
         "The updated plan of care for PAR_0020 is being signed this week and will be uploaded to the portal.", []),
    ]
    messages = [{"id": i, "receivedDateTime": t, "from": {"emailAddress": {"address": f}},
                 "toRecipients": [{"emailAddress": {"address": to}}], "subject": s, "bodyPreview": b,
                 "attachments": a} for i, t, f, to, s, b, a in msgs]
    files = [{"id": pid, "name": f"{pid}_{p['title'].split(':')[0].replace(' ', '_')}.docx",
              "webUrl": f"https://healthplan.sharepoint.example/sites/um/policies/{pid}.docx", "content": policy_text(pid)}
             for pid, p in C.POLICIES.items()]
    files += [
        {"id": "FILE_201", "name": "UM_Decision_Timeframes.docx", "webUrl": "https://healthplan.sharepoint.example/sites/um/FILE_201.docx",
         "content": "Decision timeframes (CMS-0057-F): expedited requests within 72 hours, standard requests within 7 "
                    "calendar days of receipt. Escalate expedited requests with less than 12 hours remaining."},
        {"id": "FILE_202", "name": "Adverse_Determination_Procedure.docx", "webUrl": "https://healthplan.sharepoint.example/sites/um/FILE_202.docx",
         "content": "Requests that do not meet criteria or have a non-covered diagnosis are referred to a medical "
                    "director. Missing documentation is requested from the provider before any adverse determination."},
        {"id": "FILE_203", "name": "Out_of_Network_Exception_Procedure.docx", "webUrl": "https://healthplan.sharepoint.example/sites/um/FILE_203.docx",
         "content": "Requests from out-of-network providers require a network exception review by provider relations "
                    "in addition to medical necessity review."},
    ]
    return {"users": users, "messages": messages, "driveItems": files, "externalItems": directory}


def ground_truth() -> dict:
    docs: dict[str, dict] = {}
    for c in C.all_cases():
        recv = datetime.fromisoformat(c["received_at"]).strftime("%Y-%m-%dT%H:%M")
        docs[c["request_id"]] = {"doc_type": "pa_request", "request_id": c["request_id"], "member_id": c["member_id"],
                                 "provider_id": c["provider_id"], "org_id": c["org_id"], "cpt_code": c["cpt_code"],
                                 "icd10_code": c["icd10_code"], "urgency": c["urgency"], "received_at": recv,
                                 "template": c["form_template"]}
        if c["note_template"]:
            docs[_note_id(c["request_id"])] = {"doc_type": "clinical_note", "request_id": c["request_id"],
                                               "member_id": c["member_id"], "facts": c["facts"],
                                               "template": c["note_template"]}
    for a in C.ADDITIONAL_INFO:
        docs[a["doc_id"]] = {"doc_type": "additional_info", "request_id": a["request_id"], "member_id": a["member_id"],
                             "facts": a["facts"], "template": "A"}
    return {"documents": docs}


def generate(settings: Settings | None = None) -> dict:
    s = settings or Settings.offline()
    s.make_dirs()
    n = 0
    for c in C.all_cases():
        _pdf(request_lines(c), s.docs_dir / f"{c['request_id']}.pdf", c["request_id"]); n += 1
        if c["note_template"]:
            nid = _note_id(c["request_id"])
            _pdf(note_lines(c), s.docs_dir / f"{nid}.pdf", nid); n += 1
    for a in C.ADDITIONAL_INFO:
        _pdf(additional_lines(a), s.docs_dir / f"{a['doc_id']}.pdf", a["doc_id"]); n += 1
    tenant = m365_tenant()
    for name, rows in tenant.items():
        (s.m365_dir / f"{name}.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    (s.docs_dir / "ground_truth.json").write_text(json.dumps(ground_truth(), indent=2), encoding="utf-8")
    from priorauth.data.history import write_history

    hist = write_history(s)
    return {"pdfs": n, "emails": len(tenant["messages"]), "files": len(tenant["driveItems"]),
            "users": len(tenant["users"]), "directory": len(tenant["externalItems"]), "history_rows": hist}


if __name__ == "__main__":
    out = generate(Settings())
    print(f"Wrote {out['pdfs']} PDFs to data/sample_docs, {out['history_rows']} historical requests to data/history, "
          f"and a mock Microsoft 365 tenant ({out['emails']} emails, {out['files']} SharePoint files, "
          f"{out['users']} users, {out['directory']} provider directory items)")
