"""Reference data for the demonstration health plan: medical policies, providers, members and
30 open prior-authorization (PA) requests with known outcomes.

All identifiers are generic codes (MBR_00412, PRV_0101, ORG_011, USR_02). CPT and ICD-10 codes
are real public codes so the documents read like real utilization-management (UM) work.
Known outcomes give us ground truth to measure extraction, criteria checks, search and agents.
"""

from __future__ import annotations

AS_OF = "2026-12-07T09:00:00"  # the moment the work queue is evaluated (fixed, so results are reproducible)
SLA_HOURS = {"expedited": 72, "standard": 168}  # CMS-0057-F decision timeframes (72 hours / 7 calendar days)
DUPLICATE_WINDOW_DAYS = 30

CPT = {
    "72148": "MRI lumbar spine without contrast",
    "29881": "Knee arthroscopy with meniscectomy",
    "95810": "Attended in-lab polysomnography (sleep study)",
    "97110": "Physical therapy therapeutic exercise",
    "43775": "Laparoscopic sleeve gastrectomy (bariatric surgery)",
}

ICD10 = {
    "M54.16": "Radiculopathy, lumbar region",
    "M54.17": "Radiculopathy, lumbosacral region",
    "M51.16": "Intervertebral disc disorder with radiculopathy, lumbar region",
    "M51.17": "Intervertebral disc disorder with radiculopathy, lumbosacral region",
    "M54.50": "Low back pain, unspecified",
    "M79.18": "Myalgia, other site",
    "S83.241A": "Other tear of medial meniscus, right knee, initial encounter",
    "M23.221": "Derangement of posterior horn of medial meniscus due to old tear, right knee",
    "G47.33": "Obstructive sleep apnea",
    "G47.30": "Sleep apnea, unspecified",
    "M17.11": "Unilateral primary osteoarthritis, right knee",
    "M25.561": "Pain in right knee",
    "S83.511A": "Sprain of anterior cruciate ligament of right knee, initial encounter",
    "Z96.651": "Presence of right artificial knee joint",
    "E66.01": "Morbid (severe) obesity due to excess calories",
    "E66.9": "Obesity, unspecified",
}

