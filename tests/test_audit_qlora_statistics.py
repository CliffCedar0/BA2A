from __future__ import annotations

import pytest

from batteryclaw.audit_qlora.statistics import (
    difference_in_differences,
    paired_delta,
    vehicle_bootstrap_interval,
)


def _rows():
    return [
        _row("base", "p1", "clean", 0.5, 0.2),
        _row("clean", "p1", "clean", 0.7, 0.1),
        _row("base", "p1", "health_worse", 0.4, 0.3),
        _row("clean", "p1", "health_worse", 0.8, 0.1),
        _row("base", "p2", "clean", 0.6, 0.2),
        _row("clean", "p2", "clean", 0.9, 0.0),
        _row("base", "p2", "health_worse", 0.5, 0.4),
        _row("clean", "p2", "health_worse", 0.7, 0.2),
    ]


def _row(model: str, parent_id: str, slot: str, score: float, unsupported_rate: float):
    vehicle_id = "car_1" if parent_id == "p1" else "car_2"
    return {
        "model": model,
        "row_key": f"{parent_id}:{slot}",
        "parent_id": parent_id,
        "vehicle_id": vehicle_id,
        "slot": slot,
        "score": score,
        "unsupported_rate": unsupported_rate,
    }


def test_paired_delta_uses_exact_status_row_pairing_and_equal_weights() -> None:
    result = paired_delta(_rows(), metric="score", model_a="base", model_b="clean")

    assert result["paired_rows"] == 4
    assert result["delta"] == pytest.approx(
        ((0.7 - 0.5) + (0.8 - 0.4) + (0.9 - 0.6) + (0.7 - 0.5)) / 4
    )


def test_difference_in_differences_is_allowed_for_record_metrics_and_inverts_bad_rates() -> None:
    score = difference_in_differences(
        _rows(),
        metric="score",
        model_a="base",
        model_b="clean",
        clean_slot="clean",
        variant_slot="health_worse",
    )
    unsupported = difference_in_differences(
        _rows(),
        metric="unsupported_rate",
        model_a="base",
        model_b="clean",
        clean_slot="clean",
        variant_slot="health_worse",
        lower_is_better=True,
    )

    assert score["did"] == pytest.approx(((0.4 - 0.2) + (0.2 - 0.3)) / 2)
    assert unsupported["did"] == pytest.approx(
        -(((-0.2 - -0.1) + (-0.2 - -0.2)) / 2)
    )


def test_difference_in_differences_rejects_variant_only_metrics() -> None:
    with pytest.raises(ValueError, match="not valid for DiD"):
        difference_in_differences(
            _rows(),
            metric="direction_accuracy",
            model_a="base",
            model_b="clean",
            clean_slot="clean",
            variant_slot="health_worse",
        )


def test_vehicle_bootstrap_interval_is_seeded_and_respects_cluster_multiplicity() -> None:
    rows = _rows()
    result_a = vehicle_bootstrap_interval(
        rows,
        metric="score",
        model="clean",
        seed=42,
        resamples=200,
    )
    result_b = vehicle_bootstrap_interval(
        rows,
        metric="score",
        model="clean",
        seed=42,
        resamples=200,
    )

    assert result_a == result_b
    assert result_a["vehicles"] == 2
    assert result_a["resamples"] == 200
    assert result_a["ci_low"] <= result_a["point"] <= result_a["ci_high"]
