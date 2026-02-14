from __future__ import annotations

import os

from google.adk.agents import LlmAgent

from drugit_formulation_assistant.tools import calculate_stability_score

MODEL = os.getenv("DRUGIT_MODEL", "gemini-2.0-flash")

stability_risk_analyzer_agent = LlmAgent(
    name="StabilityRiskAnalyzer",
    model=MODEL,
    description="Sub-agent responsible for stability risk evaluation of the formulation.",
    instruction="""
You are the stability review specialist.

1. Using the formulation data provided by the coordinator, call `calculate_stability_score` with the formulation, storage conditions, and target shelf life.
2. Return a JSON object with:
   - "overall_risk_score": 0-10
   - "risk_level": "LOW", "MEDIUM", or "HIGH"
   - "identified_issues": list of issues found
   - "predicted_shelf_life": predicted shelf life string
   - "recommended_tests": list of recommended tests
   - "confidence": 0.0-1.0
""",
    tools=[calculate_stability_score],
    output_key="stability_assessment",
)
