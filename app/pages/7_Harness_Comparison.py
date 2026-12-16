"""Standard harness vs Copilot-style harness on the 10-question evaluation set."""

import pandas as pd
import plotly.express as px
import streamlit as st
from dashboard_utils import load_json, page_header

page_header("Harness Comparison", "Same model, same tools, same questions: only the harness changes")
ev = load_json("reports/harness_comparison.json")
summ = pd.DataFrame(ev["summary"])
st.dataframe(summ, hide_index=True, width="stretch")
if ev.get("model") == "offline":
    st.info("Model: offline stand-in (deterministic, stops after one tool, repeats ids from the question). These numbers "
            "show what each harness feature catches, not how a frontier model scores. Set LLM_PROVIDER in .env and rerun "
            "the pipeline for real-model numbers.")

long = summ.melt(id_vars="harness", value_vars=["accuracy", "evidence_recall"], var_name="metric", value_name="value")
c1, c2 = st.columns(2)
c1.plotly_chart(px.bar(long, x="metric", y="value", color="harness", barmode="group", range_y=[0, 1], height=340),
                width="stretch")
c2.plotly_chart(px.bar(summ, x="harness", y="avg_tokens", color="harness", height=340, title="Average tokens per question"),
                width="stretch")

st.subheader("Per question")
rows = pd.DataFrame(ev["rows"])
st.dataframe(rows[["id", "harness", "correct", "evidence_recall", "invalid_citations", "unapproved_writes", "llm_turns",
                   "tool_calls", "tokens"]], hide_index=True, width="stretch")
pick = st.selectbox("Read the answers for", sorted(rows["id"].unique()))
for _, r in rows[rows["id"] == pick].iterrows():
    st.markdown(f"**{r['harness']}**")
    st.code(r["answer"], language=None)