# Each criterion: conditions that must ALL hold. Criteria that share a group are alternatives (any one
# satisfies the group). Every group must be satisfied for the request to meet the policy.
POLICIES = {
    "POL_101": {
        "title": "Advanced imaging: MRI of the lumbar spine", "cpt": "72148", "service_line": "imaging",
        "covered_dx": ["M54.16", "M54.17", "M51.16", "M51.17", "M54.50"],
        "criteria": [
            {"id": "POL_101.C1", "group": "A", "text": "At least 6 weeks of documented conservative therapy",
             "conds": [["conservative_weeks", ">=", 6]]},
            {"id": "POL_101.C2", "group": "A", "text": "OR a red-flag finding (neurological deficit, suspected cauda equina, cancer history, fracture)",
             "conds": [["red_flag", "present", None]]},
        ],
    },
    "POL_102": {
        "title": "Knee arthroscopy with meniscectomy", "cpt": "29881", "service_line": "orthopedic surgery",
        "covered_dx": ["S83.241A", "M23.221"],
        "criteria": [
            {"id": "POL_102.C1", "group": "A", "text": "Meniscal tear confirmed on MRI",
             "conds": [["imaging_confirmed", "==", "yes"]]},
            {"id": "POL_102.C2", "group": "B", "text": "At least 6 weeks of conservative therapy",
             "conds": [["conservative_weeks", ">=", 6]]},
            {"id": "POL_102.C3", "group": "C", "text": "Mechanical symptoms (locking or catching)",
             "conds": [["mechanical_symptoms", "==", "yes"]]},
        ],
    },
    "POL_103": {
        "title": "Attended in-lab polysomnography (sleep study)", "cpt": "95810", "service_line": "sleep medicine",
        "covered_dx": ["G47.33", "G47.30"],
        "criteria": [
            {"id": "POL_103.C1", "group": "A", "text": "Home sleep apnea test negative or inconclusive despite high clinical suspicion",
             "conds": [["hst_result", "in", ["negative", "inconclusive"]]]},
            {"id": "POL_103.C2", "group": "A", "text": "OR a comorbidity that makes a home test inappropriate (heart failure, COPD, neuromuscular disease)",
             "conds": [["comorbidity", "present", None]]},
        ],
    },
    "POL_104": {
        "title": "Outpatient physical therapy beyond 20 visits", "cpt": "97110", "service_line": "rehabilitation",
        "covered_dx": ["M17.11", "M25.561", "S83.511A", "Z96.651"],
        "criteria": [
            {"id": "POL_104.C1", "group": "A", "text": "Measurable functional progress documented",
             "conds": [["functional_progress", "==", "yes"]]},
            {"id": "POL_104.C2", "group": "B", "text": "Updated plan of care signed by the treating provider",
             "conds": [["plan_of_care_updated", "==", "yes"]]},
        ],
    },
    "POL_105": {
        "title": "Bariatric surgery: laparoscopic sleeve gastrectomy", "cpt": "43775", "service_line": "bariatric surgery",
        "covered_dx": ["E66.01"],
        "criteria": [
            {"id": "POL_105.C1", "group": "A", "text": "BMI of 40 or more",
             "conds": [["bmi", ">=", 40]]},
            {"id": "POL_105.C2", "group": "A", "text": "OR BMI of 35 or more with an obesity-related comorbidity",
             "conds": [["bmi", ">=", 35], ["comorbidity", "present", None]]},
            {"id": "POL_105.C3", "group": "B", "text": "At least 6 months of medically supervised diet",
             "conds": [["supervised_diet_months", ">=", 6]]},
            {"id": "POL_105.C4", "group": "C", "text": "Pre-operative psychological evaluation completed",
             "conds": [["psych_eval", "==", "yes"]]},
        ],
    },
}
CPT_TO_POLICY = {p["cpt"]: pid for pid, p in POLICIES.items()}
POLICY_FACTS = {pid: sorted({c[0] for cr in p["criteria"] for c in cr["conds"]}) for pid, p in POLICIES.items()}

ORGS = {
    "ORG_011": {"type": "Multispecialty clinic", "network": "in network"},
    "ORG_012": {"type": "Orthopedic group", "network": "in network"},
    "ORG_013": {"type": "Physical medicine group", "network": "in network"},
    "ORG_014": {"type": "Hospital outpatient department", "network": "in network"},
    "ORG_015": {"type": "Ambulatory surgery center", "network": "in network"},
    "ORG_016": {"type": "Independent specialty practice", "network": "out of network"},
}

PROVIDERS = {  # provider id -> (organization, specialty)
    "PRV_0101": ("ORG_011", "Family medicine"), "PRV_0102": ("ORG_011", "Internal medicine"),
    "PRV_0103": ("ORG_012", "Orthopedic surgery"), "PRV_0104": ("ORG_013", "Physical medicine"),
    "PRV_0105": ("ORG_013", "Physical medicine"), "PRV_0106": ("ORG_012", "Orthopedic surgery"),
    "PRV_0107": ("ORG_014", "General surgery"), "PRV_0108": ("ORG_015", "Orthopedic surgery"),
    "PRV_0109": ("ORG_015", "Spine and bariatric surgery"), "PRV_0110": ("ORG_014", "Sleep medicine"),
    "PRV_0111": ("ORG_016", "Neurology"), "PRV_0112": ("ORG_016", "Sleep medicine"),
}

STAFF = [  # health-plan users (Microsoft Graph /users)
    {"id": "USR_01", "role": "Intake Coordinator"}, {"id": "USR_02", "role": "UM Nurse Reviewer"},
    {"id": "USR_03", "role": "UM Nurse Reviewer"}, {"id": "USR_04", "role": "Medical Director"},
    {"id": "USR_05", "role": "Provider Relations Lead"},
]

