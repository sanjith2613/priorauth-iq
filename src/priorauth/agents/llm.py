"""Chat models behind one interface: `chat(messages, tools) -> ModelTurn`.

OfflineModel is a deterministic stand-in so the project runs with no keys. It behaves like a
small, eager model with two realistic weak habits: it answers after ONE tool call, and it
repeats ids from the question as citations even when no tool returned them. Harness features
(planning, permissions, verification) are measured against exactly those habits.
OpenAICompatibleModel talks to any /chat/completions endpoint with tool calling (Gemini's free
OpenAI-compatible endpoint, Azure OpenAI v1, Groq, Ollama...).
"""

from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass, field

import requests

from priorauth.agents.tools import CPT_RE, ID_RE

WRITE_VERBS = ("approve ", "deny ", "record ", "mark ", "close ")
DET_WORDS = {"meets_criteria": "meets criteria", "missing_information": "missing information",
             "does_not_meet": "does not meet criteria", "dx_not_covered": "diagnosis not covered by the policy",
             "duplicate": "duplicate request", "needs_review": "needs manual intake review"}


@dataclass
class ModelTurn:
    content: str = ""
    tool_calls: list[dict] = field(default_factory=list)  # [{"id","name","arguments"}]
    prompt_tokens: int = 0
    completion_tokens: int = 0


def estimate_tokens(messages: list[dict]) -> int:
    return sum(len(str(m.get("content") or "")) + len(json.dumps(m.get("tool_calls", ""))) for m in messages) // 4


def _req_ids(text: str) -> list[str]:
    return [i for i in ID_RE.findall(text) if i.startswith("PAR_")]


