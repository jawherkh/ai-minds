from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from typing import Any

from .models import FinalReport, utc_now_iso

ALLOWED_DOSAGE_FORMS = {"tablet", "capsule", "liquid", "cream"}
ALLOWED_STORAGE_CONDITIONS = {
    "room temp",
    "refrigerated",
    "frozen",
    "25c/60% rh",
    "40c/75% rh",
    "20-25c",
}
CHEMICAL_NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ,().-]{1,79}$")


@dataclass(frozen=True)
class LiteraturePaper:
    source: str
    year: int
    doi: str
    active_ingredient: str
    dosage_form: str
    excipients: list[str]
    concentration_mg: float
    reported_stability: str
    issues: list[str]
    abstract: str


PAPER_DB: list[LiteraturePaper] = [
    LiteraturePaper(
        source="J Pharm Sci 2022;111(5):1234-1240",
        year=2022,
        doi="10.1016/j.xphs.2022.02.011",
        active_ingredient="Ibuprofen",
        dosage_form="tablet",
        excipients=["Microcrystalline cellulose", "Magnesium stearate", "Povidone"],
        concentration_mg=200,
        reported_stability="24 months at 25C/60% RH",
        issues=["Slight discoloration after 18 months in high humidity"],
        abstract=(
            "Formulation development of ibuprofen immediate-release tablets with MCC and "
            "magnesium stearate; long-term stability was acceptable with minor discoloration."
        ),
    ),
    LiteraturePaper(
        source="Int J Pharm 2021;604:120765",
        year=2021,
        doi="10.1016/j.ijpharm.2021.120765",
        active_ingredient="Ibuprofen",
        dosage_form="tablet",
        excipients=["Lactose monohydrate", "Sodium stearyl fumarate", "Croscarmellose sodium"],
        concentration_mg=400,
        reported_stability="18-24 months at 25C/60% RH",
        issues=["Tablet hardness drift during accelerated storage"],
        abstract=(
            "Comparative study of lubricant systems in ibuprofen tablets showed better "
            "color stability with sodium stearyl fumarate than magnesium stearate."
        ),
    ),
    LiteraturePaper(
        source="Eur J Pharm Biopharm 2019;140:45-53",
        year=2019,
        doi="10.1016/j.ejpb.2019.04.003",
        active_ingredient="Paracetamol",
        dosage_form="tablet",
        excipients=["Microcrystalline cellulose", "Povidone", "Magnesium stearate"],
        concentration_mg=500,
        reported_stability="36 months at 25C/60% RH",
        issues=[],
        abstract=(
            "Paracetamol tablet compatibility and long-term stability in standard oral "
            "solid dosage conditions were reported with no major incompatibility."
        ),
    ),
]


COMPATIBILITY_DB: dict[tuple[str, str], dict[str, str]] = {
    ("ibuprofen", "magnesium stearate"): {
        "severity": "medium",
        "description": "May increase discoloration under humid conditions.",
        "recommendation": "Consider sodium stearyl fumarate for humidity-sensitive products.",
    },
    ("ibuprofen", "lactose monohydrate"): {
        "severity": "low",
        "description": "Generally compatible; monitor moisture uptake.",
        "recommendation": "Use moisture barrier packaging and routine water activity checks.",
    },
}

DEGRADATION_PATHWAYS: dict[str, list[str]] = {
    "ibuprofen": [
        "Oxidative degradation under elevated temperature and oxygen exposure",
        "Moisture-driven physical instability leading to discoloration risk",
    ],
    "paracetamol": [
        "Hydrolytic and oxidative degradation in high humidity and heat",
        "Color change risk in presence of trace oxidants",
    ],
}

HYGROSCOPIC_EXCIPIENTS = {"microcrystalline cellulose", "lactose monohydrate", "povidone"}

EXCIPIENT_APPROVALS = {
    "FDA": {
        "microcrystalline cellulose",
        "magnesium stearate",
        "croscarmellose sodium",
        "povidone",
        "sodium stearyl fumarate",
        "lactose monohydrate",
    },
    "EMA": {
        "microcrystalline cellulose",
        "magnesium stearate",
        "croscarmellose sodium",
        "povidone",
        "sodium stearyl fumarate",
        "lactose monohydrate",
    },
}

INGREDIENT_LIMITS_MG = {
    "ibuprofen": {"min": 50.0, "max": 800.0},
    "paracetamol": {"min": 80.0, "max": 1000.0},
}

