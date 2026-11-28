from __future__ import annotations

import pytest

from batteryclaw.audit_qlora.selection import (
    CANDIDATE_STEPS,
    REQUIRED_VALIDATION_ROWS,
    checkpoint_weighted_score,
    select_checkpoint,
)


def _rows(value: float, count: int = REQUIRED_VALIDATION_ROWS):
    return [
        {
            "row_key": f"row-{index:04d}",
            "schema_validity": value,
            "claim_status_macro_f1": value,
            "evidence_reference_f1": value,
            "numeric_fidelity": value,
            "counterfactual_direction_accuracy": value,
            "mutation_invariance": value,
            "hard_negative_detection_rate": value,
        }
        for index in range(count)
    ]


def test_checkpoint_weighted_score_uses_fixed_seven_component_formula() -> None:
    row = _rows(0.0, count=1)[0]
    row.update(
        {
            "schema_validity": 1.0,
            "claim_status_macro_f1": 0.5,
            "evidence_reference_f1": 0.5,
            "numeric_fidelity": 1.0,
            "counterfactual_direction_accuracy": 0.0,
            "mutation_invariance": 1.0,
            "hard_negative_detection_rate": 0.0,
        }
    )

    assert checkpoint_weighted_score([row]) == pytest.approx(
        0.15 + 0.10 + 0.10 + 0.15 + 0.0 + 0.10 + 0.0
    )


def test_select_checkpoint_requires_full_validation_and_earliest_tie() -> None:
    selected = select_checkpoint(
        {
            246: _rows(0.8),
            492: _rows(0.9),
            738: _rows(0.9),
            983: _rows(0.7),
        }
    )

    assert selected["selected_step"] == 492
    assert selected["candidate_steps"] == list(CANDIDATE_STEPS)

    with pytest.raises(ValueError, match="full Validation"):
        select_checkpoint({246: _rows(1.0, count=REQUIRED_VALIDATION_ROWS - 1)})


def test_select_checkpoint_accepts_explicit_fixture_validation_count() -> None:
    selected = select_checkpoint(
        {246: _rows(0.8, count=2), 492: _rows(0.9, count=2)},
        required_validation_rows=2,
    )

    assert selected["selected_step"] == 492