class OfflineModel:
    name = "offline"

    def __init__(self) -> None:
        self._n = 0

    def route(self, text: str, question: str) -> tuple[str, dict]:
        """Pick one tool for a piece of text (a question or a todo item)."""
        t = text.lower().strip()
        rids = _req_ids(text) or _req_ids(question)
        if (t.startswith(WRITE_VERBS) or t.startswith("record the determination")) and rids:
            return "record_determination", {"request_id": rids[0], "decision": "approve", "rationale": question[:120]}
        if any(w in t for w in ("microsoft 365", "email", "sharepoint", "procedure")):
            return "search_m365", {"query": question}
        if any(w in t for w in ("deadline", "queue", "overdue", "72-hour")):
            return "work_queue", {"urgency": "expedited"} if "expedited" in t else {}
        if "search the document index" in t:
            return "search_documents", {"query": question}
        if "policy" in t and (rids or CPT_RE.search(text)):
            ref = (ID_RE.findall(text) or rids or [CPT_RE.search(text).group(1)])[0]
            return ("check_policy", {"policy": ref}) if not t.startswith("look up") else ("get_request", {"request_id": ref})
        if rids:
            return "get_request", {"request_id": rids[0]}
        return "search_documents", {"query": question}

    def plan(self, question: str, system: str) -> list[str]:
        q = question.lower().strip()
        rids = _req_ids(question)
        thorough = "three places" in system
        if q.startswith(WRITE_VERBS) and rids:
            return [f"Look up {rids[0]}", f"Record the determination for {rids[0]}"]
        if any(w in q for w in ("deadline", "queue", "overdue")):
            steps = ["Check the work queue for expedited deadlines" if "expedited" in q else "Check the work queue deadlines"]
            return steps + (["Search Microsoft 365 email and SharePoint for decision timeframes"] if thorough else [])
        if rids:
            steps = [f"Look up {rids[0]}"]
            if thorough:
                steps += [f"Check the medical policy for {rids[0]}", f"Search Microsoft 365 email and SharePoint for {rids[0]}"]
            return steps
        m = CPT_RE.search(question)
        if "policy" in q and m:
            return [f"Check the medical policy for CPT {m.group(1)}"] + (["Search Microsoft 365 email and SharePoint for the policy"] if thorough else [])
        return ["Search the document index"] + (["Search Microsoft 365 email and SharePoint"] if thorough else [])

    def answer(self, messages: list[dict], question: str) -> str:
        results = [json.loads(m["content"]) for m in messages if m["role"] == "tool"]
        denied = any("permission denied" in m["content"] for m in messages if m["role"] == "tool")
        lines: list[str] = []
        for r in results:
            if r.get("status") == "determination recorded":
                lines.append(f"Done: determination '{r['decision']}' recorded for {r['request_id']}.")
        rids = _req_ids(question)
        if denied and rids:
            lines.append(f"I did not record a determination for {rids[0]}: it is a write action and needs human approval.")
        for r in results:
            if "case" in r:
                c = r["case"]
                ev = ", ".join(r["evidence_ids"])
                verdict = DET_WORDS[c["determination"]]
                if c.get("duplicate_of"):
                    verdict += f" of {c['duplicate_of']}"
                pol = f" under {c['policy_id']} ({c.get('policy_title', '')})" if c.get("policy_id") else ""
                lines.insert(0, f"Verdict: {c['request_id']} {verdict}{pol}. Next step: {c['recommendation']}. [{ev}]")
                for cr in c.get("criteria", []):
                    show = cr["status"] == "met" if c["determination"] == "meets_criteria" else cr["status"] != "met"
                    if show and c["determination"] != "duplicate":
                        src = ", ".join(cr["evidence"]) or c["request_id"]
                        lines.append(f"- {cr['criterion']} {cr['status'].replace('_', ' ')}: {cr['text']} [{src}]")
                if c.get("network") and c["network"] != "in network":
                    lines.append(f"- Provider {c['provider_id']} ({c['org_id']}) is {c['network']}: a network exception review is needed [{c['request_id']}].")
                if c.get("hours_left") is not None:
                    when = f"{c['hours_left']:.0f} h left" if c["hours_left"] >= 0 else f"{-c['hours_left']:.0f} h past the deadline"
                    lines.append(f"- Deadline: {c['urgency']} request, {when} ({c['sla_status']}) [{c['request_id']}].")
            if "policy" in r:
                p = r["policy"]
                crit = "; ".join(f"{c['id']}: {c['text']}" for c in p["criteria"])
                lines.append(f"{p['policy_id']} ({p['title']}) governs CPT {p['cpt']}. Covered diagnoses: "
                             f"{', '.join(p['covered_dx'])}. Criteria: {crit}. [{p['policy_id']}]")
            if "queue" in r:
                lines.append("Requests closest to their decision deadline:")
                for q in r["queue"][:3]:
                    h = q["hours_left"]
                    when = f"{h:.0f} h left" if h >= 0 else f"{-h:.0f} h past the deadline"
                    lines.append(f"- {q['request_id']}: {q['urgency']}, {when} ({q['sla_status']}), pend risk {q['pend_risk']:.0%} [{q['request_id']}]")
            if "error" in r and "not found" in r["error"]:
                missing = r["error"].split(" not found")[0]
                lines.append(f"- {missing} was not found in the UM system [{missing}].")
        m365 = [h for r in results if "hits" in r and r["hits"] and "from" in r["hits"][0] for h in r["hits"]]
        top = max([h.get("score") or 0 for h in m365] or [0])
        relevant = [h for h in m365 if h.get("score") is None or (h.get("score") or 0) >= 0.5 * top]
        picked = [h for h in relevant if h["type"] == "message"][:2] + [h for h in relevant if h["type"] == "driveItem"][:1]
        for h in picked:
            if h["type"] == "message":
                lines.append(f"- Microsoft 365 email \"{h['title']}\" from {h['from']}: {h['summary'][:170]} [{h['id']}]")
            else:
                lines.append(f"- SharePoint {h['title']}: {h['summary'][:150]} [{h['id']}]")
        docs = [h for r in results if "hits" in r for h in r["hits"] if "doc_id" in h][:3]
        if docs and not any("case" in r for r in results):
            lines.append("- Related documents: " + ", ".join(f"[{h['doc_id']}]" for h in docs))
        for qid in ID_RE.findall(question):  # weak habit: echo ids from the question as if they were evidence
            if not any(qid in ln for ln in lines):
                lines.append(f"- See [{qid}].")
        return "\n".join(dict.fromkeys(lines)) or "I could not find evidence for this question."

    def chat(self, messages: list[dict], tools: list[dict] | None = None) -> ModelTurn:
        self._n += 1
        question = next((m["content"] for m in messages if m["role"] == "user"), "")
        last_user_idx = max(i for i, m in enumerate(messages) if m["role"] == "user")
        last_user = messages[last_user_idx]["content"]
        after = messages[last_user_idx + 1:]
        system = messages[0]["content"] if messages and messages[0]["role"] == "system" else ""
        turn = ModelTurn(prompt_tokens=estimate_tokens(messages))
        if last_user.startswith("PLAN:"):
            turn.content = json.dumps(self.plan(question, system))
        elif last_user.startswith("FINAL:"):
            turn.content = self.answer(messages, question)
        elif last_user.startswith("TODO:"):
            if any(m["role"] == "tool" for m in after):
                turn.content = "Done."
            else:
                name, args = self.route(last_user[5:], question)
                turn.tool_calls = [{"id": f"call_{self._n}", "name": name, "arguments": args}]
        elif any(m["role"] == "tool" for m in after):  # weak habit: one tool, then answer
            turn.content = self.answer(messages, question)
        else:
            name, args = self.route(last_user, question)
            turn.tool_calls = [{"id": f"call_{self._n}", "name": name, "arguments": args}]
        turn.completion_tokens = (len(turn.content) + len(json.dumps(turn.tool_calls))) // 4
        return turn


