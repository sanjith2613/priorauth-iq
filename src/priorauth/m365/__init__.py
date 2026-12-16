"""Microsoft Graph provider factory: `mock` (offline) or `msgraph` (live work or school tenant)."""

from __future__ import annotations

from priorauth.config import Settings


def get_graph_provider(settings: Settings):
    if settings.graph_provider == "msgraph":
        from priorauth.m365.msgraph_client import MsGraph

        return MsGraph()
    from priorauth.m365.mock_graph import MockGraph

    return MockGraph(settings.m365_dir)