REGULATORY_GUIDANCE = {
    ("tablet", "FDA"): {
        "stability_reference": "ICH Q1A(R2) Stability Testing of New Drug Substances and Products",
        "labeling_note": "Include controlled room temperature storage statement.",
    },
    ("tablet", "EMA"): {
        "stability_reference": "EMA/CHMP/ICH/2736/99 (Q1A R2)",
        "labeling_note": "Shelf-life claim must align with long-term stability evidence.",
    },
    ("capsule", "FDA"): {
        "stability_reference": "ICH Q1A(R2)",
        "labeling_note": "Monitor shell moisture and brittleness in accelerated studies.",
    },
    ("capsule", "EMA"): {
        "stability_reference": "EMA/CHMP/QWP/708282/2018",
        "labeling_note": "Include temperature/humidity excursion handling guidance.",
    },
}


def _slug(value: str) -> str:
    return re.sub(r"\s+", " ", value.strip()).lower()


def _title(value: str) -> str:
    return re.sub(r"\s+", " ", value.strip()).title()


def _parse_formulation(formulation_data: Any) -> dict[str, Any]:
    if isinstance(formulation_data, str):
        return json.loads(formulation_data)
    if isinstance(formulation_data, dict):
        return formulation_data
    raise TypeError("Formulation must be a JSON object or JSON string.")


def validate_formulation(formulation_data: str) -> dict[str, Any]:
    """Validate formulation payload and normalize fields for downstream agents.

    Args:
        formulation_data: JSON string with keys: active_ingredient, concentration_mg, excipients, dosage_form, target_shelf_life, storage_conditions.
    """

    errors: list[str] = []
    normalized: dict[str, Any] = {}

    try:
        payload = _parse_formulation(formulation_data)
    except Exception as exc:  # noqa: BLE001
        return {"status": "invalid", "errors": [f"Unable to parse formulation: {exc}"]}

    required_fields = {
        "active_ingredient",
        "concentration_mg",
        "excipients",
        "dosage_form",
        "target_shelf_life",
        "storage_conditions",
    }
    missing = [field for field in required_fields if field not in payload]
    if missing:
        errors.append(f"Missing required fields: {', '.join(sorted(missing))}")

    active = str(payload.get("active_ingredient", "")).strip()
    if not active or not CHEMICAL_NAME_PATTERN.match(active):
        errors.append("Invalid active_ingredient. Use a valid chemical name (2-80 chars).")
    else:
        normalized["active_ingredient"] = _title(active)

    try:
        concentration_mg = float(payload.get("concentration_mg"))
        if concentration_mg <= 0 or concentration_mg > 5000:
            raise ValueError
        normalized["concentration_mg"] = concentration_mg
    except Exception:  # noqa: BLE001
        errors.append("concentration_mg must be a float between 0 and 5000.")

    dosage_form = _slug(str(payload.get("dosage_form", "")))
    if dosage_form not in ALLOWED_DOSAGE_FORMS:
        errors.append(f"dosage_form must be one of: {', '.join(sorted(ALLOWED_DOSAGE_FORMS))}.")
    else:
        normalized["dosage_form"] = dosage_form

    try:
        target_shelf_life = int(payload.get("target_shelf_life"))
        if target_shelf_life <= 0 or target_shelf_life > 60:
            raise ValueError
        normalized["target_shelf_life"] = target_shelf_life
    except Exception:  # noqa: BLE001
        errors.append("target_shelf_life must be an integer between 1 and 60 months.")

    storage = _slug(str(payload.get("storage_conditions", "")))
    if storage not in ALLOWED_STORAGE_CONDITIONS:
        errors.append(
            "storage_conditions must be one of: "
            + ", ".join(sorted(ALLOWED_STORAGE_CONDITIONS))
            + "."
        )
    else:
        normalized["storage_conditions"] = storage

    excipients_in = payload.get("excipients")
    parsed_excipients: list[dict[str, Any]] = []
    if not isinstance(excipients_in, list) or not excipients_in:
        errors.append("excipients must be a non-empty list.")
    else:
        concentration_sum = 0.0
        for idx, excipient in enumerate(excipients_in):
            if not isinstance(excipient, dict):
                errors.append(f"excipients[{idx}] must be an object.")
                continue
            raw_name = str(excipient.get("name", "")).strip()
            if not raw_name or not CHEMICAL_NAME_PATTERN.match(raw_name):
                errors.append(f"excipients[{idx}].name is invalid.")
                continue
            try:
                percent = float(excipient.get("concentration_percent"))
                if percent <= 0 or percent > 100:
                    raise ValueError
            except Exception:  # noqa: BLE001
                errors.append(f"excipients[{idx}].concentration_percent must be in (0, 100].")
                continue
            concentration_sum += percent
            parsed_excipients.append(
                {"name": _title(raw_name), "concentration_percent": round(percent, 4)}
            )

        if concentration_sum > 100:
            errors.append("Total excipient concentration_percent cannot exceed 100.")

    if parsed_excipients:
        normalized["excipients"] = parsed_excipients

    formulation_id_seed = json.dumps(normalized, sort_keys=True)
    formulation_id = "FA-" + hashlib.sha1(formulation_id_seed.encode("utf-8")).hexdigest()[:10].upper()

    return {
        "status": "valid" if not errors else "invalid",
        "errors": errors,
        "normalized_formulation": normalized if not errors else {},
        "formulation_id": formulation_id,
        "timestamp": utc_now_iso(),
    }


