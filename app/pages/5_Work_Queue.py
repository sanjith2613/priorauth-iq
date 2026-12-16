"""Work queue: pend-risk model quality and the prioritized list of open requests."""

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from dashboard_utils import load_json, page_header

page_header("Work Queue", "Which requests to work first: decision-deadline pressure plus predicted risk of pending")
mm = load_json("reports/model_metrics.json")
queue = pd.DataFrame(load_json("data/processed/work_queue.json"))

c = st.columns(5)
c[0].metric("ROC AUC", f"{mm['roc_auc']:.3f}", f"baseline {mm['baseline_roc_auc']:.3f}", delta_color="off")
c[1].metric("PR AUC", f"{mm['pr_auc']:.3f}", f"baseline {mm['baseline_pr_auc']:.3f}", delta_color="off")
c[2].metric("Brier score", f"{mm['brier']:.3f}")
c[3].metric("Lift in top 20%", f"{mm['lift_top20']}x")
c[4].metric("Test pend rate", f"{mm['pend_rate_test']:.1%}")
st.caption(f"Logistic regression trained on {mm['train_rows']} older closed requests and tested on the newest "
           f"{mm['test_rows']} ({mm['test_period']}). Baseline: documentation completeness alone.")

left, right = st.columns(2)
roc = go.Figure(go.Scatter(x=mm["roc_curve"]["fpr"], y=mm["roc_curve"]["tpr"], mode="lines", name="model"))
roc.add_trace(go.Scatter(x=[0, 1], y=[0, 1], mode="lines", line=dict(dash="dash"), name="chance"))
roc.update_layout(height=360, title="ROC curve (test period)", xaxis_title="False positive rate", yaxis_title="True positive rate")
left.plotly_chart(roc, width="stretch")
coef = pd.DataFrame(mm["top_coefficients"]).sort_values("coef")
right.plotly_chart(px.bar(coef, x="coef", y="feature", orientation="h", height=360,
                          title="Largest coefficients (positive = more likely to pend)"), width="stretch")

st.subheader("Prioritized queue")
urg = st.multiselect("Urgency", ["expedited", "standard"], default=["expedited", "standard"])
view = queue[queue["urgency"].isin(urg)]
st.dataframe(view, hide_index=True, width="stretch")
st.plotly_chart(px.scatter(queue, x="deadline_pressure", y="pend_risk", color="urgency", hover_name="request_id",
                           size="priority", height=380, title="Deadline pressure vs pend risk"), width="stretch")
st.caption("Order: past deadline, then at risk (fewest hours left first), then on-track requests by priority = "
           "0.5 x deadline pressure + 0.5 x pend risk. The score orders work; it never approves or denies.")
