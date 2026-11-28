from __future__ import annotations

import copy
import hashlib

import pytest
from jsonschema import ValidationError

from batteryclaw.audit_qlora.contracts import (
    locked_diff,
    schema_hashes,
    validate_contract,
)
from batteryclaw.audit_qlora.renderer import render_completion_markdown


def _student_input() -> dict[str, object]:
    return {
        "schema_version": "student-input/v1",
        "case_id": "case-001",
        "case_metadata": {
            "parent_id": "parent-001",
            "variant_id": "clean",
            "vehicle_id": "car_2",
            "split": "train",
        },
        "visible_evidence": [
            {
                "evidence_id": "ref-capacity",
                "field_path": "/observations/capacity_soh",
                "label": "Capacity SOH",
                "value": 0.91,
                "unit": "ratio",
            }
        ],
        "visible_claims": [
            {
                "claim_id": "claim-capacity",
                "text": "Capacity is measured at 0.91.",
            }
        ],
        "derived_flags": [
            {
                "flag_id": "flag-capacity-present",
                "name": "capacity_present",
                "value": True,
                "provenance": ["/visible_evidence/0"],
            }
        ],
        "raw_presence_bitmap": {
            "capacity_soh": {
                "present": True,
                "is_null": False,
            }
        },
        "audit_instruction": "Audit only the visible battery evidence.",
    }


def _completion() -> dict[str, object]:
    return {
        "schema_version": "completion/v1",
        "case_id": "case-001",
        "claims": [
            {
                "claim_id": "claim-capacity",
                "support_status": "supported",
                "evidence_refs": ["ref-capacity"],
                "numeric_assertions": [
                    {
                        "key": "capacity_soh",
                        "value": 0.91,
                        "unit": "ratio",
                        "reference_id": "ref-capacity",
                    }
                ],
                "rationale": "Evidence ref-capacity supports claim claim-capacity.",
            }
        ],
        "missing_evidence": [
            {
                "missing_id": "missing-temperature",
                "description": "Temperature sensor trace is absent.",
                "severity": "low",
            }
        ],
        "uncertainty": {
            "level": "low",
            "reasons": ["complete capacity telemetry"],
        },
        "audit_risk_level": "low",
        "audit_summary": (
            "Audit risk: low. Supported: claim-capacity. "
            "Other findings: none. Missing evidence: missing-temperature."
        ),
    }


def _teacher_request() -> dict[str, object]:
    return {
        "schema_version": "teacher-request/v1",
        "student_input": _student_input(),
        "locked_oracle": _completion(),
        "writable_json_pointers": [
            "/claims/0/rationale",
            "/audit_summary",
        ],
        "teacher_prompt_version": "writer-v1",
        "teacher_language_version": "teacher-language/v1",
        "allowed_rationales": {
            "claim-capacity": [
                "Evidence ref-capacity supports claim claim-capacity.",
            ]
        },
        "allowed_summaries": [
            (
                "Audit risk: low. Supported: claim-capacity. "
                "Other findings: none. Missing evidence: missing-temperature."
            )
        ],
        "repair_state": {
            "mode": "initial",
            "attempt": 0,
            "parser_error": None,
            "invalid_candidate": None,
            "locked_field_diffs": [],
        },
    }


def _eval_gold() -> dict[str, object]:
    return {
        "schema_version": "eval-gold/v1",
        "completion": _completion(),
        "sidecar": {
            "parent_id": "parent-001",
            "variant_id": "clean",
            "operator": "clean",
            "changed_fields": [],
            "expected_relation": "equal",
            "scoring_eligibility": {
                "numeric": True,
                "direction": False,
                "invariance": False,
                "hard_negative": False,
            },
            "numeric_tolerances": {
                "capacity_soh": {
                    "absolute": 0.001,
                    "relative": 0.0,
                }
            },
        },
    }


def test_all_four_schema_contracts_accept_minimal_valid_payloads() -> None:
    validate_contract("student_input", _student_input())
    validate_contract("teacher_request", _teacher_request())
    validate_contract("completion", _completion())
    validate_contract("eval_gold", _eval_gold())

    hashes = schema_hashes()
    assert set(hashes) == {
        "student_input",
        "teacher_request",
        "completion",
        "eval_gold",
    }
    assert all(len(value) == 64 for value in hashes.values())


def test_student_and_completion_contracts_are_closed_to_operator_metadata() -> None:
    student = _student_input()
    student["expected_direction"] = "increase"
    with pytest.raises(ValidationError):
        validate_contract("student_input", student)

    completion = _completion()
    completion["operator"] = "health_worse"
    with pytest.raises(ValidationError):
        validate_contract("completion", completion)

    completion = _completion()
    completion["expected_direction"] = "increase"
    with pytest.raises(ValidationError):
        validate_contract("completion", completion)


