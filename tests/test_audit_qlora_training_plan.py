from __future__ import annotations

from batteryclaw.audit_qlora.training_plan import (
    CANONICAL_SLOT_ORDER,
    TrainingPlanConfig,
    build_equal_compute_training_plans,
    estimate_dense_work_v1,
    validate_equal_compute,
)


def _records(parent_count: int = 983) -> list[dict[str, object]]:
    records: list[dict[str, object]] = []
    for parent_index in range(parent_count):
        parent_id = f"parent-{parent_index:04d}"
        for slot_index, slot in enumerate(CANONICAL_SLOT_ORDER):
            records.append(
                {
                    "record_id": f"{parent_id}:{slot}",
                    "parent_id": parent_id,
                    "variant_id": slot,
                    "split": "train",
                    "token_counts": {
                        "prompt": 100 + slot_index,
                        "completion": 20 + slot_index,
                        "total": 120 + (2 * slot_index),
                    },
                }
            )
    return records


def test_estimate_dense_work_v1_is_deterministic() -> None:
    expected = 12 * 4 * ((128 * 128 * 64) + (128 * 64 * 64))
    assert estimate_dense_work_v1(
        microbatch_count=12,
        layers=4,
        padded_sequence_length=128,
        hidden_size=64,
    ) == expected


def test_build_training_plans_have_exact_production_microbatch_geometry() -> None:
    records = _records()
    parent_order = [f"parent-{index:04d}" for index in range(983)]

    clean, cfmut = build_equal_compute_training_plans(
        records,
        parent_order=parent_order,
        sequence_length=2048,
        config=TrainingPlanConfig(
            gradient_accumulation_steps=6,
            checkpoint_steps=(246, 492, 738, 983),
            layers=32,
            hidden_size=4096,
        ),
    )

    assert len(clean["microbatches"]) == 5898
    assert len(cfmut["microbatches"]) == 5898
    assert clean["optimizer_updates"] == 983
    assert cfmut["optimizer_updates"] == 983
    assert clean["checkpoint_steps"] == [246, 492, 738, 983]
    assert cfmut["checkpoint_steps"] == [246, 492, 738, 983]
    assert clean["shuffle"] is False
    assert cfmut["shuffle"] is False

    assert [row["aligned_slot"] for row in clean["microbatches"][:6]] == list(
        CANONICAL_SLOT_ORDER
    )
    assert {row["record_id"] for row in clean["microbatches"][:6]} == {"parent-0000:clean"}
    assert [row["record_id"] for row in cfmut["microbatches"][:6]] == [
        f"parent-0000:{slot}" for slot in CANONICAL_SLOT_ORDER
    ]


def test_clean_and_cfmut_plans_equalize_dense_work_but_report_raw_tokens() -> None:
    clean, cfmut = build_equal_compute_training_plans(
        _records(parent_count=2),
        parent_order=["parent-0000", "parent-0001"],
        sequence_length=512,
        config=TrainingPlanConfig(
            gradient_accumulation_steps=6,
            checkpoint_steps=(1, 2),
            layers=4,
            hidden_size=64,
        ),
    )

    validate_equal_compute(clean, cfmut)
    assert clean["dense_work"] == cfmut["dense_work"]
    assert clean["raw_token_totals"] != cfmut["raw_token_totals"]
    assert clean["packing"] is False
    assert cfmut["packing"] is False
