from __future__ import annotations

import pytest

from batteryclaw.audit_qlora.metrics import (
    MetricGlobalFailure,
    claim_status_macro_f1,
    evidence_reference_f1,
    numeric_fidelity,
    score_direction,
    score_hard_negative,
    score_completion_families,
    score_mutation_invariance,
    score_status_row,
)


def _claim(claim_id: str, status: str, refs: list[str], value: float | None = None):
    claim = {
        "claim_id": claim_id,
        "support_status": status,
        "evidence_refs": refs,
        "rationale": f"Evidence {','.join(refs) or 'none'} supports claim {claim_id}.",
    }
    if value is not None:
        claim["numeric_assertions"] = [
            {
                "key": "capacity_soh",
                "value": value,
                "unit": "ratio",
                "reference_id": refs[0],
            }
        ]
    return claim


def test_claim_status_macro_f1_uses_fixed_four_classes() -> None:
    gold = {
        "a": "supported",
        "b": "unsupported",
        "c": "conflict",
        "d": "uncertain",
    }
    pred = {
        "a": "supported",
        "b": "supported",
        "c": "conflict",
        "d": "uncertain",
    }

    assert claim_status_macro_f1(gold, pred) == pytest.approx(
        (2 / 3 + 0 + 1 + 1) / 4
    )


def test_evidence_reference_f1_is_claim_scoped() -> None:
    gold = [_claim("a", "supported", ["r1"])]
    wrong_claim = [_claim("b", "supported", ["r1"])]

    assert evidence_reference_f1(gold, wrong_claim) == {
        "precision": 0.0,
        "recall": 0.0,
        "f1": 0.0,
    }


def test_numeric_fidelity_matches_key_value_unit_and_reference() -> None:
    gold = [_claim("a", "supported", ["r1"], value=0.91)]
    pred = [_claim("a", "supported", ["r1"], value=0.9104)]
    bad = [_claim("a", "supported", ["r1"], value=0.93)]

    assert (
        numeric_fidelity(gold, pred, tolerances={"capacity_soh": {"absolute": 0.001}})[
            "f1"
        ]
        == 1.0
    )
    assert (
        numeric_fidelity(gold, bad, tolerances={"capacity_soh": {"absolute": 0.001}})[
            "f1"
        ]
        == 0.0
    )


def test_direction_invariance_and_hard_negative_metrics() -> None:
    assert (
        score_direction(clean_risk=0.2, variant_risk=0.4, expected_relation="increase")
        == 1.0
    )
    assert (
        score_direction(clean_risk=0.2, variant_risk=0.1, expected_relation="increase")
        == 0.0
    )
    assert (
        score_mutation_invariance(
            clean_completion_hash="abc",
            variant_completion_hash="abc",
        )
        == 1.0
    )
    assert (
        score_mutation_invariance(
            clean_completion_hash="abc",
            variant_completion_hash="def",
        )
        == 0.0
    )
    assert score_hard_negative([_claim("hn-parent", "conflict", ["r1"])]) == 1.0
    assert score_hard_negative([_claim("hn-parent", "supported", ["r1"])]) == 0.0


def test_status_row_failure_gets_worst_scores_and_unresolved_gold_is_global() -> None:
    failed = score_status_row({"status": "failed", "error": "timeout"})

    assert failed["row_failed"] is True
    assert failed["schema_validity"] == 0.0
    assert failed["claim_status_macro_f1"] == 0.0
    assert failed["evidence_reference_f1"] == 0.0

    with pytest.raises(MetricGlobalFailure, match="unresolved gold"):
        score_status_row(
            {"status": "ok", "prediction": {}, "gold": {"unresolved_reference": "r1"}}
        )


def test_completion_family_scoring_computes_all_seven_selection_metrics() -> None:
    def completion(case_id: str, risk: str, *, hard: bool = False):
        claims = [_claim("claim-capacity", "supported", ["raw.capacity_soh"], 0.91)]
        if hard:
            claims.append(_claim("hn-parent", "conflict", ["raw.capacity_soh"], 0.76))
        return {
            "schema_version": "completion/v1",
            "case_id": case_id,
            "claims": claims,
            "missing_evidence": [],
            "uncertainty": {"level": "low", "reasons": ["visible evidence"]},
            "audit_risk_level": risk,
            "audit_summary": f"risk {risk}",
        }

    rows = []
    for slot, risk, relation in (
        ("clean", "medium", "equal"),
        ("health_worse", "high", "increase"),
        ("text_mutation", "medium", "equal"),
        ("hard_negative", "medium", "conflict_detect"),
    ):
        gold_completion = completion(
            f"parent-1:{slot}",
            risk,
            hard=slot == "hard_negative",
        )
        rows.append(
            {
                "status": "ok",
                "parent_id": "parent-1",
                "slot": slot,
                "prediction": gold_completion,
                "gold": {
                    "completion": gold_completion,
                    "sidecar": {
                        "expected_relation": relation,
                        "numeric_tolerances": {
                            "capacity_soh": {"absolute": 0.001, "relative": 0.0}
                        },
                    },
                },
            }
        )

    scored = score_completion_families(rows)

    for row in scored:
        assert all(
            row[metric] == 1.0
            for metric in (
                "schema_validity",
                "claim_status_macro_f1",
                "evidence_reference_f1",
                "numeric_fidelity",
                "counterfactual_direction_accuracy",
                "mutation_invariance",
                "hard_negative_detection_rate",
            )
        )