def pubmed_search(query: str, max_results: int = 20, years_back: int = 10) -> dict[str, Any]:
    """Search a local PubMed-like index for formulation papers."""

    if max_results <= 0:
        return {"status": "error", "error_message": "max_results must be positive."}
    query_lc = query.lower()
    if "simulate_rate_limit" in query_lc:
        return {"status": "rate_limited", "error_message": "Simulated rate limit hit. Retry later."}

    current_year = 2026
    min_year = current_year - years_back
    matches: list[dict[str, Any]] = []
    for paper in PAPER_DB:
        haystack = " ".join(
            [
                paper.source,
                paper.abstract,
                paper.active_ingredient,
                paper.dosage_form,
                " ".join(paper.excipients),
            ]
        ).lower()
        if paper.year < min_year:
            continue
        if all(token in haystack for token in query_lc.replace('"', "").split() if len(token) > 2):
            matches.append(
                {
                    "source": paper.source,
                    "year": paper.year,
                    "doi": paper.doi,
                    "abstract": paper.abstract,
                    "formulation": {
                        "active_ingredient": paper.active_ingredient,
                        "concentration_mg": paper.concentration_mg,
                        "excipients": [
                            {"name": name, "concentration_percent": round(100 / len(paper.excipients), 2)}
                            for name in paper.excipients
                        ],
                        "dosage_form": paper.dosage_form,
                        "storage_conditions": "25C/60% RH",
                        "target_shelf_life": 24,
                    },
                    "reported_stability": paper.reported_stability,
                    "issues": paper.issues,
                }
            )
    if not matches:
        return {"status": "no_results", "papers": []}
    return {"status": "success", "papers": matches[:max_results]}


def extract_formulation_data(paper_text: str) -> dict[str, Any]:
    """Extract formulation attributes from paper text or source citation."""

    paper_text_lc = paper_text.lower()
    for paper in PAPER_DB:
        if (
            paper_text_lc in paper.source.lower()
            or paper.source.lower() in paper_text_lc
            or paper_text_lc in paper.abstract.lower()
            or paper.abstract.lower() in paper_text_lc
        ):
            return {
                "status": "success",
                "source": paper.source,
                "doi": paper.doi,
                "formulation": {
                    "active_ingredient": paper.active_ingredient,
                    "concentration_mg": paper.concentration_mg,
                    "dosage_form": paper.dosage_form,
                    "excipients": paper.excipients,
                },
                "reported_stability": paper.reported_stability,
                "issues": paper.issues,
            }
    return {
        "status": "manual_review_required",
        "message": "Could not extract structured data; return raw abstract for manual review.",
    }


def _excipient_name_set(formulation: dict[str, Any]) -> set[str]:
    result: set[str] = set()
    for exc in formulation.get("excipients", []):
        if isinstance(exc, dict):
            name = exc.get("name")
        else:
            name = exc
        if name:
            result.add(_slug(str(name)))
    return result


def similarity_score(formulation_a: dict[str, Any], formulation_b: dict[str, Any]) -> dict[str, Any]:
    """Compute similarity score between two formulations."""

    if not formulation_a or not formulation_b:
        return {"status": "error", "error_message": "Both formulation_a and formulation_b are required."}

    score = 0.0
    details: list[str] = []

    active_a = _slug(str(formulation_a.get("active_ingredient", "")))
    active_b = _slug(str(formulation_b.get("active_ingredient", "")))
    if active_a and active_a == active_b:
        score += 0.4
        details.append("Active ingredient matched.")

    form_a = _slug(str(formulation_a.get("dosage_form", "")))
    form_b = _slug(str(formulation_b.get("dosage_form", "")))
    if form_a and form_a == form_b:
        score += 0.2
        details.append("Dosage form matched.")

    exc_a = _excipient_name_set(formulation_a)
    exc_b = _excipient_name_set(formulation_b)
    if exc_a and exc_b:
        intersection = len(exc_a.intersection(exc_b))
        union = len(exc_a.union(exc_b))
        jaccard = intersection / union if union else 0.0
        score += 0.3 * jaccard
        details.append(f"Excipient overlap: {intersection}/{union}.")

    conc_a = formulation_a.get("concentration_mg")
    conc_b = formulation_b.get("concentration_mg")
    if isinstance(conc_a, (int, float)) and isinstance(conc_b, (int, float)):
        conc_delta = abs(float(conc_a) - float(conc_b))
        if conc_delta <= 50:
            score += 0.1
            details.append("Strength is within +/-50 mg.")
        elif conc_delta <= 150:
            score += 0.05
            details.append("Strength is within +/-150 mg.")

    return {"status": "success", "score": round(min(score, 1.0), 4), "details": details}


