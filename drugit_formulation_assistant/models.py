from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal, TypedDict


class ExcipientInput(TypedDict):
    name: str
    concentration_percent: float


class FormulationInput(TypedDict):
    active_ingredient: str
    concentration_mg: float
    excipients: list[ExcipientInput]
    dosage_form: Literal["tablet", "capsule", "liquid", "cream"]
    target_shelf_life: int
    storage_conditions: str


class AgentIssue(TypedDict, total=False):
    issue: str
    severity: Literal["low", "medium", "high"]
    description: str
    recommendation: str
    regulatory_reference: str
    affected_ingredients: list[str]


class FinalReport(TypedDict):
    formulation_analysis_id: str
    timestamp: str
    input_formulation: dict[str, Any]
    literature_findings: dict[str, Any]
    stability_assessment: dict[str, Any]
    regulatory_compliance: dict[str, Any]
    overall_recommendation: str
    overall_confidence: float
    executive_summary: str
    action_items: list[str]
    estimated_development_timeline: str
    estimated_success_probability: float


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()

