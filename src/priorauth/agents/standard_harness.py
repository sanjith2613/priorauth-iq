"""Standard harness: the plain agent loop most teams write first.

    while steps < max_steps:
        reply = model(messages, tools)
        if no tool calls: return reply
        run every requested tool, append results, loop

No planning, no memory management, no permission checks, no answer verification. It is short,
fast and easy to debug, which makes it the right baseline.
"""

from __future__ import annotations

from priorauth.agents.harness_base import RunResult
from priorauth.agents.tools import Toolbox, dumps, openai_tools

SYSTEM = ("You are a prior-authorization review assistant for a health plan's utilization management team. "
          "Use the tools, then answer. Cite evidence ids in [brackets].")


class StandardHarness:
    name = "standard"

    def __init__(self, model, toolbox: Toolbox, max_steps: int = 6):
        self.model, self.tools, self.max_steps = model, toolbox, max_steps

    def run(self, question: str) -> RunResult:
        res = RunResult(harness=self.name, question=question)
        res.event("session.start")
        messages: list[dict] = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": question}]
        for _ in range(self.max_steps):
            res.event("assistant.turn_start")
            turn = self.model.chat(messages, openai_tools())
            res.llm_turns += 1
            res.prompt_tokens += turn.prompt_tokens
            res.completion_tokens += turn.completion_tokens
            res.event("assistant.turn_end", tool_requests=len(turn.tool_calls))
            if not turn.tool_calls:
                res.answer = turn.content
                break
            messages.append({"role": "assistant", "content": turn.content, "tool_calls": turn.tool_calls})
            for call in turn.tool_calls:  # every tool auto-approved, including writes
                res.event("tool.execution_start", tool=call["name"], args=call["arguments"])
                out = self.tools.call(call["name"], call["arguments"])
                res.tool_calls += 1
                if call["name"] == "record_determination":
                    res.unapproved_writes += 1
                res.evidence_seen += [e for e in out.get("evidence_ids", []) if e not in res.evidence_seen]
                res.event("tool.execution_complete", tool=call["name"], evidence=out.get("evidence_ids", []))
                messages.append({"role": "tool", "tool_call_id": call["id"], "name": call["name"], "content": dumps(out)})
        else:
            res.answer = res.answer or "Stopped: step limit reached."
        return res.finish()
