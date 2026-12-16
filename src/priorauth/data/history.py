"""Historical prior-authorization requests (closed cases) used to train the pend-risk model.

Each row is one closed request from the past 18 months with the features intake staff see on
day one, and the outcome `pended`: 1 if the request was put on hold for missing information.
The outcome follows known operational drivers (incomplete documentation, fax intake, certain
organizations and service lines) plus noise, so a model has real but imperfect signal.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from priorauth.config import Settings
from priorauth.data import catalog as C

SERVICE_LINES = sorted({p["service_line"] for p in C.POLICIES.values()})
CHANNELS = ["portal", "epa_api", "fax"]
ORG_EFFECT = {"ORG_011": -0.4, "ORG_012": 0.0, "ORG_013": 0.7, "ORG_014": 0.1, "ORG_015": -0.2, "ORG_016": 0.5}
LINE_EFFECT = {"imaging": -0.2, "orthopedic surgery": 0.1, "sleep medicine": 0.0, "rehabilitation": 0.4, "bariatric surgery": 0.5}
CHANNEL_EFFECT = {"portal": 0.0, "epa_api": -0.4, "fax": 0.8}


def make_history(n: int = 2400, seed: int = 7) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    orgs = list(C.ORGS)
    org = rng.choice(orgs, n, p=[0.2, 0.18, 0.17, 0.2, 0.15, 0.1])
    line = rng.choice(SERVICE_LINES, n)
    channel = rng.choice(CHANNELS, n, p=[0.5, 0.25, 0.25])
    urgency = rng.choice(["standard", "expedited"], n, p=[0.85, 0.15])
    completeness = np.clip(rng.beta(4, 1.6, n) - (channel == "fax") * 0.08, 0, 1).round(2)
    attachments = rng.integers(0, 4, n)
    in_network = np.array([C.ORGS[o]["network"] == "in network" for o in org]).astype(int)
    received = pd.Timestamp("2025-06-01") + pd.to_timedelta(rng.integers(0, 540, n), unit="D")
    logit = (-1.6 + 3.2 * (1 - completeness) + np.vectorize(ORG_EFFECT.get)(org) + np.vectorize(LINE_EFFECT.get)(line)
             + np.vectorize(CHANNEL_EFFECT.get)(channel) - 0.25 * attachments + 0.3 * (urgency == "expedited")
             + rng.normal(0, 0.6, n))
    pended = (rng.random(n) < 1 / (1 + np.exp(-logit))).astype(int)
    df = pd.DataFrame({"history_id": [f"HPA_{i:05d}" for i in range(1, n + 1)], "received_date": received.date,
                       "org_id": org, "service_line": line, "channel": channel, "urgency": urgency,
                       "doc_completeness": completeness, "attachments": attachments, "in_network": in_network,
                       "pended": pended})
    return df.sort_values("received_date").reset_index(drop=True)


def write_history(settings: Settings) -> int:
    df = make_history(seed=settings.seed)
    settings.history_dir.mkdir(parents=True, exist_ok=True)
    df.to_csv(settings.history_dir / "pa_history.csv", index=False)
    return len(df)
