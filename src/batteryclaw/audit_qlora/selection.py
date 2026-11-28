from __future__ import annotations

from typing import Any


CANDIDATE_STEPS = (246, 492, 738, 983)
REQUIRED_VALIDATION_ROWS = 1938

SELECTION_WEIGHTS = {
    "schema_validity": 0.15,
    "claim_status_macro_f1": 0.20,
    "evidence_reference_f1": 0.20,
    "numeric_fidelity": 0.15,
    "counterfactual_direction_accuracy": 0.15,
    "mutation_invariance": 0.10,
    "hard_negative_detection_rate": 0.05,
}


def checkpoint_weighted_score(rows: list[dict[str, Any]]) -> float:
    if not rows:
        raise ValueError("checkpoint scoring requires at least one row")
    row_scores = []
    for row in rows:
        row_scores.append(
            sum(float(row[name]) * weight for name, weight in SELECTION_WEIGHTS.items())
        )
    return sum(row_scores) / len(row_scores)


def select_checkpoint(
    candidate_rows: dict[int, list[dict[str, Any]]],
    *,
    required_validation_rows: int = REQUIRED_VALIDATION_ROWS,
) -> dict[str, Any]:
    scored = []
    for step in sorted(candidate_rows):
        rows = candidate_rows[step]
        if len(rows) != required_validation_rows:
            raise ValueError(
                f"checkpoint {step} must score full Validation set: "
                f"{len(rows)} != {required_validation_rows}"
            )
        scored.append({"step": step, "score": checkpoint_weighted_score(rows)})
    if not scored:
        raise ValueError("no candidate checkpoints supplied")
    best = max(scored, key=lambda item: (item["score"], -item["step"]))
    return {
        "schema_version": "audit-qlora-checkpoint-selection/v1",
        "candidate_steps": list(CANDIDATE_STEPS),
        "scores": scored,
        "selected_step": best["step"],
        "selected_score": best["score"],
    }
