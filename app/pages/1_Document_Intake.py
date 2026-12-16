"""Document intake: what each extraction provider read, how accurate it was, and what needs a person."""

import pandas as pd
import plotly.express as px
import streamlit as st
from dashboard_utils import load_json, page_header, pct

page_header("Document Intake", "Request forms, clinical notes and additional information turned into structured fields")
acc = load_json("reports/extraction_accuracy.json")
docs = pd.DataFrame(load_json("data/processed/extracted_documents.json"))

c = st.columns(4)
c[0].metric("Documents", len(docs))
c[1].metric("Field accuracy", pct(acc["overall"]), f"{acc['n_fields']} fields checked", delta_color="off")
c[2].metric("Sent to human review", int(docs["needs_review"].sum()))
c[3].metric("Providers used", ", ".join(sorted(docs["provider"].unique())))

left, right = st.columns(2)
bf = pd.DataFrame({"field": list(acc["by_field"]), "accuracy": list(acc["by_field"].values())}).sort_values("accuracy")
left.plotly_chart(px.bar(bf, x="accuracy", y="field", orientation="h", range_x=[0, 1], height=460,
                         title="Accuracy by field"), width="stretch")
names = {"A": "A: portal form / structured note", "B": "B: ePA summary / narrative note", "C": "C: faxed form"}
bt = pd.DataFrame({"template": [names.get(k, k) for k in acc["by_template"]], "accuracy": list(acc["by_template"].values())})
right.plotly_chart(px.bar(bt, x="template", y="accuracy", range_y=[0, 1], height=460, title="Accuracy by layout"),
                   width="stretch")
st.caption("Faxed forms and narrative notes are where label rules fail. In live mode, Document Intelligence reads "
           "form key-value pairs and Content Understanding generates clinical facts from free text.")

st.subheader("Human review queue")
st.dataframe(docs[docs["needs_review"]][["doc_id", "doc_type", "provider", "confidence", "notes"]].astype(str),
             hide_index=True, width="stretch")

st.subheader("Inspect a document")
pick = st.selectbox("Document", docs["doc_id"].tolist())
d = docs[docs["doc_id"] == pick].iloc[0]
l2, r2 = st.columns(2)
l2.code(d["content"], language=None)
fields = {k: d[k] for k in ("doc_type", "request_id", "member_id", "provider_id", "org_id", "cpt_code", "icd10_code",
                            "urgency", "received_at", "provider", "confidence")}
r2.json({**fields, "facts": d["facts"]})