def test_completion_rejects_bad_enums_and_unsorted_or_duplicate_references() -> None:
    completion = _completion()
    completion["claims"][0]["support_status"] = "approved"  # type: ignore[index]
    with pytest.raises(ValidationError):
        validate_contract("completion", completion)

    unsorted_refs = _completion()
    unsorted_refs["claims"][0]["evidence_refs"] = [  # type: ignore[index]
        "ref-z",
        "ref-a",
    ]
    with pytest.raises(ValueError, match="sorted unique evidence_refs"):
        validate_contract("completion", unsorted_refs)

    duplicate_refs = _completion()
    duplicate_refs["claims"][0]["evidence_refs"] = [  # type: ignore[index]
        "ref-capacity",
        "ref-capacity",
    ]
    with pytest.raises(ValidationError):
        validate_contract("completion", duplicate_refs)


def test_teacher_request_uses_closed_teacher_language_policy() -> None:
    request = _teacher_request()
    request["teacher_language_version"] = "teacher-language/v2"
    with pytest.raises(ValidationError):
        validate_contract("teacher_request", request)

    request = _teacher_request()
    request["locked_oracle"]["claims"][0]["evidence_refs"] = [  # type: ignore[index]
        "ref-z",
        "ref-a",
    ]
    with pytest.raises(ValueError, match="sorted unique evidence_refs"):
        validate_contract("teacher_request", request)

    request = _teacher_request()
    request["allowed_rationales"]["claim-capacity"].append(  # type: ignore[index]
        "This is free-form causal prose."
    )
    with pytest.raises(ValidationError):
        validate_contract("teacher_request", request)


def test_locked_diff_allows_only_writable_json_pointers() -> None:
    request = _teacher_request()
    candidate = copy.deepcopy(request["locked_oracle"])
    candidate["claims"][0]["rationale"] = "changed allowed text"  # type: ignore[index]
    candidate["audit_summary"] = "changed allowed summary"

    assert locked_diff(request, candidate) == []

    candidate["claims"][0]["support_status"] = "unsupported"  # type: ignore[index]
    assert locked_diff(request, candidate) == [
        {
            "path": "/claims/0/support_status",
            "expected": "supported",
            "actual": "unsupported",
        }
    ]


def test_eval_gold_sidecar_is_only_place_for_expected_relation() -> None:
    gold = _eval_gold()
    validate_contract("eval_gold", gold)

    gold["sidecar"]["expected_relation"] = "causal"  # type: ignore[index]
    with pytest.raises(ValidationError):
        validate_contract("eval_gold", gold)

    gold = _eval_gold()
    gold["completion"]["claims"][0]["evidence_refs"] = [  # type: ignore[index]
        "ref-z",
        "ref-a",
    ]
    with pytest.raises(ValueError, match="sorted unique evidence_refs"):
        validate_contract("eval_gold", gold)


def test_renderer_outputs_stable_markdown_from_validated_completion_only() -> None:
    markdown = render_completion_markdown(_completion())

    assert markdown == (
        "# Case case\\-001\n"
        "\n"
        "## Audit Risk\n"
        "\n"
        "low\n"
        "\n"
        "## Claims\n"
        "\n"
        "### claim\\-capacity\n"
        "\n"
        "- Status: supported\n"
        "- Evidence: ref\\-capacity\n"
        "- Numeric: capacity\\_soh = 0.91 ratio \\(ref: ref\\-capacity\\)\n"
        "- Rationale: Evidence ref\\-capacity supports claim claim\\-capacity\\.\n"
        "\n"
        "## Missing Evidence\n"
        "\n"
        "- missing\\-temperature \\(low\\): Temperature sensor trace is absent\\.\n"
        "\n"
        "## Uncertainty\n"
        "\n"
        "- Level: low\n"
        "- Reasons: complete capacity telemetry\n"
        "\n"
        "## Summary\n"
        "\n"
        "Audit risk: low\\. Supported: claim\\-capacity\\. Other findings: none\\. "
        "Missing evidence: missing\\-temperature\\.\n"
    )
    assert hashlib.sha256(markdown.encode("utf-8")).hexdigest() == (
        "c561cbd2da2ac08e0a27ed9e06fa7b2e04cfa9ff48fd2757b466352076f3beb1"
    )

    invalid = _completion()
    invalid["audit_risk_level"] = "green"
    with pytest.raises(ValidationError):
        render_completion_markdown(invalid)
