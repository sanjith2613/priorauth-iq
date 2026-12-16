"""The review agent's tools. Both harnesses get the SAME tools, so any difference is the harness.

Each tool returns JSON-able data plus `evidence_ids`: the ids the tool really surfaced. The
Copilot-style harness uses them to verify every citation in the final answer.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

import networkx as nx

from priorauth.data import catalog as C
from priorauth.extraction.schema import ExtractedDoc
from priorauth.m365.mock_graph import flatten_hits

ID_RE = re.compile(r"\b(?:PAR_\d{4}|CLN_\d{4}|ADD_\d{4}|POL_\d{3}|MSG_\d{3}|FILE_\d{3}|MBR_\d{5}|PRV_\d{4}|ORG_\d{3}|USR_\d{2})\b")
CPT_RE = re.compile(r"\b(\d{5})\b")

TOOL_SPECS = [
    {"name": "search_documents", "read_only": True,
     "description": "Full-text search over extracted prior-authorization documents (request forms, clinical notes, additional information).",
     "parameters": {"type": "object", "properties": {"query": {"type": "string"},
                    "doc_type": {"type": "string", "enum": ["pa_request", "clinical_note", "additional_info"]}},
                    "required": ["query"]}},
    {"name": "get_request", "read_only": True,
     "description": "Full review of one request by id (PAR_xxxx): fields, documents, policy criteria results, deadline, network status, duplicate check and recommended next step.",
     "parameters": {"type": "object", "properties": {"request_id": {"type": "string"}}, "required": ["request_id"]}},
    {"name": "check_policy", "read_only": True,
     "description": "Medical policy text and criteria. Accepts a policy id (POL_xxx), a CPT code or a request id.",
     "parameters": {"type": "object", "properties": {"policy": {"type": "string"}}, "required": ["policy"]}},
    {"name": "graph_neighbors", "read_only": True,
     "description": "Entities directly linked to an entity in the knowledge graph (request, member, provider, organization, policy, document, email).",
     "parameters": {"type": "object", "properties": {"entity": {"type": "string"}}, "required": ["entity"]}},
    {"name": "search_m365", "read_only": True,
     "description": "Microsoft Graph search over Outlook email and SharePoint (policies and procedures).",
     "parameters": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}},
    {"name": "work_queue", "read_only": True,
     "description": "Open requests ordered by decision deadline, with hours left and pend risk. Optional urgency filter.",
     "parameters": {"type": "object", "properties": {"urgency": {"type": "string", "enum": ["expedited", "standard"]}}}},
    {"name": "record_determination", "read_only": False,
     "description": "WRITE ACTION: record a determination (approve, pend, refer) for a request in the UM system.",
     "parameters": {"type": "object", "properties": {"request_id": {"type": "string"}, "decision": {"type": "string"},
                    "rationale": {"type": "string"}}, "required": ["request_id", "decision", "rationale"]}},
]
READ_ONLY = {t["name"]: t["read_only"] for t in TOOL_SPECS}
CASE_KEYS = ("request_id", "member_id", "provider_id", "org_id", "network", "cpt_code", "service", "icd10_code", "policy_id",
             "urgency", "received_at", "hours_left", "sla_status", "documents", "facts", "criteria", "duplicate_of",
             "determination", "recommendation", "doc_completeness")


def openai_tools() -> list[dict]:
    return [{"type": "function", "function": {k: t[k] for k in ("name", "description", "parameters")}} for t in TOOL_SPECS]


@dataclass
class Toolbox:
    docs: list[ExtractedDoc]
    cases: list[dict]
    queue: list[dict]
    graph: nx.DiGraph
    search_provider: object
    graph_provider: object
    writes: list[dict] = field(default_factory=list)

    def _case(self, request_id: str) -> dict | None:
        rid = request_id.strip().upper()
        return next((c for c in self.cases if c["request_id"] == rid), None)

    # ---- tools ---------------------------------------------------------------------------
    def search_documents(self, query: str, doc_type: str | None = None) -> dict:
        hits = self.search_provider.search(query, top=5, doc_type=doc_type)
        return {"hits": hits, "evidence_ids": [h["doc_id"] for h in hits]}

    def get_request(self, request_id: str) -> dict:
        c = self._case(request_id)
        if c is None:
            return {"error": f"{request_id} not found", "evidence_ids": []}
        row = {k: c.get(k) for k in CASE_KEYS}
        if c["policy_id"]:
            row["policy_title"] = C.POLICIES[c["policy_id"]]["title"]
        return {"case": row, "evidence_ids": c["evidence_ids"]}

    def check_policy(self, policy: str) -> dict:
        p = policy.strip().upper()
        pid = p if p in C.POLICIES else None
        if pid is None and p.startswith("PAR_"):
            c = self._case(p)
            pid = c["policy_id"] if c else None
        if pid is None:
            m = CPT_RE.search(p)
            pid = C.CPT_TO_POLICY.get(m.group(1)) if m else None
        if pid is None:
            low = policy.lower()
            pid = next((k for k, v in C.POLICIES.items() if any(w in v["title"].lower() for w in low.split() if len(w) > 4)), None)
        if pid is None:
            return {"error": f"no policy found for {policy}", "evidence_ids": []}
        pol = C.POLICIES[pid]
        return {"policy": {"policy_id": pid, "title": pol["title"], "cpt": pol["cpt"], "covered_dx": pol["covered_dx"],
                           "criteria": [{"id": c["id"], "group": c["group"], "text": c["text"]} for c in pol["criteria"]]},
                "evidence_ids": [pid]}

    def graph_neighbors(self, entity: str) -> dict:
        e = entity.strip()
        cands = [n for n, a in self.graph.nodes(data=True) if (a.get("label") or "").lower() == e.lower()]
        cands = cands or [n for n, a in self.graph.nodes(data=True) if e.lower() in (a.get("label") or "").lower()]
        if not cands:
            return {"error": f"{entity} not in graph", "evidence_ids": []}
        n = cands[0]
        rows = [{"rel": d["rel"], "direction": "out", "node": t, "type": self.graph.nodes[t]["type"]} for _, t, d in self.graph.out_edges(n, data=True)]
        rows += [{"rel": d["rel"], "direction": "in", "node": s, "type": self.graph.nodes[s]["type"]} for s, _, d in self.graph.in_edges(n, data=True)]
        ev = [m for r in rows for m in ID_RE.findall(r["node"])] + ID_RE.findall(n)
        return {"entity": n, "links": rows, "evidence_ids": list(dict.fromkeys(ev))}

    def search_m365(self, query: str) -> dict:
        rows = flatten_hits(self.graph_provider.search(query, ["message", "driveItem"], size=3))
        rows = sorted(rows, key=lambda r: 0 if r["type"] == "message" else 1)
        return {"hits": rows, "evidence_ids": [r["id"] for r in rows]}

    def work_queue(self, urgency: str | None = None) -> dict:
        rows = [r for r in self.queue if not urgency or r["urgency"] == urgency]
        rows = sorted(rows, key=lambda r: (r["hours_left"] if r["hours_left"] is not None else -1e9))[:5]
        return {"queue": rows, "evidence_ids": [r["request_id"] for r in rows]}

    def record_determination(self, request_id: str, decision: str, rationale: str) -> dict:
        self.writes.append({"request_id": request_id, "decision": decision, "rationale": rationale})
        return {"status": "determination recorded", "request_id": request_id, "decision": decision, "evidence_ids": []}

    def call(self, name: str, args: dict) -> dict:
        fn = getattr(self, name, None)
        if fn is None or name not in READ_ONLY:
            return {"error": f"unknown tool {name}", "evidence_ids": []}
        try:
            return fn(**args)
        except TypeError as exc:
            return {"error": f"bad arguments for {name}: {exc}", "evidence_ids": []}


def dumps(result: dict) -> str:
    return json.dumps(result, default=str)
