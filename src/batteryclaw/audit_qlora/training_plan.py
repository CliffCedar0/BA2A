from __future__ import annotations

from dataclasses import dataclass
from typing import Any


CANONICAL_SLOT_ORDER = (
    "clean",
    "health_worse",
    "health_better",
    "text_mutation",
    "representation_mutation",
    "hard_negative",
)


@dataclass(frozen=True)
class TrainingPlanConfig:
    gradient_accumulation_steps: int
    checkpoint_steps: tuple[int, ...]
    layers: int
    hidden_size: int


def estimate_dense_work_v1(
    *,
    microbatch_count: int,
    layers: int,
    padded_sequence_length: int,
    hidden_size: int,
) -> int:
    return microbatch_count * layers * (
        (padded_sequence_length * padded_sequence_length * hidden_size)
        + (padded_sequence_length * hidden_size * hidden_size)
    )


def build_equal_compute_training_plans(
    records: list[dict[str, Any]],
    *,
    parent_order: list[str],
    sequence_length: int,
    config: TrainingPlanConfig,
) -> tuple[dict[str, Any], dict[str, Any]]:
    if not parent_order:
        raise ValueError("parent_order must not be empty")
    index = {
        (record["parent_id"], record["variant_id"]): record
        for record in records
        if record.get("split") == "train"
    }
    clean_microbatches: list[dict[str, Any]] = []
    cfmut_microbatches: list[dict[str, Any]] = []
    for parent_id in parent_order:
        clean_record = _record(index, parent_id, "clean")
        for slot in CANONICAL_SLOT_ORDER:
            clean_microbatches.append(
                _microbatch_row(
                    clean_record,
                    aligned_slot=slot,
                    microbatch_index=len(clean_microbatches),
                )
            )
            cfmut_microbatches.append(
                _microbatch_row(
                    _record(index, parent_id, slot),
                    aligned_slot=slot,
                    microbatch_index=len(cfmut_microbatches),
                )
            )

    clean = _plan(
        "clean",
        clean_microbatches,
        sequence_length=sequence_length,
        config=config,
    )
    cfmut = _plan(
        "cfmut",
        cfmut_microbatches,
        sequence_length=sequence_length,
        config=config,
    )
    validate_equal_compute(clean, cfmut)
    return clean, cfmut


def validate_equal_compute(clean: dict[str, Any], cfmut: dict[str, Any]) -> None:
    comparable_fields = [
        "microbatch_count",
        "gradient_accumulation_steps",
        "optimizer_updates",
        "checkpoint_steps",
        "padded_sequence_length",
        "dense_work",
        "packing",
        "shuffle",
    ]
    for field in comparable_fields:
        if clean[field] != cfmut[field]:
            raise ValueError(f"training plans differ on {field}")


def _plan(
    arm: str,
    microbatches: list[dict[str, Any]],
    *,
    sequence_length: int,
    config: TrainingPlanConfig,
) -> dict[str, Any]:
    microbatch_count = len(microbatches)
    if microbatch_count % config.gradient_accumulation_steps != 0:
        raise ValueError("microbatch count must divide gradient accumulation")
    updates = microbatch_count // config.gradient_accumulation_steps
    dense_work = estimate_dense_work_v1(
        microbatch_count=microbatch_count,
        layers=config.layers,
        padded_sequence_length=sequence_length,
        hidden_size=config.hidden_size,
    )
    return {
        "schema_version": "audit-qlora-training-plan/v1",
        "dense_work_version": "dense-work/v1",
        "arm": arm,
        "microbatch_count": microbatch_count,
        "microbatches": microbatches,
        "gradient_accumulation_steps": config.gradient_accumulation_steps,
        "optimizer_updates": updates,
        "checkpoint_steps": list(config.checkpoint_steps),
        "padded_sequence_length": sequence_length,
        "packing": False,
        "shuffle": False,
        "drop_last": False,
        "dense_work": dense_work,
        "raw_token_totals": _raw_token_totals(microbatches),
    }


def _microbatch_row(
    record: dict[str, Any],
    *,
    aligned_slot: str,
    microbatch_index: int,
) -> dict[str, Any]:
    token_counts = record["token_counts"]
    return {
        "microbatch_index": microbatch_index,
        "parent_id": record["parent_id"],
        "aligned_slot": aligned_slot,
        "record_id": record["record_id"],
        "source_variant_id": record["variant_id"],
        "prompt_tokens": int(token_counts["prompt"]),
        "completion_tokens": int(token_counts["completion"]),
        "non_padding_tokens": int(token_counts["total"]),
    }


def _raw_token_totals(microbatches: list[dict[str, Any]]) -> dict[str, int]:
    return {
        "prompt": sum(int(row["prompt_tokens"]) for row in microbatches),
        "completion": sum(int(row["completion_tokens"]) for row in microbatches),
        "non_padding": sum(int(row["non_padding_tokens"]) for row in microbatches),
    }


def _record(
    index: dict[tuple[str, str], dict[str, Any]],
    parent_id: str,
    slot: str,
) -> dict[str, Any]:
    try:
        return index[(parent_id, slot)]
    except KeyError as exc:
        raise ValueError(f"missing train record for {parent_id}:{slot}") from exc
