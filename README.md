# PriorAuth IQ: Agentic Prior Authorization Review on Azure

PriorAuth IQ prepares prior authorization (PA) requests for utilization management (UM) nurse review.
Azure document AI reads faxed and portal request forms and clinical notes, a criteria engine checks
each request against medical policy, a knowledge graph links requests, members, providers,
organizations, policies and provider email, a model ranks the work queue against CMS-0057-F decision
deadlines, and a review agent answers questions with cited evidence. The same agent runs in two
harnesses (a standard loop and a Copilot-style harness) to measure what the harness adds.

![CI](https://github.com/sanjith2613/priorauth-iq/actions/workflows/ci.yml/badge.svg)

> All data shown in this dashboard was generated for demonstration purposes. No real personal information or customer data was used.

## Results (offline mode, reproducible with `python -m priorauth.pipeline --offline`)

| Area | Check | Result |
|---|---|---|
| Document AI | Documents processed | 60 PDFs: 30 request forms (portal, ePA and fax layouts), 29 clinical notes, 1 additional-records letter |
| Document AI | Field extraction accuracy (offline parser) | 95.2% of 376 fields; portal form 100%, ePA summary 96.7%, faxed copy 62.5%; 6 low-confidence documents routed to human review |
| Decision support | Agreement with answer key | 93.3% of 30 requests; 0 unsafe approvals (both misses pend for more information) |
| Deadlines | CMS-0057-F clock (72 h expedited, 7 days standard) | 24 on track, 4 at risk, 2 past deadline, all at the top of the queue |
| Search | Recall@5, content only vs content plus enrichment | 0.843 to 0.948 (MRR 0.925 to 0.931, nDCG@5 0.842 to 0.915) over 18 labeled queries |
| Prediction | Pend-risk model, time-based split (1,800 train / 600 test) | ROC AUC 0.743 vs 0.663 baseline; PR AUC 0.605 vs 0.515; top-20% lift 1.87x |
| Knowledge graph | Nodes / edges | 189 / 317 across 11 entity types |
| Agents | Standard harness | 80% accuracy, 75% evidence recall, 1 invented citation, 1 unapproved write |
| Agents | Copilot-style harness | 100% accuracy, 100% evidence recall, 0 invented citations, 0 unapproved writes, about 12x the tokens |

The harness numbers use a deterministic offline model with two weak-model habits, so they show what
each harness feature catches, not how a frontier model scores. Azure services and Microsoft Graph were
not exercised live in this build; their code paths are unit-tested with SDK-shaped fakes. See
[docs/harness_comparison.md](docs/harness_comparison.md) and [docs/model_card.md](docs/model_card.md).

## What it does

1. **Reads documents.** A router sends structured request forms to Azure AI Document Intelligence
   (`prebuilt-layout` with key-value pairs) and clinical notes to Azure Content Understanding (a custom
   analyzer that classifies the document and extracts clinical facts such as weeks of conservative
   therapy). An offline parser with the same output shape runs with no keys.
2. **Checks criteria.** Five medical policies (lumbar MRI, knee arthroscopy, sleep study, physical
   therapy beyond 20 visits, sleeve gastrectomy) are encoded as criteria groups. Each criterion is
   marked met, not met or not documented, with the source document cited.
3. **Builds a knowledge graph.** Requests, members, providers, organizations, services, diagnoses,
   policies, criteria, documents, staff and provider email become one NetworkX graph, enriched from
   Microsoft Graph (users, mail, SharePoint procedures and a Copilot connector provider directory).
4. **Searches.** Documents and policies are indexed in Azure AI Search (now Foundry IQ) or a local BM25
   index; graph enrichment is added as a second searchable field and measured with recall@k and MRR.
5. **Prioritizes.** A logistic regression trained on 2,400 historical requests predicts which new
   requests will stall for missing information; past-deadline and at-risk requests always come first.
6. **Answers with evidence.** A review agent with seven tools answers nurse questions with citations
   and cannot record a determination without human approval. It never recommends a denial: requests
   that do not meet criteria go to a medical director, as CMS-0057-F requires.

## Architecture

```mermaid
flowchart LR
  A[PA forms and clinical notes, PDF] --> B{Router}
  B --> DI[Document Intelligence]
  B --> CU[Content Understanding]
  B --> L[Offline parser]
  DI --> CE[Criteria engine + deadline clock]
  CU --> CE
  L --> CE
  M[Microsoft Graph: users, mail, SharePoint, Copilot connector] --> KG[Knowledge graph]
  CE --> KG
  CE --> S[Azure AI Search / Foundry IQ]
  KG --> S
  H[Request history] --> P[Pend-risk model]
  CE --> Q[Work queue]
  P --> Q
  KG --> T[Agent tools]
  S --> T
  Q --> T
  M --> T
  T --> H1[Standard harness]
  T --> H2[Copilot-style harness]
  H1 --> D[Streamlit dashboard]
  H2 --> D
```

More detail: [docs/architecture.md](docs/architecture.md).

## Quick start (Windows PowerShell)

Use a folder path with no spaces or special characters, for example `C:\Projects\priorauth-iq`.

```powershell
git clone https://github.com/sanjith2613/priorauth-iq.git
cd priorauth-iq
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pip install -e .
python -m priorauth.pipeline --offline
python -m pytest
streamlit run app/priorauth_dashboard.py
```

Or everything at once: `powershell -ExecutionPolicy Bypass -File scripts\run_all.ps1`

## Dashboard pages

| Page | Shows |
|---|---|
| Overview | headline metrics, determination mix, deadline status |
| Document Intake | extraction accuracy by field, layout and document type; review flags |
| Criteria Review | per-request criteria with met / not met / not documented and cited sources |
| Knowledge Graph | interactive neighborhood of any request, provider or organization |
| Search Quality | recall@5, MRR, nDCG@5 per configuration and per query |
| Work Queue | deadline-ordered queue with pend risk, model metrics and organization summary |
| Review Agent | ask a question in either harness and see the answer, citations and event log |
| Harness Comparison | accuracy, evidence recall, invented citations, unapproved writes, tokens |

## Going live on Azure (optional)

Copy `.env.example` to `.env`, fill the keys you have, then run `python -m priorauth.check_connections`.
Document Intelligence (F0) and Azure AI Search (Free) cost nothing; Content Understanding is
pay-as-you-go; Microsoft Graph needs a work or school Microsoft 365 tenant. The review agent can use
any OpenAI-compatible endpoint with tool calling (the Gemini API free tier works).
Details: [docs/azure_setup.md](docs/azure_setup.md).

## Project structure

```
priorauth-iq/
├── app/                      Streamlit dashboard (overview + 7 pages)
├── config/                   agent instructions, eval questions, retrieval queries, CU analyzer
├── data/                     generated PDFs, mock Microsoft 365 tenant, request history, outputs
├── docs/                     architecture, Azure setup, technology notes, harness, model card, data dictionary
├── reports/                  metrics JSON, harness comparison, review brief
├── scripts/                  run_all.ps1, azure_setup.ps1
├── src/priorauth/
│   ├── data/                 policy catalog, PDF and tenant generator, request history
│   ├── extraction/           offline, Document Intelligence, Content Understanding, router
│   ├── graph/                criteria engine, deadline clock, knowledge graph
│   ├── search/               BM25, Azure AI Search, retrieval evaluation
│   ├── analytics/            pend-risk model and work-queue scoring
│   ├── m365/                 mock Graph + live Microsoft Graph (MSAL device code)
│   ├── agents/               tools, models, standard + Copilot-style harnesses, evaluation
│   └── pipeline.py           one command end to end
└── tests/                    40 pytest tests, all offline
```

## Naming note (December 2026)

Azure AI Foundry is now Microsoft Foundry, Azure AI Services are now Foundry Tools, Azure AI Search
is branded Foundry IQ (same endpoints and SDKs, so the code uses `azure-search-documents`), Graph
connectors are now Copilot connectors, and the Copilot coding agent is now the Copilot cloud agent.
See [docs/technology_notes.md](docs/technology_notes.md).

## Limitations

- Generated documents and tenant; real requests are messier, and real policies have many more criteria.
- Azure, Content Understanding, Graph and LLM code paths are unit-tested with fakes, not run live in CI.
- The offline model is a deterministic stand-in; real-model harness numbers will differ between runs.
- The pend-risk model is trained on generated history and is a prioritization aid, never a decision maker.

## Author

Sanjith Reddy Thumma · Data Scientist (ML, GenAI, document AI)

https://priorapp-iq-7ptgvkv5hzwkrhyywagneb.streamlit.app/
