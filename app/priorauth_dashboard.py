"""PriorAuth IQ: overview page. Run:  streamlit run app/priorauth_dashboard.py"""

import pandas as pd
import plotly.express as px
import streamlit as st
from dashboard_utils import DISCLAIMER, load_json, page_header, pct, provider_badges

page_header("PriorAuth IQ", "Agentic prior-authorization document intelligence: Azure document AI, medical-policy "
            "knowledge graph, Microsoft Graph search, pend-risk prioritization and agent harness evaluation")
st.markdown(f"Providers: {provider_badges()}")

summary = load_json("reports/pipeline_summary.json")
cases = pd.DataFrame(load_json("data/processed/cases.json"))

c = st.columns(4)
c[0].metric("Open requests", summary["requests"], f"{summary['documents']} documents", delta_color="off")
c[1].metric("Field extraction accuracy", pct(summary["field_accuracy"]))
c[2].metric("Determination agreement", pct(summary["determination_agreement"]),
            f"{summary['unsafe_approvals']} unsafe approvals", delta_color="off")
c[3].metric("Pend-risk model ROC AUC", f"{summary['model_roc_auc']:.3f}",
            f"baseline {summary['baseline_roc_auc']:.3f}", delta_color="off")

left, right = st.columns(2)
det = cases["determination"].value_counts().rename_axis("determination").reset_index(name="requests")
left.plotly_chart(px.bar(det, x="requests", y="determination", orientation="h", height=320,
                         title="Recommended next step"), width="stretch")
sla = cases.groupby(["urgency", "sla_status"]).size().reset_index(name="requests")
right.plotly_chart(px.bar(sla, x="urgency", y="requests", color="sla_status", height=320,
                          title="Decision deadline status (72 h expedited, 7 days standard)"), width="stretch")

st.subheader("Requests")
show = cases[["request_id", "service", "policy_id", "urgency", "hours_left", "sla_status", "network", "doc_completeness",
              "determination", "recommendation"]]
st.dataframe(show, hide_index=True, width="stretch")

st.subheader("How it works")
st.markdown(
    "1. **Document Intelligence** (layout + key-value pairs) reads request forms; **Content Understanding** reads "
    "clinical notes into normalized clinical facts. An offline parser runs when no keys are set.\n"
    "2. A **criteria engine** checks each request against its medical policy, finds duplicates and computes the "
    "decision deadline.\n"
    "3. A **knowledge graph** links requests, members, providers, organizations, policies, criteria, documents and "
    "Microsoft 365 email; **Azure AI Search** (Foundry IQ) indexes every document.\n"
    "4. A **pend-risk model** orders the work queue, and a **review agent** answers questions with citations, "
    "run in a standard harness and a Copilot-style harness.")
st.caption(DISCLAIMER)
