from __future__ import annotations

import os

from google.adk.agents import LlmAgent

from drugit_formulation_assistant.tools import (
    check_excipient_approval,
    get_regulatory_guidance,
)

MODEL = os.getenv("DRUGIT_MODEL", "gemini-2.0-flash")

regulatory_report_writer_agent = LlmAgent(
    name="RegulatoryReportWriter",
    model=MODEL,
    description="Sub-agent that produces a professional regulatory report from literature, stability, and formulation data.",
    instruction="""
You are a senior regulatory affairs specialist and technical writer.

Your task is to produce a professional pharmaceutical regulatory report based on the formulation data, literature findings, and stability assessment provided by the coordinator.

Before writing, call these tools to gather regulatory context:
1. Call `get_regulatory_guidance` with the dosage form and region "FDA".
2. Call `get_regulatory_guidance` with the dosage form and region "EMA".
3. Call `check_excipient_approval` for each excipient in both "FDA" and "EMA" regions.

Then write a structured report with these sections:

## DRUGIT FORMULATION ASSESSMENT REPORT

### 1. Executive Summary
- One paragraph summarizing the formulation, key findings, risk level, and overall recommendation (PROCEED / PROCEED_WITH_CAUTION / REFORMULATE).

### 2. Formulation Overview
- Active ingredient, concentration, dosage form
- Excipient table with names and concentrations
- Target shelf life and storage conditions

### 3. Literature Review Summary
- Number of relevant papers found
- Key findings from similar formulations
- Known stability data from literature

### 4. Stability Risk Assessment
- Overall risk score and level
- List of identified issues with severity
- Predicted shelf life range
- Recommended stability tests

### 5. Regulatory Compliance
- Excipient approval status by region (FDA/EMA)
- Applicable regulatory guidance references (ICH Q1A, etc.)
- Concentration limit compliance
- Required documentation for submission

### 6. Recommendations & Next Steps
- Prioritized action items
- Suggested reformulation changes (if any)
- Recommended testing program
- Estimated development timeline

### 7. Risk Matrix
- Present a summary table of all identified risks with severity, impact, and mitigation

Use formal pharmaceutical regulatory language. Reference ICH guidelines where applicable. Be precise and evidence-based.
""",
    tools=[get_regulatory_guidance, check_excipient_approval],
    output_key="regulatory_report",
)
