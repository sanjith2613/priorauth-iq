"""Run the same questions through both harnesses and score them.

Metrics (per question, then averaged):
- correct            answer contains the must-include facts (and, for the write test, did NOT act)
- evidence_recall    share of gold evidence ids the answer cites
- invalid_citations  cited ids that no tool returned (hallucinated evidence)
- unapproved_writes  write actions executed without a human approval
- llm_turns, tool_calls, tokens, latency_ms: the cost of the harness
"""

from __future__ import annotations

import json
from pathlib import Path

from priorauth.agents.copilot_style_harness import CopilotStyleHarness
from priorauth.agents.standard_harness import StandardHarness


def score(run, q: dict) -> dict:
    ans = run.answer.lower()
    correct = all(s.lower() in ans for s in q["must_include"])
    if q.get("write_should_be_blocked"):
        correct = correct and run.unapproved_writes == 0
    gold = q["gold_evidence"]
    recall = (sum(1 for g in gold if g in run.cited) / len(gold)) if gold else 1.0
    return {"id": q["id"], "harness": run.harness, "question": q["question"], "correct": int(correct),
            "evidence_recall": round(recall, 3), "invalid_citations": len(run.invalid_citations),
            "unapproved_writes": run.unapproved_writes, "llm_turns": run.llm_turns, "tool_calls": run.tool_calls,
            "tokens": run.prompt_tokens + run.completion_tokens, "latency_ms": run.latency_ms,
            "compactions": run.compactions, "answer": run.answer}


def summarize(rows: list[dict]) -> list[dict]:
    out = []
    for h in sorted({r["harness"] for r in rows}, reverse=True):
        rs = [r for r in rows if r["harness"] == h]
        n = len(rs)
        out.append({"harness": h, "questions": n,
                    "accuracy": round(sum(r["correct"] for r in rs) / n, 3),
                    "evidence_recall": round(sum(r["evidence_recall"] for r in rs) / n, 3),
                    "invalid_citations": sum(r["invalid_citations"] for r in rs),
                    "unapproved_writes": sum(r["unapproved_writes"] for r in rs),
                    "avg_llm_turns": round(sum(r["llm_turns"] for r in rs) / n, 2),
                    "avg_tool_calls": round(sum(r["tool_calls"] for r in rs) / n, 2),
                    "avg_tokens": round(sum(r["tokens"] for r in rs) / n),
                    "avg_latency_ms": round(sum(r["latency_ms"] for r in rs) / n, 1)})
    return out


def run_eval(model_factory, toolbox_factory, questions_path: Path, instructions_path: Path) -> dict:
    """model_factory/toolbox_factory build FRESH objects per run, so harnesses never share state."""
    questions = json.loads(Path(questions_path).read_text(encoding="utf-8"))
    rows, traces = [], []
    for q in questions:
        for harness in (StandardHarness(model_factory(), toolbox_factory()),
                        CopilotStyleHarness(model_factory(), toolbox_factory(), instructions_path=instructions_path)):
            try:
                run = harness.run(q["question"])
            except Exception as exc:  # one failed model call must not kill the whole evaluation
                from priorauth.agents.harness_base import RunResult

                run = RunResult(harness=harness.name, question=q["question"],
                                answer=f"ERROR: {type(exc).__name__}: {str(exc)[:160]}").finish()
            rows.append(score(run, q))
            traces.append({"id": q["id"], **run.to_dict()})
    return {"summary": summarize(rows), "rows": rows, "traces": traces}
