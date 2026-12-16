"""Prior-authorization knowledge graph: requests, members, providers, organizations, services,
diagnoses, medical policies, criteria, documents, emails and health-plan staff.

Why a graph: a reviewer's questions cross systems. "Has this member asked for the same MRI
before?", "Which policy criteria does this request fail, and which document proves it?", "Did
the provider email us about the missing records?" Each answer is a short walk from the request
node, and the same graph powers the duplicate check, provider analytics and the agent's tools.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import networkx as nx

from priorauth.data import catalog as C
from priorauth.extraction.schema import ExtractedDoc

ID_IN_TEXT = re.compile(r"\b(?:PAR|CLN|ADD)_\d{4}\b|\bMBR_\d{5}\b|\bPOL_\d{3}\b|\bORG_\d{3}\b|\bPRV_\d{4}\b")
CRITERION_REL = {"met": "MEETS", "not_met": "FAILS", "not_documented": "NOT_DOCUMENTED"}


def build_graph(docs: list[ExtractedDoc], cases: list[dict], users: list[dict], directory: list[dict],
                messages: list[dict]) -> nx.DiGraph:
    g = nx.DiGraph()

    def add(node: str, ntype: str, label: str, **attrs) -> str:
        if node not in g:
            g.add_node(node, type=ntype, label=label, **attrs)
        else:
            g.nodes[node].update({k: v for k, v in attrs.items() if v is not None})
        return node

    # medical policies and their criteria (the "rules" layer of the graph)
    for pid, p in C.POLICIES.items():
        pn = add(f"policy:{pid}", "Policy", pid, title=p["title"], service_line=p["service_line"])
        g.add_edge(add(f"cpt:{p['cpt']}", "Service", p["cpt"], description=C.CPT[p["cpt"]]), pn, rel="GOVERNED_BY")
        for dx in p["covered_dx"]:
            g.add_edge(pn, add(f"dx:{dx}", "Diagnosis", dx, description=C.ICD10.get(dx, "")), rel="COVERS_DX")
        for cr in p["criteria"]:
            g.add_edge(pn, add(f"criterion:{cr['id']}", "Criterion", cr["id"], text=cr["text"]), rel="HAS_CRITERION")

    # provider directory (Copilot connector items) -> providers and organizations
    for item in directory:
        pr = item.get("properties", {})
        pv = add(f"provider:{pr['providerId']}", "Provider", pr["providerId"], specialty=pr.get("specialty"))
        g.add_edge(pv, add(f"org:{pr['organizationId']}", "Organization", pr["organizationId"],
                           network=pr.get("networkStatus"), org_type=pr.get("organizationType")), rel="PRACTICES_AT")

    # documents
    for d in docs:
        add(f"doc:{d.doc_id}", "Document", d.doc_id, doc_type=d.doc_type, confidence=d.confidence, needs_review=d.needs_review)

    # requests and everything they touch
    for c in cases:
        r = add(f"request:{c['request_id']}", "Request", c["request_id"], determination=c["determination"],
                urgency=c["urgency"], sla_status=c["sla_status"], received_at=c["received_at"])
        if c["member_id"]:
            g.add_edge(r, add(f"member:{c['member_id']}", "Member", c["member_id"]), rel="FOR_MEMBER")
        if c["provider_id"]:
            g.add_edge(r, add(f"provider:{c['provider_id']}", "Provider", c["provider_id"]), rel="REQUESTED_BY")
        if c["org_id"] and c["provider_id"] and not g.has_edge(f"provider:{c['provider_id']}", f"org:{c['org_id']}"):
            g.add_edge(f"provider:{c['provider_id']}", add(f"org:{c['org_id']}", "Organization", c["org_id"]), rel="PRACTICES_AT")
        if c["cpt_code"]:
            g.add_edge(r, add(f"cpt:{c['cpt_code']}", "Service", c["cpt_code"]), rel="FOR_SERVICE")
        if c["icd10_code"]:
            g.add_edge(r, add(f"dx:{c['icd10_code']}", "Diagnosis", c["icd10_code"], description=C.ICD10.get(c["icd10_code"], "")),
                       rel="HAS_DIAGNOSIS")
        for doc_id in c["documents"]:
            g.add_edge(r, f"doc:{doc_id}", rel="SUPPORTED_BY")
        for cr in c["criteria"]:
            g.add_edge(r, f"criterion:{cr['criterion']}", rel=CRITERION_REL[cr["status"]], evidence=",".join(cr["evidence"]))
        if c["duplicate_of"]:
            g.add_edge(r, f"request:{c['duplicate_of']}", rel="DUPLICATE_OF")

    # Microsoft 365: staff and the emails that mention requests, documents, policies or organizations
    by_mail = {}
    for u in users:
        by_mail[(u.get("mail") or "").lower()] = add(f"user:{u['id']}", "Staff", u["id"], title=u.get("jobTitle"))
    for m in messages:
        e = add(f"email:{m['id']}", "Email", m["id"], subject=m["subject"], date=m["receivedDateTime"])
        sender = m["from"]["emailAddress"]["address"].lower()
        if sender in by_mail:
            g.add_edge(by_mail[sender], e, rel="SENT")
        text = f"{m['subject']} {m['bodyPreview']} {' '.join(m.get('attachments', []))}"
        for ref in sorted(set(ID_IN_TEXT.findall(text))):
            prefix = {"PAR": "request", "CLN": "doc", "ADD": "doc", "MBR": "member", "POL": "policy", "ORG": "org",
                      "PRV": "provider"}[ref[:3]]
            if f"{prefix}:{ref}" in g:
                g.add_edge(e, f"{prefix}:{ref}", rel="MENTIONS")
    return g


def save_graph(g: nx.DiGraph, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(nx.node_link_data(g, edges="edges"), indent=1, default=str), encoding="utf-8")


def load_graph(path: Path) -> nx.DiGraph:
    return nx.node_link_graph(json.loads(path.read_text(encoding="utf-8")), edges="edges")


def neighborhood(g: nx.DiGraph, node: str, hops: int = 2, skip_types: tuple[str, ...] = ("Criterion",)) -> nx.DiGraph:
    """Nodes within `hops` of `node`. Policy hubs are not expanded so one request does not pull in all 30."""
    und = g.to_undirected(as_view=True)
    keep, frontier = {node}, {node}
    for _ in range(hops):
        nxt = set()
        for n in frontier:
            if n != node and g.nodes[n]["type"] in ("Policy", "Service", "Organization", "Diagnosis"):
                continue
            nxt |= set(und.neighbors(n))
        nxt = {n for n in nxt if g.nodes[n]["type"] not in skip_types or g.has_edge(node, n)}
        frontier = nxt - keep
        keep |= nxt
    return g.subgraph(keep).copy()


def graph_stats(g: nx.DiGraph) -> dict:
    types: dict[str, int] = {}
    for _, a in g.nodes(data=True):
        types[a.get("type", "?")] = types.get(a.get("type", "?"), 0) + 1
    return {"nodes": g.number_of_nodes(), "edges": g.number_of_edges(), "node_types": dict(sorted(types.items()))}
