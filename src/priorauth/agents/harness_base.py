"""Shared pieces for both harnesses: run record, event log and citation parsing.

Event names copy the GitHub Copilot SDK event stream (assistant.turn_start, tool.execution_start,
session.idle...) so traces from our harnesses and the real Copilot SDK read the same way.
"""

from __future__ import annotations

import re
import time
from dataclasses import asdict, dataclass, field

CITE_RE = re.compile(r"\[([A-Z][A-Z0-9_\-, ]+)\]")


def citations(text: str) -> list[str]:
    out: list[str] = []
    for grp in CITE_RE.findall(text or ""):
        out += [c.strip() for c in grp.split(",") if c.strip()]
    return list(dict.fromkeys(out))


@dataclass
class RunResult:
    harness: str
    question: str
    answer: str = ""
    llm_turns: int = 0
    tool_calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    unapproved_writes: int = 0
    blocked_writes: int = 0
    compactions: int = 0
    repaired_citations: int = 0
    evidence_seen: list[str] = field(default_factory=list)
    cited: list[str] = field(default_factory=list)
    plan: list[str] = field(default_factory=list)
    events: list[dict] = field(default_factory=list)
    latency_ms: float = 0.0
    _t0: float = field(default_factory=time.perf_counter, repr=False)

    def event(self, kind: str, **data) -> None:
        self.events.append({"t_ms": round((time.perf_counter() - self._t0) * 1000, 1), "type": kind, **data})

    @property
    def invalid_citations(self) -> list[str]:
        return [c for c in self.cited if c not in self.evidence_seen]

    def finish(self) -> "RunResult":
        self.cited = citations(self.answer)
        self.latency_ms = round((time.perf_counter() - self._t0) * 1000, 1)
        self.event("session.idle")
        return self

    def to_dict(self) -> dict:
        d = asdict(self)
        d.pop("_t0", None)
        d["invalid_citations"] = self.invalid_citations
        return d
