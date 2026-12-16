"""Criteria review: each request checked against its medical policy, with the document behind every result."""

import pandas as pd
import plotly.express as px
import streamlit as st
from dashboard_utils import load_json, page_header

page_header("Criteria Review", "Medical-policy criteria, duplicates and deadlines for every open request")
cases = load_json("data/processed/cases.json")
agreement = load_json("reports/determination_agreement.json")
by_id = {c["request_id"]: c for c in cases}

rid = st.selectbox("Request", list(by_id), index=list(by_id).index("PAR_0010"))
c = by_id[rid]
m = st.columns(4)
m[0].metric("Recommended next step", c["determination"].replace("_", " "))
m[1].metric("Policy", c["policy_id"] or "unknown")
m[2].metric("Hours to decision deadline", c["hours_left"], c["sla_status"], delta_color="off")
m[3].metric("Documentation complete", f"{c['doc_completeness']:.0%}")
st.markdown(f"**{c['recommendation']}**")
st.write(f"Member {c['member_id']} | provider {c['provider_id']} ({c['org_id']}, {c['network']}) | CPT {c['cpt_code']} "
         f"{c['service']} | ICD-10 {c['icd10_code']} | {c['urgency']} | received {c['received_at']}")
if c["duplicate_of"]:
    st.warning(f"Same member and service as {c['duplicate_of']} within 30 days.")
if c["criteria"]:
    st.dataframe(pd.DataFrame(c["criteria"]).assign(evidence=lambda d: d["evidence"].apply(", ".join)),
                 hide_index=True, width="stretch")
st.caption("Evidence documents: " + ", ".join(c["evidence_ids"]))

st.subheader("Criteria results across all requests")
cs = pd.DataFrame(load_json("reports/criteria_summary.json"))
long = cs.melt(id_vars=["criterion", "text"], value_vars=["met", "not_met", "not_documented"], var_name="status",
               value_name="requests")
st.plotly_chart(px.bar(long, x="criterion", y="requests", color="status", height=360), width="stretch")

st.subheader("Agreement with the answer key")
st.write(f"The pipeline's next step matches the answer key for {agreement['agreement']:.1%} of {agreement['n']} requests. "
         f"Unsafe approvals (pipeline says approve, answer key does not): {len(agreement['unsafe_approvals'])}.")
if agreement["disagreements"]:
    st.dataframe(pd.DataFrame(agreement["disagreements"]), hide_index=True, width="stretch")
    st.caption("Each disagreement comes from a narrative note the offline parser could not read, so the request is "
               "pended for information rather than approved: the safe direction.")
