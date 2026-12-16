"""Search provider factory: `local` BM25 or `azure` (Azure AI Search / Foundry IQ). Falls back to local."""

from __future__ import annotations

from priorauth.config import Settings
from priorauth.search.local_index import FIELDS, LocalIndex


def get_search_provider(settings: Settings, rows: list[dict] | None = None, fields: tuple[str, ...] = FIELDS):
    path = settings.processed_dir / "search_docs.json"
    if settings.search_provider == "azure":
        try:
            from priorauth.search.azure_index import AzureIndex

            return AzureIndex(fields=fields)
        except Exception as exc:  # missing keys or SDK error: stay useful offline
            print(f"Azure AI Search unavailable ({exc}); using the local index")
    return LocalIndex(rows, fields) if rows is not None else LocalIndex.from_file(path, fields)
