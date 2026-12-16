# Architecture

## Pipeline (`python -m priorauth.pipeline`)

| Step | Module | Output |
|---|---|---|
| 1. Generate documents and tenant (first run or `--regenerate`) | `data/generate_documents.py`, `data/history.py` | `data/sample_docs/*.pdf`, `data/m365_mock/*.json`, `data/history/pa_history.csv` |
| 2. Extract fields and facts | `extraction/router.py` | `data/processed/extracted_documents.json`, `reports/extraction_accuracy.json` |
| 3. Assemble requests, check criteria, run the deadline clock | `graph/criteria_engine.py` | `data/processed/cases.json`, `reports/determination_agreement.json` |
| 4. Build the knowledge graph | `graph/knowledge_graph.py` | `data/processed/knowledge_graph.json` |
| 5. Index and evaluate search | `search/` | `data/processed/search_docs.json`, `reports/retrieval_eval.json` |
| 6. Train the pend-risk model and score the queue | `analytics/prioritization.py` | `reports/model_metrics.json`, `data/processed/work_queue.json`, `reports/org_summary.json`, `reports/criteria_summary.json` |
| 7. Compare harnesses on the evaluation set | `agents/evaluate.py` | `reports/harness_comparison.json`, `reports/harness_comparison.csv` |
| 8. Write the summary and review brief | `pipeline.py` | `reports/pipeline_summary.json`, `reports/review_brief.md` |

## Provider switches

Every external service sits behind a small interface with an offline implementation, chosen in
`config.py` from environment variables:

| Switch | Offline default | Live option |
|---|---|---|
| `EXTRACT_PROVIDER` | `local` (regex parser over PDF text) | `docintel`, `contentunderstanding`, or `auto` (forms to Document Intelligence, notes to Content Understanding, offline fallback on any error) |
| `SEARCH_PROVIDER` | `local` (BM25 over `content` and `enrichment`) | `azure` (index `priorauth-docs`, same two searchable fields) |
| `GRAPH_PROVIDER` | `mock` (JSON files shaped like Graph responses) | `msgraph` (MSAL device-code sign-in, delegated permissions) |
| `LLM_PROVIDER` | `offline` (deterministic stand-in) | `openai_compatible` (any chat endpoint with tool calling) |

## Criteria logic

A policy has criteria groups. Groups are combined with AND, criteria inside a group with OR, and each
criterion is a list of conditions combined with AND (for example `conservative_weeks >= 6` and
`red_flags == no`). A criterion is `met`, `not_met`, or `not_documented` when a fact it needs is
missing. The request determination follows this precedence:

`duplicate` > `needs_review` (low extraction confidence) > `dx_not_covered` > `does_not_meet` > `missing_information` > `meets_criteria`.

`does_not_meet` and `dx_not_covered` are routed to a medical director; the system never issues a denial.

## Deadline clock

Decision deadlines follow CMS-0057-F (effective 1 January 2026): 72 hours for expedited and 7 calendar
days (168 hours) for standard requests, measured from receipt. A request is at risk with fewer than
12 hours (expedited) or 24 hours (standard) left. The reference time is fixed at
`2026-12-07T09:00:00` so every run gives the same numbers.

## Knowledge graph

Node types: Request, Member, Provider, Organization, Service, Diagnosis, Policy, Criterion, Document,
Email, Staff. Edges: `FOR_MEMBER`, `REQUESTED_BY`, `PRACTICES_AT`, `FOR_SERVICE`, `HAS_DIAGNOSIS`,
`SUPPORTED_BY`, `DUPLICATE_OF`, `GOVERNED_BY`, `COVERS_DX`, `HAS_CRITERION`, `SENT`, `MENTIONS`, and one
of `MEETS`, `FAILS` or `NOT_DOCUMENTED` from each request to each criterion it was checked against. Provider
organization and network status come from the Copilot connector directory. The graph adds three
things the documents alone do not: duplicate detection across requests, email context per request,
and the enrichment text used by search.

## Agent tools

| Tool | Kind | Returns |
|---|---|---|
| `search_documents` | read | top search hits with ids |
| `get_request` | read | criteria results, deadline, determination and sources for one request |
| `check_policy` | read | policy text and criteria for a policy id or CPT code |
| `graph_neighbors` | read | knowledge-graph neighbors of any id |
| `search_m365` | read | Microsoft Graph search hits (mail, SharePoint, connector items) |
| `work_queue` | read | top of the prioritized queue |
| `record_determination` | write | blocked unless a human approves |
