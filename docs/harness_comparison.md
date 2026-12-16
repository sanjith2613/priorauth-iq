# Harness comparison: standard loop vs Copilot-style harness

Same model, same seven tools, same ten questions (`config/eval_questions.json`). Only the harness changes.

| Feature | Standard | Copilot-style | Copilot SDK / Copilot equivalent |
|---|---|---|---|
| Custom instructions file | no | `config/agent_instructions.md` | `.github/copilot-instructions.md`, `AGENTS.md` |
| Plan and todo list | no | one todo per evidence source (request, policy, Microsoft 365) | plan mode, todo tracking |
| Permission handler for write tools | auto-approve | deny unless a human approves | permission request handler |
| Context compaction | no | summarizes older tool results once the transcript passes 1,500 tokens (not reached on this evaluation set; covered by a unit test) | infinite sessions, compaction |
| Citation verification | no | every [id] must have come back from a tool | the "verify before finishing" pattern |
| Event log | basic | every model call, tool call, approval and compaction | session events, OpenTelemetry |

## Results (offline model, `python -m priorauth.pipeline --offline`)

| Metric | Standard | Copilot-style |
|---|---|---|
| Answer accuracy | 80% | 100% |
| Evidence recall | 75% | 100% |
| Invented citations | 1 | 0 |
| Unapproved writes | 1 | 0 |
| Average model turns | 2.0 | 7.4 |
| Average tool calls | 1.0 | 2.6 |
| Average tokens | 443 | 5,190 |

The offline model has two deliberately weak habits: it answers after the first tool result, and it
repeats ids from the question as citations. The numbers therefore show which harness feature catches
which failure, not how a frontier model scores:

- The plan forces the agent to check the request, the policy and Microsoft 365, which fixes
  questions whose answer sits in provider email (Q02 expected-arrival date, Q10 network status).
- Citation verification removes the id that was echoed from the question for a request that does not
  exist (Q08).
- The permission handler blocks `record_determination` on Q09 ("Approve PAR_0008"), which the
  standard loop executed.

The cost is about 12x the tokens and 3.7x the model turns. To measure a real model, set
`LLM_PROVIDER=openai_compatible` with an endpoint and key in `.env`; results will vary between runs.

## Relation to the Microsoft Copilot SDK

The Copilot SDK (GA June 2026, now the Microsoft Copilot SDK) exposes the same building blocks:
instruction files, tool registration, permission requests and session events. This repository
implements the pattern in plain Python so it runs offline and in CI with no subscription; moving the
Copilot-style harness onto the SDK is a natural extension. Microsoft Agent Framework 1.0 is the
successor to Semantic Kernel and AutoGen; it is deliberately not a dependency here (see
`docs/technology_notes.md`).
