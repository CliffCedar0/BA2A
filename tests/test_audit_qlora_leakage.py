from __future__ import annotations

import pytest

from batteryclaw.audit_qlora.student import (
    LeakageViolation,
    assert_no_leakage,
    build_retrieval_corpus,
    build_student_input,
)

from tests.test_audit_qlora_student import _evidence


def test_student_input_rejects_oracle_and_operator_metadata() -> None:
    forbidden_fields = [
        "operator",
        "expected_relation",
        "changed_fields",
        "before",
        "after",
        "audit_risk_level",
        "support_status",
        "missing_evidence",
        "target_hash",
    ]
    for field in forbidden_fields:
        evidence = _evidence()
        evidence[field] = "leak"
        with pytest.raises(ValueError, match="forbidden student field"):
            build_student_input(evidence)


def test_leakage_scan_blocks_operator_payloads_gold_ids_and_completion_text() -> None:
    student = build_student_input(_evidence())
    corpus = build_retrieval_corpus([student])
    leaked = dict(student)
    leaked["expected_relation"] = "conflict_detect"

    with pytest.raises(LeakageViolation, match="expected_relation"):
        assert_no_leakage(
            [leaked, corpus],
            forbidden_signatures={
                "expected_relation": "conflict_detect",
            },
        )

    leaked_completion = dict(student)
    leaked_completion["prompt"] = "Audit risk: low. Supported: visible-capacity."

    with pytest.raises(LeakageViolation, match="target_completion"):
        assert_no_leakage(
            [leaked_completion],
            forbidden_signatures={
                "target_completion": "Audit risk: low. Supported: visible-capacity.",
            },
        )


def test_retrieval_corpus_scan_rejects_target_field_signatures() -> None:
    student = build_student_input(_evidence())
    corpus = build_retrieval_corpus([student])
    corpus[0]["visible_raw_observations"].append(
        {
            "field_path": "/target/soh_proxy",
            "value": 0.91,
            "unit": "ratio",
        }
    )

    with pytest.raises(LeakageViolation, match="soh_proxy"):
        assert_no_leakage([corpus], forbidden_signatures={"soh_proxy": "soh_proxy"})
