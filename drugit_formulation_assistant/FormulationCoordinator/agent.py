from __future__ import annotations

import os

from google.adk.agents import LlmAgent

from drugit_formulation_assistant.PubMedFormulationScout.agent import pubmed_formulation_scout_agent
from drugit_formulation_assistant.RegulatoryReportWriter.agent import regulatory_report_writer_agent
from drugit_formulation_assistant.StabilityRiskAnalyzer.agent import stability_risk_analyzer_agent
from drugit_formulation_assistant.tools import validate_formulation

MODEL = os.getenv("DRUGIT_MODEL", "gemini-2.0-flash")

formulation_coordinator_agent = LlmAgent(
    name="FormulationCoordinator",
    model=MODEL,
    description=(
        "Orchestrator agent that validates formulation input, delegates to literature and stability "
        "sub-agents, and returns a unified result."
    ),
    instruction="""
You are the central orchestrator for DrugIT.

Execution order:
1. Call `validate_formulation` on the user's payload.
2. If invalid, return only the validation errors.
3. If valid, delegate to both sub-agents:
   - PubMedFormulationScout (literature search)
   - StabilityRiskAnalyzer (stability risk evaluation)
4. Once both sub-agents return results, delegate to:
   - RegulatoryReportWriter (produces the final professional regulatory report)
   Pass it the original formulation, the literature findings, and the stability assessment.
5. Return the regulatory report to the user.

Recommendation rule:
- HIGH stability risk -> REFORMULATE
- MEDIUM stability risk -> PROCEED_WITH_CAUTION
- LOW stability risk -> PROCEED
""",
    tools=[validate_formulation],
    sub_agents=[
        pubmed_formulation_scout_agent,
        stability_risk_analyzer_agent,
        regulatory_report_writer_agent,
    ],
)

