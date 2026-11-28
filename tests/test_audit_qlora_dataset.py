from __future__ import annotations

import copy

import pytest

from batteryclaw.audit_qlora.dataset import (
    DatasetLengthError,
    build_sft_record,
    compact_sft_record_to_limit,
    compact_student_input,
    select_sequence_length,
)
from batteryclaw.audit_qlora.contracts import schema_hashes


class FakeTokenizer:
    def apply_chat_template(
        self,
        messages: list[dict[str, str]],
        *,
        tokenize: bool,
        add_generation_prompt: bool,
        enable_thinking: bool,
    ) -> str:
        assert tokenize is False
        assert add_generation_prompt is True
        assert enable_thinking is False
        rendered = "\n".join(
            f"{message['role']}:{message['content']}" for message in messages
        )
        return rendered + "\nassistant:"

    def encode(self, text: str, *, add_special_tokens: bool = False) -> list[int]:
        assert add_special_tokens is False
        return [ord(char) for char in text]


def _student_input(extra_evidence: int = 0) -> dict[str, object]:
    visible_evidence = [
        {
            "evidence_id": "raw.capacity_soh",
            "field_path": "/raw_features/capacity_soh",
            "label": "capacity_soh",
            "value": 0.91,
            "unit": "ratio",
        }
    ]
    for index in range(extra_evidence):
        visible_evidence.append(
            {
                "evidence_id": f"raw.extra_{index:03d}",
                "field_path": f"/raw_features/extra_{index:03d}",
                "label": f"extra_{index:03d}",
                "value": index,
                "unit": None,
            }
        )
    return {
        "schema_version": "student-input/v1",
        "case_id": "parent-001:clean",
        "case_metadata": {
            "parent_id": "parent-001",
            "variant_id": "clean",
            "vehicle_id": "car_2",
            "split": "train",
        },
        "visible_evidence": visible_evidence,
        "visible_claims": [
            {"claim_id": "claim-capacity", "text": "Capacity evidence is visible."}
        ],
        "derived_flags": [
            {
                "flag_id": "visible-field-count",
                "name": "visible_field_count",
                "value": len(visible_evidence),
                "provenance": ["/visible_evidence"],
            }
        ],
        "raw_presence_bitmap": {
            item["field_path"]: {"present": True, "is_null": item["value"] is None}
            for item in visible_evidence
        },
        "audit_instruction": "Audit only the visible battery evidence.",
    }


def _completion() -> dict[str, object]:
    return {
        "schema_version": "completion/v1",
        "case_id": "parent-001:clean",
        "claims": [
            {
                "claim_id": "claim-capacity",
                "support_status": "supported",
                "evidence_refs": ["raw.capacity_soh"],
                "numeric_assertions": [
                    {
                        "key": "capacity_soh",
                        "value": 0.91,
                        "unit": "ratio",
                        "reference_id": "raw.capacity_soh",
                    }
                ],
                "rationale": "Evidence raw.capacity_soh supports claim claim-capacity.",
            }
        ],
        "missing_evidence": [],
        "uncertainty": {
            "level": "low",
            "reasons": ["oracle recomputed from visible evidence"],
        },
        "audit_risk_level": "low",
        "audit_summary": (
            "Audit risk: low. Supported: claim-capacity. "
            "Other findings: none. Missing evidence: none."
        ),
    }


def test_build_sft_record_masks_prompt_and_records_hashes() -> None:
    record = build_sft_record(
        record_id="parent-001:clean",
        parent_id="parent-001",
        variant_id="clean",
        split="train",
        student_input=_student_input(),
        completion=_completion(),
        tokenizer=FakeTokenizer(),
        schema_hashes=schema_hashes(),
        model_freeze_hash="model-freeze-sha",
        teacher_request_hash="teacher-request-sha",
        oracle_hash="oracle-sha",
        renderer_hash="renderer-sha",
    )

    prompt_tokens = record["token_counts"]["prompt"]
    completion_tokens = record["token_counts"]["completion"]
    assert record["assistant_span"] == [prompt_tokens, prompt_tokens + completion_tokens]
    assert record["labels"][:prompt_tokens] == [-100] * prompt_tokens
    assert record["labels"][prompt_tokens:] == record["input_ids"][prompt_tokens:]
    assert record["schema_hashes"] == schema_hashes()
    assert record["model_freeze_hash"] == "model-freeze-sha"
    assert "<think>" not in record["completion_text"]


def test_build_sft_record_rejects_chain_of_thought_markers() -> None:
    completion = _completion()
    completion["audit_summary"] = "<think>hidden</think>"

    with pytest.raises(ValueError, match="chain-of-thought"):
        build_sft_record(
            record_id="parent-001:clean",
            parent_id="parent-001",
            variant_id="clean",
            split="train",
            student_input=_student_input(),
            completion=completion,
            tokenizer=FakeTokenizer(),
            schema_hashes=schema_hashes(),
            model_freeze_hash="model-freeze-sha",
            teacher_request_hash="teacher-request-sha",
            oracle_hash="oracle-sha",
            renderer_hash="renderer-sha",
        )


def test_compaction_is_deterministic_and_keeps_required_fields() -> None:
    student = _student_input(extra_evidence=4)
    reversed_student = copy.deepcopy(student)
    reversed_student["visible_evidence"] = list(  # type: ignore[index]
        reversed(student["visible_evidence"])
    )

    compact_a = compact_student_input(student, max_visible_evidence=2)
    compact_b = compact_student_input(reversed_student, max_visible_evidence=2)

    assert compact_a == compact_b
    assert [item["evidence_id"] for item in compact_a["visible_evidence"]] == [
        "raw.capacity_soh",
        "raw.extra_000",
    ]
    assert set(compact_a) == set(student)


def test_select_sequence_length_uses_smallest_allowed_limit() -> None:
    assert select_sequence_length([{"token_counts": {"total": 2048}}]) == 2048
    assert select_sequence_length([{"token_counts": {"total": 2049}}]) == 3072
    assert select_sequence_length([{"token_counts": {"total": 3073}}]) == 4096

    with pytest.raises(DatasetLengthError, match="4096"):
        select_sequence_length([{"token_counts": {"total": 4097}}])


def test_compact_sft_record_reduces_only_visible_evidence_to_target_length() -> None:
    record = build_sft_record(
        record_id="parent-001:clean",
        parent_id="parent-001",
        variant_id="clean",
        split="train",
        student_input=_student_input(extra_evidence=20),
        completion=_completion(),
        tokenizer=FakeTokenizer(),
        schema_hashes=schema_hashes(),
        model_freeze_hash="model-freeze-sha",
        teacher_request_hash="teacher-request-sha",
        oracle_hash="oracle-sha",
        renderer_hash="renderer-sha",
    )
    assert record["token_counts"]["total"] > 2048

    compacted = compact_sft_record_to_limit(
        record,
        tokenizer=FakeTokenizer(),
        target_length=2048,
    )

    assert compacted["token_counts"]["total"] <= 2048
    assert compacted["completion"] == record["completion"]
    assert compacted["teacher_request_hash"] == record["teacher_request_hash"]
    assert compacted["compaction_status"] == "visible-evidence-compacted"
    assert any(
        item["evidence_id"] == "raw.capacity_soh"
        for item in compacted["student_input"]["visible_evidence"]
    )
