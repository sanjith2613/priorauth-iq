"""Pend-risk model and work-queue prioritization.

Question it answers: which open requests are most likely to stall for missing information, and
which of those are closest to their regulatory deadline? Intake staff can then call those
providers first.

- Model: logistic regression (scikit-learn) on 2,400 closed historical requests. Interpretable
  coefficients matter in utilization management, where every automated signal must be explained.
- Validation: time-based split (train on the oldest 75%, test on the newest 25%), because the
  model will always score requests that arrive after its training data.
- Metrics: ROC AUC, PR AUC (precision-recall, better for an imbalanced outcome), Brier score
  (calibration) and lift in the top 20%, each compared with a one-feature baseline.
- Queue order: requests past their deadline first, then those at risk (fewest hours left first),
  then the on-track rest ordered by priority = 0.5 * deadline pressure + 0.5 * pend risk, so
  intake can chase likely-to-stall documentation early. It only orders the queue; it never
  approves or denies anything.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

CATEGORICAL = ["org_id", "service_line", "channel", "urgency"]
NUMERIC = ["doc_completeness", "attachments", "in_network"]


def build_model() -> Pipeline:
    pre = ColumnTransformer([("cat", OneHotEncoder(handle_unknown="ignore"), CATEGORICAL),
                             ("num", StandardScaler(), NUMERIC)])
    return Pipeline([("pre", pre), ("clf", LogisticRegression(max_iter=1000, C=1.0))])


def _lift_top(y: np.ndarray, p: np.ndarray, share: float = 0.2) -> float:
    k = max(1, int(len(p) * share))
    top = np.argsort(-p)[:k]
    return round(float(y[top].mean() / y.mean()), 2)


def train_and_evaluate(history: pd.DataFrame) -> tuple[Pipeline, dict]:
    df = history.sort_values("received_date").reset_index(drop=True)
    cut = int(len(df) * 0.75)
    train, test = df.iloc[:cut], df.iloc[cut:]
    model = build_model().fit(train[CATEGORICAL + NUMERIC], train["pended"])
    p = model.predict_proba(test[CATEGORICAL + NUMERIC])[:, 1]
    y = test["pended"].to_numpy()
    base = 1 - test["doc_completeness"].to_numpy()  # baseline: "less complete = more likely to pend"
    names = model.named_steps["pre"].get_feature_names_out()
    coefs = sorted(zip(names, model.named_steps["clf"].coef_[0]), key=lambda t: -abs(t[1]))
    # ROC curve points for the dashboard
    order = np.argsort(-p)
    tps, fps = np.cumsum(y[order]), np.cumsum(1 - y[order])
    roc = {"fpr": [0.0] + (fps / max(1, fps[-1])).round(4).tolist()[::5], "tpr": [0.0] + (tps / max(1, tps[-1])).round(4).tolist()[::5]}
    metrics = {
        "train_rows": len(train), "test_rows": len(test), "test_period": f"{test['received_date'].min()} to {test['received_date'].max()}",
        "pend_rate_test": round(float(y.mean()), 3),
        "roc_auc": round(float(roc_auc_score(y, p)), 3), "pr_auc": round(float(average_precision_score(y, p)), 3),
        "brier": round(float(brier_score_loss(y, p)), 3), "lift_top20": _lift_top(y, p),
        "baseline_roc_auc": round(float(roc_auc_score(y, base)), 3), "baseline_pr_auc": round(float(average_precision_score(y, base)), 3),
        "top_coefficients": [{"feature": n.replace("cat__", "").replace("num__", ""), "coef": round(float(c), 3)} for n, c in coefs[:10]],
        "roc_curve": roc,
    }
    final = build_model().fit(df[CATEGORICAL + NUMERIC], df["pended"])  # refit on all history for scoring
    return final, metrics


def channel_of(content: str) -> str:
    t = (content or "").lower()
    if "fax" in t:
        return "fax"
    if "epa" in t or "electronic prior authorization" in t:
        return "epa_api"
    return "portal"


def score_queue(model: Pipeline, cases: list[dict], form_text: dict[str, str]) -> list[dict]:
    rows = []
    for c in cases:
        rows.append({"request_id": c["request_id"], "org_id": c["org_id"] or "unknown", "service_line": c["service_line"],
                     "channel": channel_of(form_text.get(c["request_id"], "")), "urgency": c["urgency"],
                     "doc_completeness": c["doc_completeness"], "attachments": len(c["documents"]) - 1,
                     "in_network": int(c["network"] == "in network")})
    X = pd.DataFrame(rows)
    risk = model.predict_proba(X[CATEGORICAL + NUMERIC])[:, 1]
    out = []
    for c, r, pr in zip(cases, rows, risk):
        left = c["hours_left"]
        pressure = 1.0 if left is None or left <= 0 else max(0.0, 1 - left / c["deadline_hours"])
        out.append({"request_id": c["request_id"], "urgency": c["urgency"], "service_line": c["service_line"],
                    "org_id": r["org_id"], "channel": r["channel"], "doc_completeness": c["doc_completeness"],
                    "hours_left": left, "sla_status": c["sla_status"], "pend_risk": round(float(pr), 3),
                    "deadline_pressure": round(pressure, 3), "priority": round(0.5 * pressure + 0.5 * float(pr), 3),
                    "determination": c["determination"], "recommendation": c["recommendation"]})
    tier = {"breached": 0, "at risk": 1, "unknown": 1, "on track": 2}
    def key(r: dict) -> tuple:
        t = tier[r["sla_status"]]
        return (t, (r["hours_left"] if r["hours_left"] is not None else -1e9) if t < 2 else -r["priority"])

    return sorted(out, key=key)


def org_summary(cases: list[dict]) -> list[dict]:
    """Per-organization operational view: volume, pend rate, physician-referral rate, out-of-network share."""
    df = pd.DataFrame(cases)
    df["org_id"] = df["org_id"].fillna("unresolved")
    g = df.groupby("org_id")
    out = pd.DataFrame({
        "requests": g.size(),
        "pend_rate": g["determination"].apply(lambda s: (s == "missing_information").mean()).round(2),
        "physician_referral_rate": g["determination"].apply(lambda s: s.isin(["does_not_meet", "dx_not_covered"]).mean()).round(2),
        "approvable_rate": g["determination"].apply(lambda s: (s == "meets_criteria").mean()).round(2),
        "avg_doc_completeness": g["doc_completeness"].mean().round(2),
        "network": g["network"].first(),
    }).reset_index()
    return out.to_dict(orient="records")


def criteria_summary(cases: list[dict]) -> list[dict]:
    rows: dict[str, dict] = {}
    for c in cases:
        for cr in c["criteria"]:
            r = rows.setdefault(cr["criterion"], {"criterion": cr["criterion"], "text": cr["text"], "met": 0, "not_met": 0, "not_documented": 0})
            r[cr["status"]] += 1
    return sorted(rows.values(), key=lambda r: r["criterion"])
