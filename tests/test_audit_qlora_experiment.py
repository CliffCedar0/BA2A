from __future__ import annotations

import pytest

from batteryclaw.audit_qlora.experiment import (
    LOGICAL_MODEL_ORDER,
    PRODUCTION_TEST_ROWS_PER_ARM,
    run_frozen_experiment,
    validate_experiment_counts,
)


class FakeService:
    def __init__(self) -> None:
        self.calls: list[str] = []

    def chat_completion(self, request):
        self.calls.append(request["model"])
        return {
            "choices": [
                {"message": {"content": '{"schema_version":"completion/v1"}'}}
            ]
        }


def _records(parent_count: int = 2):
    slots = (
        "clean",
        "health_worse",
        "health_better",
        "text_mutation",
        "representation_mutation",
        "hard_negative",
    )
    return [
        {
            "record_id": f"parent-{parent:03d}:{slot}",
            "parent_id": f"parent-{parent:03d}",
            "vehicle_id": f"car_{parent}",
            "variant_id": slot,
            "messages": [{"role": "user", "content": "input"}],
        }
        for parent in range(parent_count)
        for slot in slots
    ]


def test_runner_executes_three_contiguous_model_arms_and_status_rows() -> None:
    service = FakeService()
    rows = run_frozen_experiment(service, _records(parent_count=1), timeout_s=30)

    assert len(rows) == 18
    assert service.calls == (
        [LOGICAL_MODEL_ORDER[0]] * 6
        + [LOGICAL_MODEL_ORDER[1]] * 6
        + [LOGICAL_MODEL_ORDER[2]] * 6
    )
    assert all(row["status"] == "ok" for row in rows)


def test_runner_records_explicit_failures_without_dropping_rows() -> None:
    class FailingService(FakeService):
        def chat_completion(self, request):
            self.calls.append(request["model"])
            raise TimeoutError("timeout")

    rows = run_frozen_experiment(FailingService(), _records(parent_count=1), timeout_s=1)
    assert len(rows) == 18
    assert all(row["status"] == "failed" for row in rows)


def test_validate_experiment_counts_enforces_production_geometry() -> None:
    rows = []
    for model in LOGICAL_MODEL_ORDER:
        for index in range(PRODUCTION_TEST_ROWS_PER_ARM):
            rows.append(
                {
                    "model": model,
                    "record_id": f"parent-{index // 6:03d}:slot-{index % 6}",
                    "parent_id": f"parent-{index // 6:03d}",
                    "vehicle_id": f"car_{index // 42:02d}",
                    "status": "ok",
                }
            )

    summary = validate_experiment_counts(rows)
    assert summary["total_rows"] == 3492
    assert summary["rows_per_arm"] == {model: 1164 for model in LOGICAL_MODEL_ORDER}

    with pytest.raises(ValueError, match="duplicate"):
        validate_experiment_counts(rows + [rows[0]])
