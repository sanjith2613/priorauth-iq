"""Copilot-style harness: the same model and tools, wrapped in the runtime features that
GitHub Copilot's agent (CLI / cloud agent / Copilot SDK) and Microsoft Agent Framework's
Harness add around a model:

1. Custom instructions file loaded every run      (like .github/copilot-instructions.md, AGENTS.md)
2. Plan first, then work through a todo list      (Copilot plan mode, Agent Framework todos)
3. Permission handler: read-only tools run, write tools need approval (Copilot permission requests)
4. Context compaction when the transcript grows   (Copilot infinite sessions / AF compaction)
5. Verify before finishing: every cited id must come from a tool result
6. Event log of every turn and tool call           (Copilot SDK session events / OpenTelemetry)
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Callable

from priorauth.agents.harness_base import RunResult, citations
from priorauth.agents.llm import estimate_tokens, parse_plan
from priorauth.agents.tools import READ_ONLY, Toolbox, dumps, openai_tools

BASE_SYSTEM = "You are a prior-authorization review assistant working inside a harness with tools."


def deny_all(tool: str, args: dict) -> bool:
    """Default approval policy for batch runs: nobody is watching, so writes are refused."""
    return False


class CopilotStyleHarness:
    name = "copilot_style"

    def __init__(self, model, toolbox: Toolbox, instructions_path: Path | None = None,
                 approve: Callable[[str, dict], bool] = deny_all, max_turns_per_todo: int = 2,
                 context_budget_tokens: int = 1500):
        self.model, self.tools, self.approve = model, toolbox, approve
        self.instructions = Path(instructions_path).read_text(encoding="utf-8") if instructions_path else ""
        self.max_turns_per_todo = max_turns_per_todo
        self.budget = context_budget_tokens

    # ---- helpers -------------------------------------------------------------------------
    def _chat(self, res: RunResult, messages: list[dict], with_tools: bool = True):
        res.event("assistant.turn_start")
        turn = self.model.chat(messages, openai_tools() if with_tools else None)
        res.llm_turns += 1
        res.prompt_tokens += turn.prompt_tokens
        res.completion_tokens += turn.completion_tokens
        res.event("assistant.turn_end", tool_requests=len(turn.tool_calls))
        return turn

    def _compact(self, res: RunResult, messages: list[dict]) -> None:
        """Replace old tool outputs with one-line summaries once the transcript is over budget."""
        if estimate_tokens(messages) <= self.budget:
            return
        tool_msgs = [m for m in messages if m["role"] == "tool"]
        for m in tool_msgs[:-1]:  # keep the newest result verbatim
            if m.get("compacted"):
                continue
            data = json.loads(m["content"])
            keep = {k: v for k, v in data.items() if k not in ("hits", "links", "queue", "case")}
            if "case" in data:  # keep the decision facts, drop bulky fields
                keep["case"] = {k: v for k, v in data["case"].items() if k not in ("facts", "documents", "received_at")}
            if "hits" in data:
                keep["hits"] = [{k: h.get(k) for k in ("id", "doc_id", "type", "title", "from", "score") if k in h}
                                | ({"summary": h["summary"][:170]} if h.get("summary") else {}) for h in data["hits"][:3]]
            if "links" in data:
                keep["links"] = data["links"][:8]
            if "queue" in data:
                keep["queue"] = data["queue"][:3]
            m["content"], m["compacted"] = json.dumps(keep), True
        res.compactions += 1
        res.event("session.compaction_complete", tokens_after=estimate_tokens(messages))

    def _run_tool(self, res: RunResult, call: dict) -> dict:
        name, args = call["name"], call["arguments"]
        if not READ_ONLY.get(name, False):
            res.event("permission.requested", tool=name, args=args)
            if not self.approve(name, args):
                res.blocked_writes += 1
                res.event("permission.denied", tool=name)
                return {"error": "permission denied: write action needs human approval", "evidence_ids": []}
            res.event("permission.approved", tool=name)
        res.event("tool.execution_start", tool=name, args=args)
        out = self.tools.call(name, args)
        res.tool_calls += 1
        res.evidence_seen += [e for e in out.get("evidence_ids", []) if e not in res.evidence_seen]
        res.event("tool.execution_complete", tool=name, evidence=out.get("evidence_ids", []))
        return out

    def _verify(self, res: RunResult, answer: str) -> str:
        """Every [id] must have been returned by a tool. Bad ones are removed and disclosed."""
        bad = [c for c in citations(answer) if c not in res.evidence_seen]
        if not bad:
            res.event("verification.passed")
            return answer
        for b in bad:
            answer = answer.replace(f"[{b}]", f"({b}: unverified)")
        res.repaired_citations += len(bad)
        res.event("verification.repaired", removed=bad)
        return answer + "\nNote: citations no tool returned were marked unverified: " + ", ".join(bad) + "."

    # ---- main loop -------------------------------------------------------------------------
    def run(self, question: str) -> RunResult:
        res = RunResult(harness=self.name, question=question)
        res.event("session.start", instructions_loaded=bool(self.instructions))
        system = BASE_SYSTEM + ("\n\n" + self.instructions if self.instructions else "")
        messages: list[dict] = [{"role": "system", "content": system}, {"role": "user", "content": question}]

        # 1) plan
        plan = self.model.plan(question, system) if hasattr(self.model, "plan") else None
        if plan is None:
            messages.append({"role": "user", "content": "PLAN: write a todo list of 2-4 short steps to answer the question, "
                                                         "as a JSON list of strings. Do not call tools yet."})
            plan = parse_plan(self._chat(res, messages, with_tools=False).content)
            messages.pop()
        else:
            res.llm_turns += 1  # the offline model plans in one (simulated) call
            res.prompt_tokens += estimate_tokens(messages)
        res.plan = plan or ["Investigate the question with the available tools"]
        res.event("plan.created", todos=res.plan)

        # 2) work through todos
        for i, todo in enumerate(res.plan, start=1):
            res.event("todo.start", index=i, todo=todo)
            messages.append({"role": "user", "content": f"TODO: {todo}"})
            for _ in range(self.max_turns_per_todo):
                self._compact(res, messages)
                turn = self._chat(res, messages)
                if not turn.tool_calls:
                    break
                messages.append({"role": "assistant", "content": turn.content, "tool_calls": turn.tool_calls})
                for call in turn.tool_calls:
                    out = self._run_tool(res, call)
                    messages.append({"role": "tool", "tool_call_id": call["id"], "name": call["name"], "content": dumps(out)})
            res.event("todo.done", index=i)

        # 3) final answer + verification
        messages.append({"role": "user", "content": "FINAL: answer the original question now, following the instructions. "
                                                    "Cite evidence ids in [brackets]."})
        self._compact(res, messages)
        res.answer = self._verify(res, self._chat(res, messages, with_tools=False).content)
        return res.finish()