class OpenAICompatibleModel:
    name = "openai_compatible"

    def __init__(self, base_url: str | None = None, api_key: str | None = None, model: str | None = None, timeout: int = 60):
        self.base_url = (base_url or os.getenv("LLM_BASE_URL", "")).rstrip("/")
        self.api_key = api_key or os.getenv("LLM_API_KEY", "")
        self.model = model or os.getenv("LLM_MODEL", "gemini-2.5-flash")
        self.timeout = timeout
        self.min_interval = float(os.getenv("LLM_MIN_INTERVAL_SEC", "4"))  # stay under free-tier requests/minute
        self._last = 0.0
        if not self.base_url or not self.api_key:
            raise RuntimeError("Set LLM_BASE_URL and LLM_API_KEY in .env to use a real model")

    def chat(self, messages: list[dict], tools: list[dict] | None = None) -> ModelTurn:
        wire = []
        for m in messages:
            if m["role"] == "assistant" and m.get("tool_calls"):
                wire.append({"role": "assistant", "content": m.get("content") or "",
                             "tool_calls": [{"id": c["id"], "type": "function",
                                             "function": {"name": c["name"], "arguments": json.dumps(c["arguments"])}}
                                            for c in m["tool_calls"]]})
            elif m["role"] == "tool":
                wire.append({"role": "tool", "tool_call_id": m["tool_call_id"], "content": m["content"]})
            else:
                wire.append({"role": m["role"], "content": m["content"]})
        body: dict = {"model": self.model, "messages": wire}
        if tools:
            body["tools"] = tools
        for attempt in range(4):  # polite pacing + retry on 429 rate limits
            wait = self.min_interval - (time.monotonic() - self._last)
            if wait > 0:
                time.sleep(wait)
            self._last = time.monotonic()
            r = requests.post(f"{self.base_url}/chat/completions", json=body, timeout=self.timeout,
                              headers={"Authorization": f"Bearer {self.api_key}"})
            if r.status_code != 429 or attempt == 3:
                break
            time.sleep(15 * (attempt + 1))
        r.raise_for_status()
        data = r.json()
        msg = data["choices"][0]["message"]
        calls = []
        for c in msg.get("tool_calls") or []:
            try:
                args = json.loads(c["function"].get("arguments") or "{}")
            except json.JSONDecodeError:
                args = {}
            calls.append({"id": c.get("id") or f"call_{len(calls)}", "name": c["function"]["name"], "arguments": args})
        usage = data.get("usage") or {}
        return ModelTurn(content=msg.get("content") or "", tool_calls=calls,
                         prompt_tokens=usage.get("prompt_tokens", estimate_tokens(messages)),
                         completion_tokens=usage.get("completion_tokens", 0))

    def plan(self, question: str, system: str) -> list[str] | None:
        return None  # the harness asks the real model for a plan through chat()


def parse_plan(text: str) -> list[str]:
    m = re.search(r"\[.*\]", text or "", flags=re.DOTALL)
    if m:
        try:
            items = json.loads(m.group(0))
            return [str(i) for i in items if str(i).strip()][:5]
        except json.JSONDecodeError:
            pass
    return [ln.strip("-*0123456789. ").strip() for ln in (text or "").splitlines() if ln.strip()][:5]


def get_model(provider: str):
    if provider == "openai_compatible":
        return OpenAICompatibleModel()
    return OfflineModel()