def build_pubmed_query(
    active_ingredient: str, dosage_form: str, excipients: list[str] | None = None
) -> dict[str, Any]:
    """Build canonical literature query for formulation and stability topics."""

    excipient_clause = ""
    if excipients:
        joined = " OR ".join(f'"{x}"' for x in excipients[:4])
        excipient_clause = f" AND ({joined})"
    query = (
        f'"{active_ingredient}" AND "{dosage_form}" AND ("formulation" OR "stability")'
        f"{excipient_clause}"
    )
    return {"query": query}


def analyze_literature(formulation: dict[str, Any], max_papers: int = 20) -> dict[str, Any]:
    """Search and rank similar formulations from literature."""

    if not formulation:
        return {"status": "error", "message": "Missing formulation input."}
    active = str(formulation.get("active_ingredient", "")).strip()
    dosage_form = str(formulation.get("dosage_form", "")).strip()
    excipients = [exc.get("name", "") for exc in formulation.get("excipients", []) if isinstance(exc, dict)]

    query = build_pubmed_query(active, dosage_form, excipients).get("query", "")
    search_result = pubmed_search(query=query, max_results=max_papers)
    if search_result.get("status") == "rate_limited":
        return {
            "status": "partial",
            "similar_formulations": [],
            "known_incompatibilities": [],
            "recommended_excipients": [],
            "confidence": 0.3,
            "notes": ["PubMed API rate limit simulated; retry required."],
        }
    if search_result.get("status") != "success":
        return {
            "status": "novel_formulation",
            "similar_formulations": [],
            "known_incompatibilities": [],
            "recommended_excipients": [],
            "confidence": 0.2,
            "notes": ["No papers found. Novel formulation or limited literature coverage."],
        }

    candidates: list[dict[str, Any]] = []
    for paper in search_result.get("papers", []):
        extracted = extract_formulation_data(paper.get("source", ""))
        paper_formulation = extracted.get("formulation") or paper.get("formulation", {})
        similarity = similarity_score(formulation, paper_formulation)
        score = float(similarity.get("score", 0.0))
        candidate = {
            "source": paper.get("source"),
            "formulation": paper_formulation,
            "similarity_score": score,
            "reported_stability": paper.get("reported_stability"),
            "issues": paper.get("issues", []),
            "doi": paper.get("doi"),
        }
        candidates.append(candidate)

    candidates.sort(key=lambda item: item["similarity_score"], reverse=True)
    similar_formulations = [c for c in candidates if c["similarity_score"] >= 0.7][:5]
    if not similar_formulations:
        similar_formulations = candidates[:5]

    known_incompatibilities: list[str] = []
    active_slug = _slug(active)
    for excipient in excipients:
        key = tuple(sorted((active_slug, _slug(excipient))))
        if key in COMPATIBILITY_DB:
            desc = COMPATIBILITY_DB[key]["description"]
            known_incompatibilities.append(f"{active} + {excipient}: {desc}")

    recommended_excipients: list[str] = []
    source_excipients = {
        _slug(name): name
        for item in similar_formulations
        for name in _excipient_name_set(item["formulation"])
    }
    current_excipients = {_slug(name) for name in excipients}
    for exc_slug, original in source_excipients.items():
        if exc_slug not in current_excipients:
            recommended_excipients.append(_title(original))
    recommended_excipients = sorted(set(recommended_excipients))[:5]

    avg_score = (
        sum(item["similarity_score"] for item in similar_formulations) / len(similar_formulations)
        if similar_formulations
        else 0.0
    )
    confidence = round(min(0.95, 0.45 + avg_score * 0.5), 2)

    return {
        "status": "success",
        "similar_formulations": similar_formulations,
        "known_incompatibilities": known_incompatibilities,
        "recommended_excipients": recommended_excipients,
        "confidence": confidence,
    }


def check_chemical_compatibility(ingredient_a: str, ingredient_b: str) -> dict[str, Any]:
    """Check known compatibility profile for ingredient pair."""

    pair_key = tuple(sorted((_slug(ingredient_a), _slug(ingredient_b))))
    record = COMPATIBILITY_DB.get(pair_key)
    if not record:
        return {
            "status": "unknown",
            "ingredient_a": ingredient_a,
            "ingredient_b": ingredient_b,
            "message": "No direct incompatibility found in local knowledge base.",
        }
    return {
        "status": "known",
        "ingredient_a": ingredient_a,
        "ingredient_b": ingredient_b,
        **record,
    }


