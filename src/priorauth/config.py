"""Single source of truth for paths and provider switches.

Every module reads settings from here, so moving from offline mode to real Azure is a .env
change, never a code change. Secrets come only from environment variables or .env.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]

try:  # python-dotenv is optional at import time so tests never depend on a .env file
    from dotenv import load_dotenv

    load_dotenv(PROJECT_ROOT / ".env", override=False)
except ImportError:  # pragma: no cover
    pass


def _env(name: str, default: str = "") -> str:
    return (os.getenv(name) or default).strip()


@dataclass
class Settings:
    """Paths + provider choices. `Settings.offline()` forces the keyless mode used by tests and CI."""

    root: Path = PROJECT_ROOT
    seed: int = 7

    extract_provider: str = field(default_factory=lambda: _env("EXTRACT_PROVIDER", "local"))
    search_provider: str = field(default_factory=lambda: _env("SEARCH_PROVIDER", "local"))
    graph_provider: str = field(default_factory=lambda: _env("GRAPH_PROVIDER", "mock"))
    llm_provider: str = field(default_factory=lambda: _env("LLM_PROVIDER", "offline"))

    @classmethod
    def offline(cls, root: Path | None = None) -> "Settings":
        s = cls(extract_provider="local", search_provider="local", graph_provider="mock", llm_provider="offline")
        if root is not None:
            s.root = Path(root)
        return s

    # ---- folders -------------------------------------------------------------------------
    @property
    def docs_dir(self) -> Path:
        return self.root / "data" / "sample_docs"

    @property
    def m365_dir(self) -> Path:
        return self.root / "data" / "m365_mock"

    @property
    def history_dir(self) -> Path:
        return self.root / "data" / "history"

    @property
    def processed_dir(self) -> Path:
        return self.root / "data" / "processed"

    @property
    def reports_dir(self) -> Path:
        return self.root / "reports"

    @property
    def config_dir(self) -> Path:
        return PROJECT_ROOT / "config"

    def make_dirs(self) -> None:
        for p in (self.docs_dir, self.m365_dir, self.history_dir, self.processed_dir, self.reports_dir):
            p.mkdir(parents=True, exist_ok=True)

    def describe(self) -> dict:
        return {
            "extract_provider": self.extract_provider,
            "search_provider": self.search_provider,
            "graph_provider": self.graph_provider,
            "llm_provider": self.llm_provider,
        }
