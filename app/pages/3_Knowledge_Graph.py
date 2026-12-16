"""Knowledge graph explorer: what is connected to each request, and how each organization performs."""

import networkx as nx
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from dashboard_utils import get_toolbox, load_json, page_header

from priorauth.graph.knowledge_graph import graph_stats, neighborhood

page_header("Knowledge Graph", "Requests, members, providers, organizations, policies, criteria, documents and email")
tb = get_toolbox()
stats = graph_stats(tb.graph)
st.caption(f"{stats['nodes']} nodes, {stats['edges']} links: " + ", ".join(f"{k} {v}" for k, v in stats["node_types"].items()))

requests = sorted(a["label"] for _, a in tb.graph.nodes(data=True) if a["type"] == "Request")
rid = st.selectbox("Request", requests, index=requests.index("PAR_0023"))
hops = st.slider("Hops from the request", 1, 3, 2)
sub = neighborhood(tb.graph, f"request:{rid}", hops)

pos = nx.spring_layout(sub, seed=7, k=0.9)
ex, ey = [], []
for u, v in sub.edges():
    ex += [pos[u][0], pos[v][0], None]
    ey += [pos[u][1], pos[v][1], None]
fig = go.Figure(go.Scatter(x=ex, y=ey, mode="lines", line=dict(width=1, color="#b0b7c3"), hoverinfo="none", showlegend=False))
for t in sorted({a["type"] for _, a in sub.nodes(data=True)}):
    ns = [n for n, a in sub.nodes(data=True) if a["type"] == t]
    fig.add_trace(go.Scatter(x=[pos[n][0] for n in ns], y=[pos[n][1] for n in ns], mode="markers+text", name=t,
                             text=[sub.nodes[n]["label"][:18] for n in ns], textposition="top center",
                             marker=dict(size=[22 if t == "Request" else 13 for _ in ns]),
                             hovertext=[f"{t}: {sub.nodes[n]['label']}" for n in ns], hoverinfo="text"))
fig.update_layout(height=560, margin=dict(l=10, r=10, t=10, b=10), xaxis=dict(visible=False), yaxis=dict(visible=False),
                  legend=dict(orientation="h"))
st.plotly_chart(fig, width="stretch")
edges = [{"from": u, "relationship": d["rel"], "to": v} for u, v, d in sub.edges(data=True) if f"request:{rid}" in (u, v)]
st.dataframe(pd.DataFrame(edges), hide_index=True, width="stretch")

st.subheader("Provider organizations")
orgs = pd.DataFrame(load_json("reports/org_summary.json"))
st.dataframe(orgs, hide_index=True, width="stretch")
long = orgs.melt(id_vars="org_id", value_vars=["pend_rate", "physician_referral_rate", "approvable_rate"],
                 var_name="metric", value_name="share")
st.plotly_chart(px.bar(long, x="org_id", y="share", color="metric", barmode="group", height=340), width="stretch")
st.caption("Organizations with high pend rates are candidates for provider-relations outreach on documentation.")