def identify_degradation_pathways(active_ingredient: str) -> dict[str, Any]:
    """Return known degradation pathways for the active ingredient."""

    pathways = DEGRADATION_PATHWAYS.get(_slug(active_ingredient), [])
    if not pathways:
        return {
            "status": "limited_data",
            "pathways": [],
            "message": "No curated degradation pathways found; use conservative assumptions.",
        }
    return {"status": "success", "pathways": pathways}


def _parse_humidity(storage_conditions: str) -> int:
    match = re.search(r"(\d+)\s*%\s*rh", storage_conditions.lower())
    return int(match.group(1)) if match else 60


def calculate_stability_score(
    formulation: str, storage_conditions: str | None = None, target_shelf_life: int | None = None
) -> dict[str, Any]:
    """Predict stability risk score (0-10) from compatibility and storage heuristics.

    Args:
        formulation: JSON string with keys: active_ingredient, concentration_mg, excipients, dosage_form, target_shelf_life, storage_conditions.
        storage_conditions: Optional storage condition override.
        target_shelf_life: Optional target shelf life in months override.
    """

    parsed = _parse_formulation(formulation)

    if not parsed:
        return {
            "status": "error",
            "overall_risk_score": 10,
            "risk_level": "HIGH",
            "identified_issues": [
                {
                    "issue": "Missing formulation",
                    "severity": "high",
                    "description": "Cannot score stability without formulation details.",
                    "recommendation": "Provide full formulation payload for analysis.",
                }
            ],
            "confidence": 0.2,
        }

    active = str(parsed.get("active_ingredient", ""))
    excipients = parsed.get("excipients", [])
    storage = storage_conditions or str(parsed.get("storage_conditions", "25C/60% RH"))
    target_life = int(target_shelf_life or parsed.get("target_shelf_life", 24))

    risk = 0
    issues: list[dict[str, Any]] = []
    active_slug = _slug(active)

    if active_slug not in DEGRADATION_PATHWAYS:
        issues.append(
            {
                "issue": "Unknown ingredient",
                "severity": "medium",
                "description": f"Limited degradation data for {active}.",
                "recommendation": "Run full forced-degradation studies and expert review.",
            }
        )
        risk += 3

    for exc in excipients:
        exc_name = exc.get("name", "") if isinstance(exc, dict) else str(exc)
        check = check_chemical_compatibility(active, exc_name)
        if check.get("status") == "known":
            severity = check.get("severity", "low")
            issues.append(
                {
                    "issue": "Chemical compatibility",
                    "severity": severity,
                    "description": check.get("description"),
                    "affected_ingredients": [active, exc_name],
                    "recommendation": check.get("recommendation"),
                }
            )
            risk += {"low": 1, "medium": 2, "high": 3}.get(severity, 1)

        if _slug(exc_name) in HYGROSCOPIC_EXCIPIENTS and _parse_humidity(storage) >= 60:
            issues.append(
                {
                    "issue": "Moisture sensitivity",
                    "severity": "low",
                    "description": f"{exc_name} may absorb moisture under {storage}.",
                    "recommendation": "Use moisture barrier packaging and monitor water activity.",
                }
            )
            risk += 1

    if _parse_humidity(storage) >= 75:
        risk += 2
        issues.append(
            {
                "issue": "Aggressive storage condition",
                "severity": "medium",
                "description": f"Storage condition {storage} is high humidity for long-term claim.",
                "recommendation": "Use accelerated studies only; long-term claim should rely on 25C/60% RH.",
            }
        )

    predicted_min, predicted_max = (18, 24)
    if active_slug == "paracetamol":
        predicted_min, predicted_max = (24, 36)
    if risk >= 7:
        predicted_min, predicted_max = (6, 12)
    elif risk >= 4:
        predicted_min, predicted_max = (18, 24)

    if target_life > predicted_max:
        issues.append(
            {
                "issue": "Target shelf life gap",
                "severity": "medium",
                "description": f"Target shelf life {target_life} months exceeds predicted {predicted_max} months.",
                "recommendation": "Reformulate or gather additional long-term stability evidence.",
            }
        )
        risk += 1

    risk = max(0, min(10, risk))
    if risk <= 3:
        risk_level = "LOW"
    elif risk <= 6:
        risk_level = "MEDIUM"
    else:
        risk_level = "HIGH"

    recommended_tests = ["Accelerated stability (40C/75% RH, 6 months)"]
    if any("Moisture" in issue.get("issue", "") for issue in issues):
        recommended_tests.append("Moisture content and water activity testing")
    if any("Chemical compatibility" == issue.get("issue") for issue in issues):
        recommended_tests.append("Assay and impurity profiling over time")
    recommended_tests.append("Long-term stability (25C/60% RH)")

    confidence = round(max(0.25, 0.9 - (risk * 0.06)), 2)
    return {
        "status": "success",
        "overall_risk_score": risk,
        "risk_level": risk_level,
        "identified_issues": issues,
        "predicted_shelf_life": f"{predicted_min}-{predicted_max} months",
        "recommended_tests": recommended_tests,
        "confidence": confidence,
    }


