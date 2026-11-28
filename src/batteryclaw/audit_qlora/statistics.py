from __future__ import annotations

from collections import defaultdict
from typing import Any, Callable

import numpy as np


DISALLOWED_DID_METRICS = {
    "direction_accuracy",
    "counterfactual_direction_accuracy",
    "mutation_invariance",
    "hard_negative_detection_rate",
}


def paired_delta(
    rows: list[dict[str, Any]],
    *,
    metric: str,
    model_a: str,
    model_b: str,
) -> dict[str, float | int]:
    by_key = {(row["model"], row["row_key"]): row for row in rows}
    keys = sorted(
        {
            row["row_key"]
            for row in rows
            if (model_a, row["row_key"]) in by_key and (model_b, row["row_key"]) in by_key
        }
    )
    deltas = [
        float(by_key[(model_b, key)][metric]) - float(by_key[(model_a, key)][metric])
        for key in keys
    ]
    return {
        "paired_rows": len(deltas),
        "delta": _mean(deltas),
    }


def difference_in_differences(
    rows: list[dict[str, Any]],
    *,
    metric: str,
    model_a: str,
    model_b: str,
    clean_slot: str,
    variant_slot: str,
    lower_is_better: bool = False,
) -> dict[str, float | int]:
    if metric in DISALLOWED_DID_METRICS:
        raise ValueError(f"{metric} is not valid for DiD")
    by_parent_slot = {
        (row["model"], row["parent_id"], row["slot"]): row
        for row in rows
    }
    parents = sorted(
        {
            row["parent_id"]
            for row in rows
            if all(
                (model, row["parent_id"], slot) in by_parent_slot
                for model in (model_a, model_b)
                for slot in (clean_slot, variant_slot)
            )
        }
    )
    values = []
    for parent_id in parents:
        clean_delta = _model_delta(
            by_parent_slot,
            model_a=model_a,
            model_b=model_b,
            parent_id=parent_id,
            slot=clean_slot,
            metric=metric,
        )
        variant_delta = _model_delta(
            by_parent_slot,
            model_a=model_a,
            model_b=model_b,
            parent_id=parent_id,
            slot=variant_slot,
            metric=metric,
        )
        values.append(variant_delta - clean_delta)
    did = _mean(values)
    if lower_is_better:
        did = -did
    return {
        "paired_parents": len(values),
        "did": did,
    }


def vehicle_bootstrap_interval(
    rows: list[dict[str, Any]],
    *,
    metric: str,
    model: str,
    seed: int = 42,
    resamples: int = 10_000,
    estimator: Callable[[list[dict[str, Any]], str], float] | None = None,
) -> dict[str, float | int]:
    model_rows = [row for row in rows if row["model"] == model]
    clusters: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in model_rows:
        clusters[str(row["vehicle_id"])].append(row)
    vehicles = sorted(clusters)
    if not vehicles:
        raise ValueError("bootstrap requires at least one vehicle")
    estimator = estimator or _metric_mean
    point = estimator(model_rows, metric)
    rng = np.random.RandomState(seed)
    estimates = []
    for _ in range(resamples):
        sampled_rows: list[dict[str, Any]] = []
        for vehicle in rng.choice(vehicles, size=len(vehicles), replace=True):
            sampled_rows.extend(clusters[str(vehicle)])
        estimates.append(estimator(sampled_rows, metric))
    ci_low, ci_high = np.percentile(estimates, [2.5, 97.5])
    return {
        "point": float(point),
        "ci_low": float(ci_low),
        "ci_high": float(ci_high),
        "vehicles": len(vehicles),
        "resamples": resamples,
    }


def _model_delta(
    by_parent_slot: dict[tuple[str, str, str], dict[str, Any]],
    *,
    model_a: str,
    model_b: str,
    parent_id: str,
    slot: str,
    metric: str,
) -> float:
    return float(by_parent_slot[(model_b, parent_id, slot)][metric]) - float(
        by_parent_slot[(model_a, parent_id, slot)][metric]
    )


def _metric_mean(rows: list[dict[str, Any]], metric: str) -> float:
    return _mean([float(row[metric]) for row in rows])


def _mean(values: list[float]) -> float:
    if not values:
        return 0.0
    return sum(values) / len(values)
