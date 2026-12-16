# Going live: which account each part needs

Everything runs offline by default. Each row below is optional and independent: fill only the keys
you have in `.env`, then run `python -m priorauth.check_connections` to see OK or FAILED for each part.

| Part | Account needed | Cost | Setup |
|---|---|---|---|
| Document Intelligence (Foundry Tools) | Azure free account | Free (F0, 500 pages/month; F0 reads the first 2 pages of each PDF, enough for these forms) | Portal: Create resource > Document Intelligence > Pricing tier **Free F0**. Copy Endpoint and Key 1 into `.env`, or run `scripts\azure_setup.ps1`. Set `EXTRACT_PROVIDER=docintel` or `auto`. |
| Azure AI Search (Foundry IQ) | Azure free account | Free tier (one per subscription, 3 indexes, 50 MB) | Portal: Create resource > Azure AI Search > Pricing tier **Free**. Copy the URL and an admin key. Set `SEARCH_PROVIDER=azure`; the pipeline creates the `priorauth-docs` index and uploads documents. |
| Content Understanding (Microsoft Foundry) | Azure account with credit (the free account's starter credit works) | Pay-as-you-go: per page plus model tokens; cents for 29 notes | Create a **Microsoft Foundry** resource in a supported region (for example East US, West US or Sweden Central). Deploy a GPT model and `text-embedding-3-large`, set them as Content Understanding defaults, then run `python -m priorauth.extraction.cu_extractor` to create the `priorauthClinicalDoc` analyzer from `config/cu_clinical_doc_analyzer.json`. Set `EXTRACT_PROVIDER=auto`. |
| Microsoft Graph | Work or school Microsoft 365 tenant where you may register apps | Free | Entra admin center > App registrations > New. Authentication: allow public client flows. Delegated permissions: Mail.Read, Files.Read.All, Sites.Read.All, User.Read.All (plus ExternalItem.Read.All if you use a Copilot connector). Put the tenant id and client id in `.env` and set `GRAPH_PROVIDER=msgraph`. To reproduce the demo, upload the emails and files from `data/m365_mock` to the test mailbox and SharePoint. |
| Copilot connector (provider directory) | Same tenant, admin rights | Free within tenant limits | Create a connection and push the items in `data/m365_mock/externalItems.json` as external items, then set `GRAPH_CONNECTION_ID`. |
| Real LLM for the review agent | Google AI Studio account (free API key), or any OpenAI-compatible endpoint | Free tier | Put `LLM_API_KEY` in `.env` and set `LLM_PROVIDER=openai_compatible`. `LLM_MIN_INTERVAL_SEC=4` keeps calls under free-tier rate limits. |

## Security

- Keys live only in `.env` (ignored by git) or in Streamlit Cloud secrets. Never commit them.
- The Graph sign-in uses device code with delegated permissions and caches the token in
  `.token_cache.json`, which is also ignored by git.

## Clean up

Delete the resource group when done so nothing bills: `az group delete -n rg-priorauth --yes`.
Set a budget alert in Cost Management at $5 as a safety net.
