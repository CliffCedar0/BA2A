"""Fleet-level metrics aggregation for RQ1-RQ2 evaluation.

Computes aggregate metrics across a batch of vehicle results:
- Protocol Binding Rate (RQ1)
- Health Dimension Coverage (RQ1)
- Evidence Field Completeness (RQ2)
- MAPE / RMSE / Max AE (RQ1, when ground truth is available)
"""
from __future__ import annotations

import math


def compute_protocol_binding_rate(results: list[dict[str, object]]) -> float:
    """Proportion of SOH estimates with fully recorded measurement conditions.

    A result is protocol-bound if its protocol_binding experiment has
    ``binding_applied == True``.
    """
    if not results:
        return 0.0
    bound = sum(
        1
        for r in results
        if r.get("experiments", {}).get("protocol_binding", {}).get("binding_applied") is True
    )
    return round(bound / len(results), 4)


def compute_health_dimension_coverage(results: list[dict[str, object]]) -> float:
    """Proportion of results that report both capacity SOH and energy SOH."""
    if not results:
        return 0.0
    covered = sum(
        1
        for r in results
        if r.get("standardized_soh", {}).get("capacity_soh") is not None
        and r.get("standardized_soh", {}).get("energy_soh") is not None
    )
    return round(covered / len(results), 4)


_EVIDENCE_MANDATORY_FIELDS = [
    "schema_version",
    "algorithm_family",
    "capacity_soh",
    "energy_soh",
    "aleatoric_uncertainty",
    "epistemic_uncertainty",
    "data_quality_score",
    "input_segment_metadata",
    "physical_attribution",
    "quality_flags",
]


def compute_evidence_field_completeness(
    evidence_packages: list[dict[str, object]],
) -> dict[str, float]:
    """Fill rate of each mandatory field across all evidence packages.

    Returns a dict mapping field names to fill rates (0.0-1.0), plus an
    ``overall`` key with the mean fill rate.
    """
    if not evidence_packages:
        return {"overall": 0.0}

    n = len(evidence_packages)
    rates: dict[str, float] = {}
    for field in _EVIDENCE_MANDATORY_FIELDS:
        filled = sum(1 for pkg in evidence_packages if pkg.get(field) is not None)
        rates[field] = round(filled / n, 4)

    rates["overall"] = round(sum(rates.values()) / len(rates), 4)
    return rates


def compute_prediction_errors(
    predictions: list[float],
    ground_truths: list[float],
) -> dict[str, float | None]:
    """Compute MAPE, RMSE, and Max AE when ground-truth labels are available.

    Returns ``None`` for each metric if inputs are empty or invalid.
    """
    if not predictions or not ground_truths or len(predictions) != len(ground_truths):
        return {"mape": None, "rmse": None, "max_ae": None}

    n = len(predictions)
    absolute_errors = [abs(p - g) for p, g in zip(predictions, ground_truths)]

    # Max AE
    max_ae = max(absolute_errors)

    # RMSE
    rmse = math.sqrt(sum(e ** 2 for e in absolute_errors) / n)

    # MAPE (skip zero ground truths)
    pct_errors = [abs(p - g) / g for p, g in zip(predictions, ground_truths) if g != 0]
    mape = (sum(pct_errors) / len(pct_errors)) if pct_errors else None

    return {
        "mape": round(mape, 6) if mape is not None else None,
        "rmse": round(rmse, 6),
        "max_ae": round(max_ae, 6),
    }
