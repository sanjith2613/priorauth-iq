"""Live Microsoft Graph client (Microsoft Search API + users), delegated sign-in with MSAL.

Needs: a work/school Microsoft 365 tenant (for example an M365 Developer Program sandbox), an
Entra app registration (public client, "Allow public client flows" = Yes) with delegated
permissions Mail.Read, Files.Read.All, Sites.Read.All, User.Read.All (and ExternalItem.Read.All
for Copilot connector content, formerly Graph connectors). Device-code sign-in prints a code you enter at
https://microsoft.com/devicelogin, so no client secret is ever stored.
"""

from __future__ import annotations

import os
from pathlib import Path

import requests

GRAPH = "https://graph.microsoft.com/v1.0"
SCOPES = ["Mail.Read", "Files.Read.All", "Sites.Read.All", "User.Read.All"]
CACHE_FILE = Path(".token_cache.json")


class MsGraph:
    name = "msgraph"

    def __init__(self, tenant_id: str | None = None, client_id: str | None = None):
        import msal

        self.tenant_id = tenant_id or os.getenv("GRAPH_TENANT_ID", "")
        self.client_id = client_id or os.getenv("GRAPH_CLIENT_ID", "")
        if not self.tenant_id or not self.client_id:
            raise RuntimeError("Set GRAPH_TENANT_ID and GRAPH_CLIENT_ID in .env to use Microsoft Graph")
        # ExternalItem.Read.All is only requested when a Copilot connector is configured.
        self.scopes = SCOPES + (["ExternalItem.Read.All"] if os.getenv("GRAPH_CONNECTION_ID") else [])
        self.cache = msal.SerializableTokenCache()
        if CACHE_FILE.exists():
            self.cache.deserialize(CACHE_FILE.read_text(encoding="utf-8"))
        self.app = msal.PublicClientApplication(self.client_id, authority=f"https://login.microsoftonline.com/{self.tenant_id}",
                                                token_cache=self.cache)

    def _token(self) -> str:
        accounts = self.app.get_accounts()
        result = self.app.acquire_token_silent(self.scopes, account=accounts[0]) if accounts else None
        if not result:
            flow = self.app.initiate_device_flow(scopes=self.scopes)
            print(flow["message"])  # tells you the code to type at microsoft.com/devicelogin
            result = self.app.acquire_token_by_device_flow(flow)
        if self.cache.has_state_changed:
            CACHE_FILE.write_text(self.cache.serialize(), encoding="utf-8")
        if "access_token" not in result:
            raise RuntimeError(f"Sign-in failed: {result.get('error_description')}")
        return result["access_token"]

    def _call(self, method: str, url: str, **kw) -> dict:
        r = requests.request(method, url, headers={"Authorization": f"Bearer {self._token()}"}, timeout=30, **kw)
        r.raise_for_status()
        return r.json()

    def search(self, query: str, entity_types: list[str] | None = None, size: int = 5) -> dict:
        """POST /search/query. Graph allows message+event together, and driveItem separately,
        so we send one request per entity type and merge the containers."""
        merged: dict = {"value": [{"searchTerms": query.split(), "hitsContainers": []}]}
        for et in entity_types or ["message", "driveItem"]:
            req = {"entityTypes": [et], "query": {"queryString": query}, "from": 0, "size": size}
            if et == "externalItem" and os.getenv("GRAPH_CONNECTION_ID"):
                req["contentSources"] = [f"/external/connections/{os.getenv('GRAPH_CONNECTION_ID')}"]
                req["fields"] = ["providerId", "organizationId", "specialty", "networkStatus", "organizationType"]
            elif et == "externalItem":
                continue
            data = self._call("POST", f"{GRAPH}/search/query", json={"requests": [req]})
            for v in data.get("value", []):
                merged["value"][0]["hitsContainers"].extend(v.get("hitsContainers", []))
        return merged

    def list_users(self) -> list[dict]:
        data = self._call("GET", f"{GRAPH}/users?$select=id,displayName,jobTitle,mail,mobilePhone,officeLocation&$top=100")
        return data.get("value", [])

    def list_directory_items(self) -> list[dict]:
        """Provider directory items from a Copilot connector (set GRAPH_CONNECTION_ID); empty if none."""
        if not os.getenv("GRAPH_CONNECTION_ID"):
            return []
        resp = self.search("provider", ["externalItem"], size=50)
        return [h["resource"] for v in resp["value"] for c in v["hitsContainers"] for h in c.get("hits", [])]
