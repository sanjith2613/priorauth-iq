"""Offline stand-in for Microsoft Graph: same JSON shapes, local data.

Why: the Microsoft Search API (POST /search/query) needs a work or school Microsoft 365 tenant.
This mock returns responses shaped exactly like Graph (value -> hitsContainers -> hits ->
resource), so the agent code is identical in mock and live mode.
"""

from __future__ import annotations

import json
from pathlib import Path

from priorauth.search.bm25 import BM25

ENTITY_FILES = {"message": "messages", "driveItem": "driveItems", "externalItem": "externalItems"}


class MockGraph:
    name = "mock"

    def __init__(self, m365_dir: Path):
        self.dir = Path(m365_dir)
        self.data = {k: json.loads((self.dir / f"{v}.json").read_text(encoding="utf-8")) for k, v in ENTITY_FILES.items()}
        self.users = json.loads((self.dir / "users.json").read_text(encoding="utf-8"))

    @staticmethod
    def _text(entity: str, r: dict) -> str:
        if entity == "message":
            return f"{r['subject']} {r['bodyPreview']} {r['from']['emailAddress']['address']}"
        if entity == "driveItem":
            return f"{r['name']} {r['content']}"
        return f"{r['content']['value']} {json.dumps(r['properties'])}"

    def search(self, query: str, entity_types: list[str] | None = None, size: int = 5) -> dict:
        entity_types = entity_types or ["message", "driveItem"]
        containers = []
        for et in entity_types:
            rows = self.data.get(et, [])
            ranker = BM25([self._text(et, r) for r in rows])
            hits = []
            for rank, (i, score) in enumerate(ranker.top(query, size), start=1):
                r = rows[i]
                summary = (r.get("bodyPreview") or r.get("content") or "")
                summary = summary if isinstance(summary, str) else summary.get("value", "")
                hits.append({"hitId": r["id"], "rank": rank, "score": score, "summary": summary[:220],
                             "resource": {"@odata.type": f"#microsoft.graph.{et}", **r}})
            containers.append({"hits": hits, "total": len(hits), "moreResultsAvailable": False})
        return {"value": [{"searchTerms": query.split(), "hitsContainers": containers}]}

    def list_users(self) -> list[dict]:
        return self.users

    def list_directory_items(self) -> list[dict]:
        """Provider directory records pushed into Microsoft Search by a Copilot connector."""
        return self.data["externalItem"]


def flatten_hits(resp: dict) -> list[dict]:
    """Graph search response -> simple rows the agent and dashboard can show."""
    rows = []
    for v in resp.get("value", []):
        for c in v.get("hitsContainers", []):
            for h in c.get("hits", []):
                r = h.get("resource", {})
                kind = r.get("@odata.type", "").split(".")[-1]
                title = r.get("subject") or r.get("name") or r.get("properties", {}).get("name") or h.get("hitId")
                sender = r.get("from", {}).get("emailAddress", {}).get("address", "")
                rows.append({"id": h.get("hitId"), "type": kind, "title": title, "from": sender,
                             "date": r.get("receivedDateTime", ""), "summary": h.get("summary", ""), "score": h.get("score"),
                             "url": r.get("webUrl", "")})
    return rows
