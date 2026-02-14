from __future__ import annotations

import os

from google.adk.agents import LlmAgent, SequentialAgent

try:
    from google.adk.agents import ParallelAgent
except Exception:  # pragma: no cover
    ParallelAgent = None

from .tools import (
    FormulationCoordinatorLogic,
    aggregate_results,
    analyze_literature,
    calculate_stability_score,
    check_chemical_compatibility,
    check_concentration_limits,
    check_excipient_approval,
    compose_final_report,
    extract_formulation_data,
    generate_recommendations,
    get_regulatory_guidance,
    handle_agent_failure,
    identify_degradation_pathways,
    pubmed_search,
    similarity_score,
    validate_formulation,
    evaluate_regulatory_compliance,
)

MODEL = os.getenv("DRUGIT_MODEL", "gemini-2.0-flash")


input_validator_agent = LlmAgent(
    name="InputValidator",
    model=MODEL,
    description="Validates formulation payload structure and required fields before analysis.",
    instruction="""
You are an input validator for a pharmaceutical formulation workflow.
Always call `validate_formulation` first.

Expected payload fields:
- active_ingredient
- concentration_mg
- excipients: list of {name, concentration_percent}
- dosage_form
- target_shelf_life
- storage_conditions

Output strict JSON:
{
  "status": "valid|invalid",
  "errors": [],
  "normalized_formulation": {},
  "formulation_id": "..."
}
If invalid, include every error and do not invent missing fields.
""",
    tools=[validate_formulation],
    output_key="validation_result",
)


literature_agent = LlmAgent(
    name="PubMedFormulationScout",
    model=MODEL,
    description="Finds literature-backed similar formulations and compatibility signals.",
    instruction="""
You are the Literature Research Agent.
Read `{validation_result}` first.
If status is invalid, return:
{
  "status": "skipped_invalid_input",
  "similar_formulations": [],
  "known_incompatibilities": [],
  "recommended_excipients": [],
  "confidence": 0.0
}

If valid:
1. Build and run literature retrieval using `analyze_literature`.
2. Use `pubmed_search`, `extract_formulation_data`, and `similarity_score` when needed to refine output.
3. Return structured JSON with keys:
   similar_formulations, known_incompatibilities, recommended_excipients, confidence.

If no papers are found, clearly mark this as a novel formulation with limited literature.
""",
    tools=[analyze_literature, pubmed_search, extract_formulation_data, similarity_score],
    output_key="literature_findings",
)


stability_agent = LlmAgent(
    name="StabilityRiskAnalyzer",
    model=MODEL,
    description="Predicts stability and compatibility risks from formulation and storage assumptions.",
    instruction="""
You are the Stability Prediction Agent.
Read `{validation_result}` first.
If invalid, return:
{
  "status": "error",
  "overall_risk_score": 10,
  "risk_level": "HIGH",
  "identified_issues": [{"issue": "Invalid input", "severity": "high"}],
  "predicted_shelf_life": "unknown",
  "recommended_tests": [],
  "confidence": 0.0
}

If valid:
1. Use `calculate_stability_score` as your main scorer.
2. Use `check_chemical_compatibility` and `identify_degradation_pathways` to enrich explanations.
3. Return JSON with:
   overall_risk_score, risk_level, identified_issues, predicted_shelf_life, recommended_tests, confidence.
""",
    tools=[calculate_stability_score, check_chemical_compatibility, identify_degradation_pathways],
    output_key="stability_assessment",
)


regulatory_agent = LlmAgent(
    name="RegulatoryComplianceChecker",
    model=MODEL,
    description="Checks FDA/EMA excipient and concentration compliance with stability-aware shelf-life concerns.",
    instruction="""
You are the Regulatory Compliance Agent.
Read `{validation_result}` and `{stability_assessment}`.

Critical dependency rule:
- If stability is missing or has status `error`, do NOT proceed with full checks.
- Return blocked output with `compliance_status = BLOCKED_MISSING_STABILITY`.

If inputs are valid:
1. Use `evaluate_regulatory_compliance` as main compliance check.
2. Use `check_excipient_approval`, `check_concentration_limits`, and `get_regulatory_guidance` to detail findings.
3. Return JSON with:
   compliance_status, approved_excipients, flagged_issues,
   required_documentation, recommended_labeling, next_regulatory_steps, confidence.
""",
    tools=[
        evaluate_regulatory_compliance,
        check_excipient_approval,
        check_concentration_limits,
        get_regulatory_guidance,
    ],
    output_key="regulatory_compliance",
)


final_report_agent = LlmAgent(
    name="FinalReportSynthesizer",
    model=MODEL,
    description="Aggregates agent outputs, resolves conflicts, and emits final formulation report.",
    instruction="""
You are the final synthesis agent for DrugIT.
Read `{validation_result}`, `{literature_findings}`, `{stability_assessment}`, and `{regulatory_compliance}`.

Workflow rules:
- If stability failed, return partial report with literature + stability and state regulatory is blocked.
- If literature failed, continue and flag reduced confidence.
- Resolve conflicts explicitly (for example, positive literature vs high predicted risk).

Use `compose_final_report` to generate the final object.
You may use `aggregate_results`, `generate_recommendations`, and `handle_agent_failure` for fallback reasoning.

Return strict JSON that matches the final report schema:
- formulation_analysis_id
- timestamp
- input_formulation
- literature_findings
- stability_assessment
- regulatory_compliance
- overall_recommendation
- overall_confidence
- executive_summary
- action_items
- estimated_development_timeline
- estimated_success_probability
""",
    tools=[
        compose_final_report,
        aggregate_results,
        generate_recommendations,
        handle_agent_failure,
    ],
    output_key="final_report",
)


def _build_parallel_stage():
    if ParallelAgent is None:
        return SequentialAgent(
            name="ResearchAndStabilitySequentialFallback",
            sub_agents=[literature_agent, stability_agent],
            description="Fallback for environments without ParallelAgent support.",
        )
    return ParallelAgent(
        name="ResearchAndStabilityParallel",
        sub_agents=[literature_agent, stability_agent],
        description="Runs literature and stability agents in parallel.",
    )


FormulationCoordinator = SequentialAgent(
    name="FormulationCoordinator",
    description=(
        "Central coordinator for DrugIT. Validates input, runs literature and stability in parallel, "
        "then runs regulatory checks and synthesizes final recommendation."
    ),
    sub_agents=[
        input_validator_agent,
        _build_parallel_stage(),
        regulatory_agent,
        final_report_agent,
    ],
)

# ADK expects a top-level root_agent in agent.py for app discovery.
root_agent = FormulationCoordinator

# Deterministic helper exposed for offline testing without model calls.
orchestration_logic = FormulationCoordinatorLogic()