def check_excipient_approval(excipient: str, region: str) -> dict[str, Any]:
    """Check whether an excipient is approved in a target region."""

    region_key = region.upper()
    approved_set = EXCIPIENT_APPROVALS.get(region_key)
    if approved_set is None:
        return {
            "status": "unknown_region",
            "region": region_key,
            "approved": False,
            "message": "Region not supported in local regulatory index.",
        }
    approved = _slug(excipient) in approved_set
    return {
        "status": "success",
        "region": region_key,
        "excipient": excipient,
        "approved": approved,
    }


def check_concentration_limits(ingredient: str, concentration: float) -> dict[str, Any]:
    """Check concentration against curated active ingredient limits (mg)."""

    limits = INGREDIENT_LIMITS_MG.get(_slug(ingredient))
    if not limits:
        return {
            "status": "manual_review_required",
            "within_limit": False,
            "message": f"No local limit data for {ingredient}.",
        }
    within_limit = limits["min"] <= concentration <= limits["max"]
    return {
        "status": "success",
        "ingredient": ingredient,
        "within_limit": within_limit,
        "min_mg": limits["min"],
        "max_mg": limits["max"],
    }


def get_regulatory_guidance(dosage_form: str, region: str) -> dict[str, Any]:
    """Fetch dosage-form specific regulatory guidance references."""

    key = (_slug(dosage_form), region.upper())
    guidance = REGULATORY_GUIDANCE.get(key)
    if not guidance:
        return {
            "status": "limited_guidance",
            "region": region.upper(),
            "dosage_form": dosage_form,
            "message": "No specific local guidance found; default to ICH Q1A(R2) and cGMP.",
        }
    return {"status": "success", "region": region.upper(), "dosage_form": dosage_form, **guidance}


def _parse_shelf_life_upper_bound(predicted_shelf_life: str) -> int:
    numbers = [int(value) for value in re.findall(r"\d+", predicted_shelf_life)]
    if not numbers:
        return 0
    return max(numbers)


def evaluate_regulatory_compliance(
    formulation: dict[str, Any],
    stability_results: dict[str, Any],
    target_regions: list[str] | None = None,
    product_type: str = "OTC",
) -> dict[str, Any]:
    """Generate FDA/EMA-oriented compliance assessment from formulation and stability output."""

    regions = [region.upper() for region in (target_regions or ["FDA", "EMA"])]
    if not formulation:
        return {
            "compliance_status": "INSUFFICIENT_DATA",
            "flagged_issues": [
                {
                    "issue": "Missing formulation",
                    "severity": "high",
                    "description": "Formulation payload is required for compliance checking.",
                    "recommendation": "Provide full formulation composition and concentrations.",
                }
            ],
            "confidence": 0.2,
        }
    if not stability_results or stability_results.get("status") == "error":
        return {
            "compliance_status": "BLOCKED_MISSING_STABILITY",
            "flagged_issues": [
                {
                    "issue": "Stability dependency",
                    "severity": "high",
                    "description": "Regulatory assessment requires stability results.",
                    "recommendation": "Run stability analysis before regulatory review.",
                }
            ],
            "confidence": 0.25,
        }

    excipients = formulation.get("excipients", [])
    approved_excipients: dict[str, list[str]] = {region: [] for region in regions}
    flagged_issues: list[dict[str, Any]] = []

    for exc in excipients:
        exc_name = exc.get("name", "") if isinstance(exc, dict) else str(exc)
        for region in regions:
            approval = check_excipient_approval(exc_name, region)
            if approval.get("approved"):
                approved_excipients[region].append(exc_name)
            else:
                flagged_issues.append(
                    {
                        "issue": "Excipient approval",
                        "severity": "high",
                        "description": f"{exc_name} is not currently verified as approved in {region}.",
                        "recommendation": "Confirm status using official inactive ingredient databases.",
                    }
                )

    concentration_check = check_concentration_limits(
        formulation.get("active_ingredient", ""), float(formulation.get("concentration_mg", 0.0))
    )
    if concentration_check.get("status") == "manual_review_required":
        flagged_issues.append(
            {
                "issue": "Concentration limits",
                "severity": "medium",
                "description": concentration_check.get("message", "Limit data unavailable."),
                "recommendation": "Perform manual monograph and guideline verification.",
            }
        )
    elif not concentration_check.get("within_limit", False):
        flagged_issues.append(
            {
                "issue": "Concentration limits",
                "severity": "high",
                "description": (
                    f"Concentration {formulation.get('concentration_mg')} mg is outside "
                    f"{concentration_check.get('min_mg')}-{concentration_check.get('max_mg')} mg."
                ),
                "recommendation": "Adjust active strength or justify clinically in submission.",
            }
        )

    predicted_upper = _parse_shelf_life_upper_bound(str(stability_results.get("predicted_shelf_life", "")))
    target_life = int(formulation.get("target_shelf_life", 0) or 0)
    if predicted_upper and target_life > predicted_upper:
        flagged_issues.append(
            {
                "issue": "Shelf life claim",
                "severity": "medium",
                "description": (
                    f"Stability data supports up to {predicted_upper} months, but target is {target_life} months."
                ),
                "recommendation": (
                    f"Either extend stability studies or reduce shelf life claim to {predicted_upper} months."
                ),
                "regulatory_reference": "ICH Q1A(R2) Stability Testing",
            }
        )

    guidance_refs = [get_regulatory_guidance(formulation.get("dosage_form", ""), region) for region in regions]
    required_documentation = [
        "Stability study protocol and results",
        "Excipient certificates of analysis",
        "Manufacturing process validation",
    ]
    if product_type.lower() == "prescription":
        required_documentation.append("Clinical justification for dosage strength")

    recommended_labeling = {
        "storage": "Store at 20-25C (68-77F); excursions permitted to 15-30C",
        "shelf_life": f"{min(target_life, predicted_upper) if predicted_upper else target_life} months",
        "warnings": "Protect from moisture",
    }

    status = "COMPLIANT"
    if any(issue["severity"] == "high" for issue in flagged_issues):
        status = "NON_COMPLIANT"
    elif flagged_issues:
        status = "COMPLIANT_WITH_CONCERNS"

    return {
        "compliance_status": status,
        "approved_excipients": approved_excipients,
        "flagged_issues": flagged_issues,
        "required_documentation": required_documentation,
        "recommended_labeling": recommended_labeling,
        "guidance": guidance_refs,
        "next_regulatory_steps": [
            "Conduct long-term stability study (25C/60% RH) to support proposed shelf life",
            "Compile CMC documentation package for submission",
            "Run gap analysis against current cGMP requirements",
        ],
        "confidence": 0.88 if status != "NON_COMPLIANT" else 0.72,
    }


