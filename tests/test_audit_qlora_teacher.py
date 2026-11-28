from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from batteryclaw.audit_qlora.contracts import validate_contract
from batteryclaw.audit_qlora.teacher import (
    TeacherGenerationError,
    TeacherStatusStore,
    TeacherValidationError,
    build_teacher_request,
    generate_teacher_target,
    validate_teacher_completion,
    write_teacher_targets_jsonl,
)


class FakeOpenAIClient:
    def __init__(self, responses: list[str]):
        self.responses = list(responses)
        self.calls: list[dict[str, object]] = []
        self.chat = SimpleNamespace(completions=_FakeCompletions(self))


class _FakeCompletions:
    def __init__(self, owner: FakeOpenAIClient):
        self._owner = owner

    def create(self, **kwargs: object) -> SimpleNamespace:
        self._owner.calls.append(kwargs)
        if not self._owner.responses:
            raise AssertionError("unexpected teacher call")
        content = self._owner.responses.pop(0)
        return SimpleNamespace(
            choices=[
                SimpleNamespace(message=SimpleNamespace(content=content)),
            ]
        )


def _student_input() -> dict[str, object]:
    return {
        "schema_version": "student-input/v1",
        "case_id": "parent-001:clean",
        "case_metadata": {
            "parent_id": "parent-001",
            "variant_id": "clean",
            "vehicle_id": "car_2",
            "split": "train",
        },
        "visible_evidence": [
            {
                "evidence_id": "raw.capacity_soh",
                "field_path": "/raw_features/capacity_soh",
                "label": "capacity_soh",
                "value": 0.91,
                "unit": "ratio",
            }
        ],
        "visible_claims": [
            {
                "claim_id": "claim-capacity",
                "text": "Capacity evidence is visible.",
            }
        ],
        "derived_flags": [
            {
                "flag_id": "visible-field-count",
                "name": "visible_field_count",
                "value": 1,
                "provenance": ["/visible_evidence"],
            }
        ],
        "raw_presence_bitmap": {
            "/raw_features/capacity_soh": {
                "present": True,
                "is_null": False,
            }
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


def test_build_teacher_request_uses_closed_language_contract() -> None:
    request = build_teacher_request(_student_input(), _completion())

    validate_contract("teacher_request", request)
    assert request["teacher_prompt_version"] == "writer-v1"
    assert request["teacher_language_version"] == "teacher-language/v1"
    assert request["allowed_rationales"]["claim-capacity"] == [
        "Evidence raw.capacity_soh supports claim claim-capacity.",
        "Recorded /raw_features/capacity_soh is 0.91 ratio.",
    ]
    assert request["allowed_summaries"] == [_completion()["audit_summary"]]


def test_teacher_accepts_valid_first_response() -> None:
    client = FakeOpenAIClient([json.dumps(_completion())])

    result = generate_teacher_target(
        target_key="parent-001:clean",
        student_input=_student_input(),
        locked_oracle=_completion(),
        client=client,
        model="gpt-oss:20b@sha256:test",
    )

    assert result.completion == _completion()
    assert result.status["valid"] is True
    assert len(client.calls) == 1


def test_teacher_uses_api_tag_while_status_keeps_frozen_digest_identity() -> None:
    client = FakeOpenAIClient([json.dumps(_completion())])

    result = generate_teacher_target(
        target_key="parent-001:clean",
        student_input=_student_input(),
        locked_oracle=_completion(),
        client=client,
        model="gpt-oss:20b@sha256:teacher",
        request_model="gpt-oss:20b",
    )

    assert client.calls[0]["model"] == "gpt-oss:20b"
    assert result.status["model"] == "gpt-oss:20b@sha256:teacher"


def test_teacher_json_repair_prompt_contains_parser_error_and_candidate() -> None:
    client = FakeOpenAIClient(["not-json", json.dumps(_completion())])

    result = generate_teacher_target(
        target_key="parent-001:clean",
        student_input=_student_input(),
        locked_oracle=_completion(),
        client=client,
        model="gpt-oss:20b@sha256:test",
    )

    assert result.completion == _completion()
    repair_messages = client.calls[1]["messages"]
    repair_text = "\n".join(message["content"] for message in repair_messages)  # type: ignore[index]
    assert "json-repair-v1" in repair_text
    assert "Expecting value" in repair_text
    assert "not-json" in repair_text


def test_teacher_locked_field_repair_prompt_contains_diff() -> None:
    bad = _completion()
    bad["claims"][0]["support_status"] = "unsupported"  # type: ignore[index]
    client = FakeOpenAIClient([json.dumps(bad), json.dumps(_completion())])

    result = generate_teacher_target(
        target_key="parent-001:clean",
        student_input=_student_input(),
        locked_oracle=_completion(),
        client=client,
        model="gpt-oss:20b@sha256:test",
    )

    assert result.completion == _completion()
    repair_messages = client.calls[1]["messages"]
    repair_text = "\n".join(message["content"] for message in repair_messages)  # type: ignore[index]
    assert "locked-repair-v1" in repair_text
    assert "/claims/0/support_status" in repair_text
    assert "unsupported" in repair_text


def test_teacher_rejects_free_form_or_numeric_mismatch_rationale() -> None:
    request = build_teacher_request(_student_input(), _completion())

    free_form = _completion()
    free_form["claims"][0]["rationale"] = "This proves the pack is aging quickly."  # type: ignore[index]
    with pytest.raises(TeacherValidationError, match="closed teacher language"):
        validate_teacher_completion(request, free_form)

    numeric_mismatch = _completion()
    numeric_mismatch["claims"][0]["rationale"] = (  # type: ignore[index]
        "Recorded /raw_features/capacity_soh is 0.92 ratio."
    )
    with pytest.raises(TeacherValidationError, match="closed teacher language"):
        validate_teacher_completion(request, numeric_mismatch)


def test_teacher_retry_exhaustion_is_not_template_filled() -> None:
    client = FakeOpenAIClient(["not-json", "still-not-json", "again-not-json"])

    with pytest.raises(TeacherGenerationError, match="exhausted"):
        generate_teacher_target(
            target_key="parent-001:clean",
            student_input=_student_input(),
            locked_oracle=_completion(),
            client=client,
            model="gpt-oss:20b@sha256:test",
            max_attempts=3,
        )

    assert len(client.calls) == 3


def test_teacher_status_store_resumes_matching_valid_target(tmp_path: Path) -> None:
    client = FakeOpenAIClient([json.dumps(_completion())])
    first = generate_teacher_target(
        target_key="parent-001:clean",
        student_input=_student_input(),
        locked_oracle=_completion(),
        client=client,
        model="gpt-oss:20b@sha256:test",
        status_dir=tmp_path,
    )

    resumed_client = FakeOpenAIClient([])
    resumed = generate_teacher_target(
        target_key="parent-001:clean",
        student_input=_student_input(),
        locked_oracle=_completion(),
        client=resumed_client,
        model="gpt-oss:20b@sha256:test",
        status_dir=tmp_path,
    )

    assert first.completion == resumed.completion
    assert resumed.status["resume_status"] == "resumed"
    assert resumed_client.calls == []


def test_teacher_target_export_is_all_or_nothing(tmp_path: Path) -> None:
    store = TeacherStatusStore(tmp_path / "status")
    client = FakeOpenAIClient([json.dumps(_completion())])
    generate_teacher_target(
        target_key="parent-001:clean",
        student_input=_student_input(),
        locked_oracle=_completion(),
        client=client,
        model="gpt-oss:20b@sha256:test",
        status_store=store,
    )

    with pytest.raises(TeacherGenerationError, match="missing target"):
        write_teacher_targets_jsonl(
            store,
            ["parent-001:clean", "parent-002:clean"],
            tmp_path / "targets.jsonl",
        )

    output_path = write_teacher_targets_jsonl(
        store,
        ["parent-001:clean"],
        tmp_path / "targets.jsonl",
    )
    rows = output_path.read_text(encoding="utf-8").splitlines()
    assert len(rows) == 1
    assert json.loads(rows[0])["target_key"] == "parent-001:clean"
