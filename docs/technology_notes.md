# How each technology is used

Names are current as of December 2026.

| Technology | Current name | Used here for | Code |
|---|---|---|---|
| Azure AI Document Intelligence | Document Intelligence in Foundry Tools (formerly Azure AI Services) | Structured PA request forms: `prebuilt-layout` (API v4) with the free `keyValuePairs` add-on; labels are mapped to schema fields. `prebuilt-document` is retired in v4, so layout plus key-value pairs replaces it. | `extraction/docintel_extractor.py` |
| Azure Content Understanding | Content Understanding in Microsoft Foundry (GA since November 2025) | Clinical notes: a custom analyzer built on `prebuilt-document` that classifies the document and extracts and generates clinical facts (weeks of conservative therapy, imaging findings, red flags) with confidence scores. | `extraction/cu_extractor.py`, `config/cu_clinical_doc_analyzer.json` |
| Azure AI Search | Foundry IQ (renamed November 2026; same endpoints and `azure-search-documents` SDK) | Index `priorauth-docs` with two searchable fields, `content` and `enrichment`; the evaluation compares searching `content` alone with `content` plus graph enrichment. | `search/azure_index.py`, `search/retrieval_eval.py` |
| Microsoft Graph search | Microsoft Graph | `POST /search/query` over mail and SharePoint files; users list for staff. The offline mock returns the same `value > hitsContainers > hits > resource` shape. | `m365/msgraph_client.py`, `m365/mock_graph.py` |
| Graph connectors | Copilot connectors | Provider directory as external items (provider, organization, network status) used to resolve providers and flag out-of-network requests. | `m365/*`, `graph/knowledge_graph.py` |
| Knowledge graph | NetworkX | 11 node types linking requests, members, providers, organizations, policies, criteria, documents, email and staff; duplicate detection and search enrichment. | `graph/knowledge_graph.py` |
| AI agents | Plain Python tool-calling loop | A review agent with seven tools (six read, one write) over any OpenAI-compatible chat endpoint, or a deterministic offline model. | `agents/` |
| GitHub Copilot harness pattern | Copilot cloud agent (formerly Copilot coding agent); Microsoft Copilot SDK (GA June 2026, v2.0 November 2026) | The Copilot-style harness reproduces the pattern: instruction file, plan and todos, permission handler for writes, compaction, citation checks, event log. | `agents/copilot_style_harness.py` |
| Agent orchestration framework | Microsoft Agent Framework 1.0 (April 2026; successor to Semantic Kernel and AutoGen) | Not used. Two malicious PyPI releases of its Python package were reported in November 2026; this project avoids the dependency. If you add it later, pin a version you have verified and install from a lock file. | none |
| Microsoft Foundry | formerly Azure AI Foundry | Hosts the model deployments Content Understanding needs. | `docs/azure_setup.md` |
| Data science | scikit-learn, pandas | Extraction accuracy by field and layout; recall@k, MRR, nDCG for search; pend-risk logistic regression with a time-based split, ROC AUC, PR AUC, Brier score, lift. | `extraction/router.py`, `search/retrieval_eval.py`, `analytics/prioritization.py` |
| Dashboard | Streamlit, Plotly | Eight pages over the pipeline outputs; deployable to Streamlit Community Cloud. | `app/` |

## Regulation the logic follows

CMS Interoperability and Prior Authorization Final Rule (CMS-0057-F), in effect from 1 January 2026
for impacted payers: decisions within 72 hours for expedited and 7 calendar days for standard
requests, and a specific reason for every denial. Adverse determinations are made by a medical
director, never by this system.