def handle_agent_failure(agent_name: str, error: str) -> dict[str, Any]:
    """Return orchestrator recovery action for failed agent execution."""

    name = _slug(agent_name)
    if "stability" in name:
        return {
            "agent": agent_name,
            "severity": "critical",
            "recovery_action": "STOP_REGULATORY_AND_RETURN_PARTIAL_RESULTS",
            "message": f"{agent_name} failed: {error}",
        }
    if "literature" in name or "pubmed" in name:
        return {
            "agent": agent_name,
            "severity": "warning",
            "recovery_action": "CONTINUE_WITHOUT_LITERATURE",
            "message": f"{agent_name} failed: {error}",
        }
    return {
        "agent": agent_name,
        "severity": "warning",
        "recovery_action": "RETURN_PARTIAL_RESULTS",
        "message": f"{agent_name} failed: {error}",
    }


def aggregate_results(
    lit_results: dict[str, Any], stab_results: dict[str, Any], reg_results: dict[str, Any]
) -> dict[str, Any]:
    """Combine literature, stability, and regulatory outputs into consolidated assessment."""

    lit_conf = float(lit_results.get("confidence", 0.0) or 0.0)
    stab_conf = float(stab_results.get("confidence", 0.0) or 0.0)
    reg_conf = float(reg_results.get("confidence", 0.0) or 0.0)

    conflict_flags: list[str] = []
    lit_positive = bool(lit_results.get("similar_formulations"))
    stab_high_risk = str(stab_results.get("risk_level", "")).upper() == "HIGH"
    if lit_positive and stab_high_risk:
        conflict_flags.append(
            "Literature contains similar formulations, but model predicts high stability risk."
        )

    weighted_conf = round((lit_conf * 0.25) + (stab_conf * 0.4) + (reg_conf * 0.35), 2)
    weighted_conf = max(0.0, min(1.0, weighted_conf))
    overall_recommendation = "PROCEED"
    if stab_high_risk or str(reg_results.get("compliance_status", "")).upper() == "NON_COMPLIANT":
        overall_recommendation = "REFORMULATE"
    elif str(stab_results.get("risk_level", "")).upper() == "MEDIUM" or conflict_flags:
        overall_recommendation = "PROCEED_WITH_CAUTION"

    return {
        "literature_findings": lit_results,
        "stability_assessment": stab_results,
        "regulatory_compliance": reg_results,
        "overall_recommendation": overall_recommendation,
        "overall_confidence": weighted_conf,
        "conflicts": conflict_flags,
    }


