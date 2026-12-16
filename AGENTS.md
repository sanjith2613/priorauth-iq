# Repository instructions for coding agents (GitHub Copilot, Claude Code, others)

- Python 3.11+, src layout: package `priorauth` in `src/priorauth`, Streamlit app in `app/`, tests in `tests/`, settings and evaluation sets in `config/`.
- Every path and provider switch comes from `src/priorauth/config.py`. Never hard-code keys; read them from env or `.env`.
- Offline mode must always work with no keys: every cloud provider needs a local fallback with the same interface.
- Only use packages in `requirements.txt`.
- Identifiers are generic codes (PAR_0001, MBR_00412, PRV_0101, ORG_011, USR_02). Never add names of people or companies.
- The engine and agent never recommend a denial; requests that do not meet criteria go to a medical director.
- Before finishing a change run `python -m priorauth.pipeline --offline` and `python -m pytest`; both must pass.
