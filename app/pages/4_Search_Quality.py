"""Search and retrieval quality: try the index, then see hit@1, recall@5, MRR and nDCG@5 on labelled queries."""

import pandas as pd
import plotly.express as px
import streamlit as st
from dashboard_utils import SETTINGS, load_json, page_header

from priorauth.search.local_index import LocalIndex

page_header("Search Quality", "Document search over every extracted document, measured on 18 labelled queries")
rows = load_json("data/processed/search_docs.json")
config = st.radio("Index fields", ["content + enrichment", "content only"], horizontal=True)
fields = ("content", "enrichment") if config == "content + enrichment" else ("content",)
q = st.text_input("Search", "sleep study requests")
doc_type = st.selectbox("Document type", ["all", "pa_request", "clinical_note", "additional_info"])
if q.strip():
    hits = LocalIndex(rows, fields).search(q, top=8, doc_type=None if doc_type == "all" else doc_type)
    st.dataframe(pd.DataFrame(hits), hide_index=True, width="stretch")

st.subheader("Retrieval evaluation")
ev = load_json("reports/retrieval_eval.json")
summ = pd.DataFrame(ev["summary"])
st.dataframe(summ, hide_index=True, width="stretch")
long = summ.melt(id_vars="config", value_vars=["hit@1", "recall@5", "mrr", "ndcg@5"], var_name="metric", value_name="value")
st.plotly_chart(px.bar(long, x="metric", y="value", color="config", barmode="group", range_y=[0, 1], height=340),
                width="stretch")
st.caption(f"Evaluated on the '{ev.get('provider', 'local')}' index (search provider setting: {SETTINGS.search_provider}). "
           "Enrichment adds code descriptions and policy titles that ePA summaries and faxes leave out.")
per = pd.DataFrame(ev["rows"])
per["top3"] = per["top3"].apply(", ".join)
st.dataframe(per, hide_index=True, width="stretch")
