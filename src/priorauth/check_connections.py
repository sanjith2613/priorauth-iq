"""Check every cloud connection you configured in .env, one line each.

    python -m priorauth.check_connections

Skips anything without keys, so it is safe to run at any time. Uses at most 1 page of
Document Intelligence / Content Understanding and 1 model call.
"""

from __future__ import annotations

import os

from priorauth.config import Settings


def _check(name: str, needed: list[str], fn) -> tuple[str, str]:
    missing = [k for k in needed if not os.getenv(k)]
    if missing:
        return name, f"skipped (set {', '.join(missing)})"
    try:
        return name, f"OK - {fn()}"
    except Exception as exc:  # show the real error so it can be pasted to Claude
        return name, f"FAILED - {type(exc).__name__}: {str(exc)[:200]}"


def main() -> None:
    s = Settings()
    sample = s.docs_dir / "PAR_0001.pdf"
    note = s.docs_dir / "CLN_0007.pdf"
    if not sample.exists():
        from priorauth.data.generate_documents import generate

        generate(s)

    def di():
        from priorauth.extraction import docintel_extractor
        d = docintel_extractor.extract(sample, throttle_sec=0)
        return f"read {d.request_id}, CPT {d.cpt_code}, member {d.member_id}"

    def cu():
        from priorauth.extraction import cu_extractor
        d = cu_extractor.extract(note)
        return f"type {d.doc_type}, facts {d.facts}"

    def search():
        from priorauth.search.azure_index import AzureIndex
        idx = AzureIndex()
        idx.create_index()
        return f"index '{idx.index_name}' ready"

    def graph():
        from priorauth.m365.mock_graph import flatten_hits
        from priorauth.m365.msgraph_client import MsGraph
        return f"{len(flatten_hits(MsGraph().search('authorization', ['message'], size=3)))} email hits for 'authorization'"

    def llm():
        from priorauth.agents.llm import OpenAICompatibleModel
        m = OpenAICompatibleModel()
        return f"{m.model} replied: {m.chat([{'role': 'user', 'content': 'Reply with the word OK.'}]).content.strip()[:40]}"

    rows = [
        _check("Document Intelligence", ["DOCINTEL_ENDPOINT", "DOCINTEL_KEY"], di),
        _check("Content Understanding", ["CONTENTUNDERSTANDING_ENDPOINT", "CONTENTUNDERSTANDING_KEY"], cu),
        _check("Azure AI Search (Foundry IQ)", ["SEARCH_ENDPOINT", "SEARCH_KEY"], search),
        _check("Microsoft Graph", ["GRAPH_TENANT_ID", "GRAPH_CLIENT_ID"], graph),
        _check("LLM (OpenAI-compatible)", ["LLM_BASE_URL", "LLM_API_KEY"], llm),
    ]
    print(f"Active providers: {s.describe()}")
    for name, status in rows:
        print(f"{name:<29} {status}")


if __name__ == "__main__":
    main()
