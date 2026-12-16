"""Azure AI Search provider, now branded Foundry IQ (same endpoints and SDK). The Free tier works.

A managed index gives BM25 full-text ranking, filters and facets over every extracted document,
and is the retrieval layer Microsoft recommends for agents. Keyword search only, so no
embedding model or paid semantic ranker is needed. `search_fields` lets the retrieval
evaluation compare raw content with content + enrichment on the same index.
"""

from __future__ import annotations

import os

from priorauth.search.local_index import FIELDS


class AzureIndex:
    name = "azure"

    def __init__(self, index_name: str | None = None, fields: tuple[str, ...] = FIELDS):
        from azure.core.credentials import AzureKeyCredential
        from azure.search.documents import SearchClient
        from azure.search.documents.indexes import SearchIndexClient

        endpoint, key = os.getenv("SEARCH_ENDPOINT", ""), os.getenv("SEARCH_KEY", "")
        if not endpoint or not key:
            raise RuntimeError("Set SEARCH_ENDPOINT and SEARCH_KEY in .env to use Azure AI Search")
        self.index_name = index_name or os.getenv("SEARCH_INDEX", "priorauth-docs")
        self.fields = fields
        cred = AzureKeyCredential(key)
        self.index_client = SearchIndexClient(endpoint, cred)
        self.client = SearchClient(endpoint, self.index_name, cred)

    def create_index(self) -> None:
        from azure.search.documents.indexes.models import (SearchableField, SearchFieldDataType, SearchIndex,
                                                           SimpleField)

        fields = [
            SimpleField(name="id", type=SearchFieldDataType.String, key=True),
            SimpleField(name="doc_id", type=SearchFieldDataType.String, filterable=True),
            SimpleField(name="doc_type", type=SearchFieldDataType.String, filterable=True, facetable=True),
            SimpleField(name="request_id", type=SearchFieldDataType.String, filterable=True),
            SimpleField(name="member_id", type=SearchFieldDataType.String, filterable=True),
            SimpleField(name="cpt_code", type=SearchFieldDataType.String, filterable=True, facetable=True),
            SimpleField(name="urgency", type=SearchFieldDataType.String, filterable=True, facetable=True),
            SearchableField(name="content", type=SearchFieldDataType.String),
            SearchableField(name="enrichment", type=SearchFieldDataType.String),
        ]
        self.index_client.create_or_update_index(SearchIndex(name=self.index_name, fields=fields))

    def upload(self, rows: list[dict]) -> int:
        self.create_index()
        results = self.client.upload_documents(documents=rows)
        return sum(1 for r in results if r.succeeded)

    def search(self, query: str, top: int = 5, doc_type: str | None = None) -> list[dict]:
        flt = f"doc_type eq '{doc_type}'" if doc_type else None
        hits = []
        for r in self.client.search(search_text=query, top=top, filter=flt, search_fields=list(self.fields)):
            row = {k: r.get(k) for k in ("id", "doc_id", "doc_type", "request_id", "member_id", "cpt_code", "urgency")}
            row["score"] = round(r.get("@search.score", 0.0), 3)
            row["snippet"] = " ".join((r.get("content") or "").split())[:200]
            hits.append(row)
        return hits