def generate_recommendations(aggregated_data: dict[str, Any]) -> list[str]:
    """Create actionable next steps from aggregated findings."""

    recommendations: list[str] = []
    stability = aggregated_data.get("stability_assessment", {})
    regulatory = aggregated_data.get("regulatory_compliance", {})

    for issue in stability.get("identified_issues", []):
        recommendation = issue.get("recommendation")
        if recommendation:
            recommendations.append(str(recommendation))

    for issue in regulatory.get("flagged_issues", []):
        recommendation = issue.get("recommendation")
        if recommendation:
            recommendations.append(str(recommendation))

    if aggregated_data.get("overall_recommendation") == "PROCEED":
        recommendations.append("Proceed to pilot-scale batch and confirmatory stability studies.")
    elif aggregated_data.get("overall_recommendation") == "REFORMULATE":
        recommendations.append("Reformulate and rerun compatibility and accelerated stability tests.")

    deduped: list[str] = []
    seen: set[str] = set()
    for item in recommendations:
        clean = item.strip()
        key = clean.lower()
        if clean and key not in seen:
            deduped.append(clean)
            seen.add(key)
    return deduped[:8]


def compose_final_report(
    formulation: dict[str, Any],
    literature_findings: dict[str, Any],
    stability_assessment: dict[str, Any],
    regulatory_compliance: dict[str, Any],
    formulation_id: str | None = None,
) -> FinalReport:
    """Create final report object matching target schema."""

    aggregated = aggregate_results(literature_findings, stability_assessment, regulatory_compliance)
    action_items = [f"{idx + 1}. {value}" for idx, value in enumerate(generate_recommendations(aggregated))]

    risk_level = str(stability_assessment.get("risk_level", "UNKNOWN")).upper()
    compliance_status = str(regulatory_compliance.get("compliance_status", "UNKNOWN")).upper()
    executive_summary = (
        f"Formulation assessed with risk level {risk_level} and compliance status {compliance_status}. "
        f"Overall recommendation is {aggregated['overall_recommendation']}."
    )

    report_id = formulation_id or "FA-" + hashlib.sha1(
        json.dumps(formulation, sort_keys=True).encode("utf-8")
    ).hexdigest()[:10].upper()
    success_probability = round(min(0.95, aggregated["overall_confidence"] + 0.05), 2)

    return {
        "formulation_analysis_id": report_id,
        "timestamp": utc_now_iso(),
        "input_formulation": formulation,
        "literature_findings": literature_findings,
        "stability_assessment": stability_assessment,
        "regulatory_compliance": regulatory_compliance,
        "overall_recommendation": aggregated["overall_recommendation"],
        "overall_confidence": aggregated["overall_confidence"],
        "executive_summary": executive_summary,
        "action_items": action_items,
        "estimated_development_timeline": "8-12 months to market",
        "estimated_success_probability": success_probability,
    }


class FormulationCoordinatorLogic:
    """Deterministic orchestration logic used by ADK agents and tools."""

    @staticmethod
    def validate_formulation(formulation_data: Any) -> bool:
        return validate_formulation(formulation_data).get("status") == "valid"

    @staticmethod
    def orchestrate_analysis(formulation: dict[str, Any]) -> dict[str, Any]:
        validation = validate_formulation(formulation)
        if validation.get("status") != "valid":
            return {
                "status": "invalid_input",
                "validation": validation,
                "message": "Input validation failed. Correct the formulation and retry.",
            }

        normalized_formulation = validation["normalized_formulation"]
        literature = analyze_literature(normalized_formulation)
        stability = calculate_stability_score(normalized_formulation)
        if stability.get("status") == "error":
            return {
                "status": "partial_failure",
                "validation": validation,
                "literature_findings": literature,
                "stability_assessment": stability,
                "regulatory_compliance": {
                    "compliance_status": "BLOCKED_MISSING_STABILITY",
                    "flagged_issues": [
                        {
                            "issue": "Stability dependency",
                            "severity": "high",
                            "description": "Regulatory checks blocked because stability failed.",
                            "recommendation": "Fix stability analysis inputs and rerun workflow.",
                        }
                    ],
                    "confidence": 0.2,
                },
            }

        regulatory = evaluate_regulatory_compliance(normalized_formulation, stability, ["FDA", "EMA"], "OTC")
        final_report = compose_final_report(
            normalized_formulation,
            literature,
            stability,
            regulatory,
            formulation_id=validation.get("formulation_id"),
        )
        return {"status": "success", "validation": validation, "final_report": final_report}

    @staticmethod
    def handle_agent_failure(agent_name: str, error: str) -> dict[str, Any]:
        return handle_agent_failure(agent_name, error)

    @staticmethod
    def aggregate_results(
        lit_results: dict[str, Any], stab_results: dict[str, Any], reg_results: dict[str, Any]
    ) -> dict[str, Any]:
        return aggregate_results(lit_results, stab_results, reg_results)

    @staticmethod
    def generate_recommendations(aggregated_data: dict[str, Any]) -> list[str]:
        return generate_recommendations(aggregated_data)
