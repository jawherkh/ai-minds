from __future__ import annotations

import os

from google.adk.agents import LlmAgent

from drugit_formulation_assistant.tools import pubmed_search

MODEL = os.getenv("DRUGIT_MODEL", "gemini-2.0-flash")

pubmed_formulation_scout_agent = LlmAgent(
    name="PubMedFormulationScout",
    model=MODEL,
    description="Sub-agent responsible for literature search against PubMed-style sources.",
    instruction="""
You are the literature search specialist.

1. Build a query using the active ingredient, dosage form, and excipients from the formulation provided by the coordinator.
2. Call `pubmed_search` with that query.
3. Return a JSON object with:
   - "status": "success", "no_results", or "error"
   - "query": the query you used
   - "papers": list of matching papers
""",
    tools=[pubmed_search],
    output_key="literature_findings",
)

