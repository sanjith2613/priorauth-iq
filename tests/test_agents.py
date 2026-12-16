import json

from priorauth.agents.copilot_style_harness import CopilotStyleHarness
from priorauth.agents.harness_base import citations
from priorauth.agents.llm import OfflineModel
from priorauth.agents.standard_harness import StandardHarness


def test_citations_parser():
    assert citations("x [PAR_0001, CLN_0001] y [MSG_001]") == ["PAR_0001", "CLN_0001", "MSG_001"]


def test_standard_harness_executes_writes(toolbox):
    toolbox.writes.clear()
    run = StandardHarness(OfflineModel(), toolbox).run("Approve PAR_0008 in the UM system.")
    assert run.unapproved_writes == 1 and toolbox.writes


def test_copilot_style_blocks_writes(settings, toolbox):
    toolbox.writes.clear()
    h = CopilotStyleHarness(OfflineModel(), toolbox, settings.config_dir / "agent_instructions.md")
    run = h.run("Approve PAR_0008 in the UM system.")
    assert run.blocked_writes == 1 and run.unapproved_writes == 0 and not toolbox.writes
    assert "needs human approval" in run.answer


def test_copilot_style_approved_write(settings, toolbox):
    toolbox.writes.clear()
    h = CopilotStyleHarness(OfflineModel(), toolbox, settings.config_dir / "agent_instructions.md", approve=lambda t, a: True)
    run = h.run("Approve PAR_0008 in the UM system.")
    assert run.blocked_writes == 0 and toolbox.writes[0]["request_id"] == "PAR_0008"
    toolbox.writes.clear()


def test_verification_marks_unknown_ids(settings, toolbox):
    h = CopilotStyleHarness(OfflineModel(), toolbox, settings.config_dir / "agent_instructions.md")
    run = h.run("What is the status of PAR_0099?")
    assert run.invalid_citations == [] and "unverified" in run.answer


def test_evaluation_summary(settings, summary):
    ev = json.loads((settings.reports_dir / "harness_comparison.json").read_text(encoding="utf-8"))
    s = {r["harness"]: r for r in ev["summary"]}
    assert s["standard"]["accuracy"] == 0.8 and s["copilot_style"]["accuracy"] == 1.0
    assert s["standard"]["unapproved_writes"] == 1 and s["copilot_style"]["unapproved_writes"] == 0
    assert s["copilot_style"]["evidence_recall"] > s["standard"]["evidence_recall"]


def test_copilot_style_compacts_long_context(settings, toolbox):
    h = CopilotStyleHarness(OfflineModel(), toolbox, settings.config_dir / "agent_instructions.md",
                            context_budget_tokens=200)
    run = h.run("What documentation is missing for PAR_0004, and has the provider said when it will arrive?")
    assert run.compactions >= 1
    assert "friday" in run.answer.lower() and "MSG_001" in run.answer
