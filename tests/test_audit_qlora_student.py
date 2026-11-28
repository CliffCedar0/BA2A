from __future__ import annotations

import pytest

from batteryclaw.audit_qlora.contracts import validate_contract
from batteryclaw.audit_qlora.student import (
    build_retrieval_corpus,
    build_student_input,
    retrieve_family_excluded,
)


def _evidence(parent_id: str = "parent-001", *, split: str = "train") -> dict[str, object]:
    return {
        "parent_id": parent_id,
        "variant_id": "clean",
        "record_id": f"{parent_id}:clean",
        "split": split,
        "input_segment_metadata": {
            "vehicle_id": "car_2",
            "assessment_timestamp": "2026-07-12T00:00:00Z",
        },
        "raw_features": {
            "capacity_soh": 0.91,
            "max_cell_imbalance_v": 0.05,
            "charge_capacity_ah_proxy": 2.4,
        },
        "mechanism_model_outputs": {
            "capacity_decay_rate": 0.001,
            "resistance_proxy": 0.002,
        },
        "visible_claims": [
            {
                "claim_id": "visible-capacity",
                "text": "Capacity evidence is visible.",
            }
        ],
        "quality_flags": [],
    }


def test_build_student_input_uses_allowlist_and_validates_schema() -> None:
    student = build_student_input(_evidence())

    validate_contract("student_input", student)
    assert student["case_metadata"] == {
        "parent_id": "parent-001",
        "variant_id": "clean",
        "vehicle_id": "car_2",
        "split": "train",
    }
    assert all("provenance" in flag for flag in student["derived_flags"])
    assert "soh_proxy" not in str(student)
    assert "support_status" not in str(student)


def test_build_student_input_rejects_forbidden_target_fields() -> None:
    evidence = _evidence()
    evidence["soh_proxy"] = 0.91
    with pytest.raises(ValueError, match="forbidden student field"):
        build_student_input(evidence)

    evidence = _evidence()
    evidence["target_completion"] = {"claims": []}
    with pytest.raises(ValueError, match="forbidden student field"):
        build_student_input(evidence)


def test_retrieval_corpus_contains_only_train_student_projection() -> None:
    train = build_student_input(_evidence("parent-001", split="train"))
    validation = build_student_input(_evidence("parent-002", split="validation"))

    corpus = build_retrieval_corpus([train, validation])

    assert [doc["parent_id"] for doc in corpus] == ["parent-001"]
    assert set(corpus[0]) == {
        "record_id",
        "parent_id",
        "variant_id",
        "split",
        "public_case_metadata",
        "visible_raw_observations",
        "visible_claim_text",
        "raw_presence_bitmap",
        "policy_snippets",
        "provenance",
    }


def test_retrieval_excludes_query_parent_and_sibling_records() -> None:
    corpus = build_retrieval_corpus(
        [
            build_student_input(_evidence("parent-001", split="train")),
            build_student_input(
                {
                    **_evidence("parent-001", split="train"),
                    "variant_id": "health_worse",
                    "record_id": "parent-001:health_worse",
                }
            ),
            build_student_input(_evidence("parent-002", split="train")),
        ]
    )

    hits = retrieve_family_excluded(
        corpus,
        query_parent_id="parent-001",
        sibling_record_ids={"parent-001:clean", "parent-001:health_worse"},
        top_k=5,
    )

    assert [hit["parent_id"] for hit in hits] == ["parent-002"]
