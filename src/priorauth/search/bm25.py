"""A 40-line BM25 ranker (the classic keyword-relevance formula behind most search engines).

Why write it: it keeps offline mode dependency-free, and it is the same ranking family Azure AI
Search uses for its keyword (full-text) queries, so offline and cloud results behave alike.
"""

from __future__ import annotations

import math
import re
from collections import Counter

TOKEN = re.compile(r"[a-z0-9][a-z0-9_\-\.@]*[a-z0-9]|[a-z0-9]")
STOP = {"the", "a", "an", "of", "to", "and", "or", "for", "in", "on", "is", "are", "was", "be", "by", "with",
        "what", "which", "who", "any", "this", "that", "from", "at", "as", "it", "its", "do", "does", "did"}


def tokenize(text: str) -> list[str]:
    toks = [t for t in TOKEN.findall(text.lower()) if t not in STOP]
    out: list[str] = []
    for t in toks:  # also index the parts of ids like PAR_0004 so "0004" matches
        out.append(t)
        if "-" in t or "." in t or "@" in t or "_" in t:
            out.extend(p for p in re.split(r"[-\.@_]", t) if p and p not in STOP)
    return out


class BM25:
    def __init__(self, docs: list[str], k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self.toks = [tokenize(d) for d in docs]
        self.tf = [Counter(t) for t in self.toks]
        self.avgdl = (sum(len(t) for t in self.toks) / len(self.toks)) if self.toks else 0.0
        df: Counter = Counter()
        for t in self.toks:
            df.update(set(t))
        n = len(self.toks)
        self.idf = {w: math.log(1 + (n - f + 0.5) / (f + 0.5)) for w, f in df.items()}

    def scores(self, query: str) -> list[float]:
        q = tokenize(query)
        res = []
        for tf, toks in zip(self.tf, self.toks):
            s, dl = 0.0, len(toks)
            for w in q:
                if w in tf:
                    f = tf[w]
                    s += self.idf[w] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * dl / (self.avgdl or 1)))
            res.append(s)
        return res

    def top(self, query: str, k: int = 5) -> list[tuple[int, float]]:
        sc = self.scores(query)
        order = sorted(range(len(sc)), key=lambda i: -sc[i])
        return [(i, round(sc[i], 3)) for i in order[:k] if sc[i] > 0]