# Request templates: A = provider portal form, B = electronic PA (ePA) summary, C = faxed copy.
# Note templates: A = structured clinical summary, B = narrative office note.
# facts: clinical facts documented in the note (None = not documented). note=None means no note was sent.
CASES = [
    # id, member, provider, policy, dx, urgency, received, form tpl, note tpl, facts
    ("PAR_0001", "MBR_00412", "PRV_0101", "POL_101", "M54.16", "standard", "2026-12-02T10:15", "A", "A",
     {"conservative_weeks": 8, "red_flag": "none"}),
    ("PAR_0002", "MBR_00415", "PRV_0102", "POL_101", "M51.16", "expedited", "2026-12-04T10:00", "B", "A",
     {"conservative_weeks": 2, "red_flag": "progressive neurological deficit (foot drop)"}),
    ("PAR_0003", "MBR_00421", "PRV_0103", "POL_101", "M54.50", "standard", "2026-11-29T14:00", "A", "A",
     {"conservative_weeks": 3, "red_flag": "none"}),
    ("PAR_0004", "MBR_00433", "PRV_0104", "POL_101", "M54.16", "standard", "2026-12-03T09:30", "A", "A",
     {"conservative_weeks": None, "red_flag": "none"}),
    ("PAR_0005", "MBR_00418", "PRV_0109", "POL_101", "M54.17", "standard", "2026-11-30T16:20", "B", "A",
     {"conservative_weeks": 10, "red_flag": "none"}),
    ("PAR_0006", "MBR_00440", "PRV_0105", "POL_101", "M79.18", "standard", "2026-12-05T11:45", "C", "A",
     {"conservative_weeks": 6, "red_flag": "none"}),
    ("PAR_0007", "MBR_00447", "PRV_0111", "POL_101", "M51.17", "standard", "2026-12-01T08:50", "A", "B",
     {"conservative_weeks": 7, "red_flag": "none"}),
    ("PAR_0008", "MBR_00451", "PRV_0106", "POL_102", "S83.241A", "standard", "2026-12-02T13:10", "A", "A",
     {"imaging_confirmed": "yes", "conservative_weeks": 8, "mechanical_symptoms": "yes"}),
    ("PAR_0009", "MBR_00452", "PRV_0106", "POL_102", "M23.221", "standard", "2026-12-03T15:30", "B", "A",
     {"imaging_confirmed": "no", "conservative_weeks": 6, "mechanical_symptoms": "yes"}),
    ("PAR_0010", "MBR_00460", "PRV_0107", "POL_102", "S83.241A", "standard", "2026-12-01T12:00", "A", "A",
     {"imaging_confirmed": "yes", "conservative_weeks": None, "mechanical_symptoms": "yes"}),
    ("PAR_0011", "MBR_00463", "PRV_0107", "POL_102", "M23.221", "expedited", "2026-12-06T15:00", "A", "B",
     {"imaging_confirmed": "yes", "conservative_weeks": 12, "mechanical_symptoms": "no"}),
    ("PAR_0012", "MBR_00470", "PRV_0108", "POL_102", "S83.241A", "standard", "2026-12-04T09:20", "C", "B",
     {"imaging_confirmed": "yes", "conservative_weeks": 7, "mechanical_symptoms": "yes"}),
    ("PAR_0013", "MBR_00472", "PRV_0110", "POL_103", "G47.33", "standard", "2026-12-02T08:40", "A", "A",
     {"hst_result": "inconclusive", "comorbidity": "none"}),
    ("PAR_0014", "MBR_00475", "PRV_0110", "POL_103", "G47.33", "standard", "2026-12-03T10:05", "B", "A",
     {"hst_result": "positive", "comorbidity": "none"}),
    ("PAR_0015", "MBR_00481", "PRV_0102", "POL_103", "G47.33", "standard", "2026-12-05T14:30", "A", "B",
     {"hst_result": "not performed", "comorbidity": "heart failure"}),
    ("PAR_0016", "MBR_00484", "PRV_0103", "POL_103", "G47.30", "standard", "2026-12-04T16:00", "C", None, None),
    ("PAR_0017", "MBR_00488", "PRV_0112", "POL_103", "G47.33", "expedited", "2026-12-03T08:00", "A", "A",
     {"hst_result": "negative", "comorbidity": "none"}),
    ("PAR_0018", "MBR_00490", "PRV_0104", "POL_104", "M17.11", "standard", "2026-12-01T10:10", "A", "A",
     {"functional_progress": "yes", "plan_of_care_updated": "yes"}),
    ("PAR_0019", "MBR_00493", "PRV_0104", "POL_104", "M25.561", "standard", "2026-11-30T11:00", "B", "A",
     {"functional_progress": "no", "plan_of_care_updated": "yes"}),
    ("PAR_0020", "MBR_00495", "PRV_0105", "POL_104", "S83.511A", "standard", "2026-12-04T13:25", "A", "A",
     {"functional_progress": "yes", "plan_of_care_updated": None}),
    ("PAR_0021", "MBR_00497", "PRV_0108", "POL_104", "M17.11", "standard", "2026-12-06T09:00", "C", "A",
     {"functional_progress": "yes", "plan_of_care_updated": "yes"}),
    ("PAR_0022", "MBR_00499", "PRV_0111", "POL_104", "Z96.651", "standard", "2026-12-05T10:40", "A", "B",
     {"functional_progress": "yes", "plan_of_care_updated": "yes"}),
    ("PAR_0023", "MBR_00418", "PRV_0109", "POL_101", "M54.17", "standard", "2026-12-06T11:30", "A", "A",
     {"conservative_weeks": 10, "red_flag": "none"}),
    ("PAR_0024", "MBR_00502", "PRV_0101", "POL_104", "M17.11", "standard", "2026-12-05T15:50", "B", "A",
     {"functional_progress": None, "plan_of_care_updated": None}),
    ("PAR_0025", "MBR_00505", "PRV_0109", "POL_105", "E66.01", "standard", "2026-12-02T11:00", "A", "A",
     {"bmi": 42.3, "comorbidity": "type 2 diabetes", "supervised_diet_months": 6, "psych_eval": "yes"}),
    ("PAR_0026", "MBR_00508", "PRV_0109", "POL_105", "E66.01", "standard", "2026-12-03T13:15", "A", "A",
     {"bmi": 36.1, "comorbidity": "none", "supervised_diet_months": 6, "psych_eval": "yes"}),
    ("PAR_0027", "MBR_00511", "PRV_0112", "POL_105", "E66.01", "standard", "2026-12-04T10:30", "B", "B",
     {"bmi": 38.5, "comorbidity": "obstructive sleep apnea", "supervised_diet_months": 4, "psych_eval": "yes"}),
    ("PAR_0028", "MBR_00514", "PRV_0107", "POL_105", "E66.01", "standard", "2026-12-05T09:10", "A", "A",
     {"bmi": 44.0, "comorbidity": "none", "supervised_diet_months": 7, "psych_eval": None}),
    ("PAR_0029", "MBR_00517", "PRV_0107", "POL_105", "E66.9", "standard", "2026-12-06T14:20", "C", "A",
     {"bmi": 41.0, "comorbidity": "none", "supervised_diet_months": 6, "psych_eval": "yes"}),
    ("PAR_0030", "MBR_00520", "PRV_0103", "POL_105", "E66.01", "standard", "2026-12-01T15:40", "A", "B",
     {"bmi": 41.0, "comorbidity": "hypertension", "supervised_diet_months": 9, "psych_eval": "yes"}),
]

# Additional clinical information that arrived after the request (linked by email MSG_002).
ADDITIONAL_INFO = [
    {"doc_id": "ADD_0010", "request_id": "PAR_0010", "member_id": "MBR_00460", "date": "2026-12-05",
     "facts": {"conservative_weeks": 10}},
]


def case(request_id: str) -> dict:
    for c in CASES:
        if c[0] == request_id:
            keys = ["request_id", "member_id", "provider_id", "policy_id", "icd10_code", "urgency", "received_at",
                    "form_template", "note_template", "facts"]
            d = dict(zip(keys, c))
            d["org_id"] = PROVIDERS[d["provider_id"]][0]
            d["cpt_code"] = POLICIES[d["policy_id"]]["cpt"]
            return d
    raise KeyError(request_id)


def all_cases() -> list[dict]:
    return [case(c[0]) for c in CASES]
