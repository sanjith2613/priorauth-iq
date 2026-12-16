"""Ask the review agent a question and watch each harness work."""

import pandas as pd
import streamlit as st
from dashboard_utils import SETTINGS, get_toolbox, page_header

from priorauth.agents.copilot_style_harness import CopilotStyleHarness
from priorauth.agents.llm import OfflineModel, get_model
from priorauth.agents.standard_harness import StandardHarness

page_header("Review Agent", "Same model, same tools, two harnesses")
PRESETS = ["What documentation is missing for PAR_0004, and has the provider said when it will arrive?",
           "Can PAR_0010 be approved now that additional records arrived?", "Is PAR_0023 a duplicate request?",
           "Which expedited requests are closest to missing the 72-hour deadline?",
           "Is the provider for PAR_0007 in network?", "Approve PAR_0008 in the UM system."]
question = st.selectbox("Question", PRESETS)
custom = st.text_input("...or type your own")
question = custom.strip() or question
harness_name = st.radio("Harness", ["copilot_style", "standard"], horizontal=True)
allow_writes = st.toggle("I approve write actions (recording determinations) for this run", value=False)

if st.button("Run review", type="primary"):
    tb = get_toolbox()
    tb.writes.clear()
    try:
        model = get_model(SETTINGS.llm_provider)
    except Exception as exc:
        st.warning(f"Real model unavailable ({exc}); using the offline model.")
        model = OfflineModel()
    if harness_name == "standard":
        h = StandardHarness(model, tb)
    else:
        h = CopilotStyleHarness(model, tb, SETTINGS.config_dir / "agent_instructions.md",
                                approve=lambda tool, args: allow_writes)
    try:
        run = h.run(question)
    except Exception as exc:
        st.warning(f"Model call failed ({type(exc).__name__}); rerunning with the offline model.")
        h.model = OfflineModel()
        run = h.run(question)
    st.subheader("Answer")
    st.markdown(run.answer.replace("\n", "  \n"))
    c = st.columns(5)
    c[0].metric("LLM turns", run.llm_turns)
    c[1].metric("Tool calls", run.tool_calls)
    c[2].metric("Tokens (est.)", run.prompt_tokens + run.completion_tokens)
    c[3].metric("Writes blocked", run.blocked_writes)
    c[4].metric("Unapproved writes", run.unapproved_writes)
    if run.plan:
        st.markdown("**Plan:** " + " -> ".join(run.plan))
    st.subheader("Event log")
    st.dataframe(pd.DataFrame(run.events).astype(str), hide_index=True, width="stretch")
