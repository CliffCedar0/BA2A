from __future__ import annotations

from collections import Counter
from typing import Any


LOGICAL_MODEL_ORDER = (
    "qwen3-battery-base",
    "qwen3-battery-clean-lora",
    "qwen3-battery-cfmut-lora",
)

PRODUCTION_TEST_PARENTS = 194
PRODUCTION_TEST_ROWS_PER_ARM = 1164
PRODUCTION_TOTAL_ROWS = 3492


def run_frozen_experiment(
    service: Any,
    records: list[dict[str, Any]],
    *,
    timeout_s: int,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for model in LOGICAL_MODEL_ORDER:
        for record in records:
            base_row = {
                "model": model,
                "record_id": record["record_id"],
                "parent_id": record["parent_id"],
                "vehicle_id": record["vehicle_id"],
                "variant_id": record["variant_id"],
                "timeout_s": timeout_s,
            }
            try:
                response = service.chat_completion(
                    {
                        "model": model,
                        "messages": record["messages"],
                        "stream": False,
                    }
                )
            except Exception as exc:  # noqa: BLE001 - status rows must retain failures.
                rows.append({**base_row, "status": "failed", "error": str(exc)})
                continue
            rows.append({**base_row, "status": "ok", "response": response})
    return rows


def validate_experiment_counts(rows: list[dict[str, Any]]) -> dict[str, Any]:
    seen: set[tuple[str, str]] = set()
    for row in rows:
        key = (row["model"], row["record_id"])
        if key in seen:
            raise ValueError(f"duplicate experiment row: {key}")
        seen.add(key)

    rows_per_arm = Counter(row["model"] for row in rows)
    if set(rows_per_arm) != set(LOGICAL_MODEL_ORDER):
        raise ValueError("experiment rows must contain all logical model arms")
    for model in LOGICAL_MODEL_ORDER:
        if rows_per_arm[model] != PRODUCTION_TEST_ROWS_PER_ARM:
            raise ValueError(
                f"{model} row count mismatch: "
                f"{rows_per_arm[model]} != {PRODUCTION_TEST_ROWS_PER_ARM}"
            )
    if len(rows) != PRODUCTION_TOTAL_ROWS:
        raise ValueError(
            f"total row count mismatch: {len(rows)} != {PRODUCTION_TOTAL_ROWS}"
        )
    parents = {row["parent_id"] for row in rows}
    if len(parents) != PRODUCTION_TEST_PARENTS:
        raise ValueError(
            f"parent count mismatch: {len(parents)} != {PRODUCTION_TEST_PARENTS}"
        )
    return {
        "total_rows": len(rows),
        "rows_per_arm": {model: rows_per_arm[model] for model in LOGICAL_MODEL_ORDER},
        "parents": len(parents),
        "failed_rows": sum(1 for row in rows if row.get("status") != "ok"),
    }


def liu_vin93_windows() -> list[dict[str, int]]:
    return [
        {
            "window_index": index + 1,
            "start": start,
            "end": start + 9,
        }
        for index, start in enumerate(range(0, 320, 10))
    ]
