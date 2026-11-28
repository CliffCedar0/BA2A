from __future__ import annotations

from batteryclaw.audit_qlora.evidence_factory import EvidenceFactory
from batteryclaw.audit_qlora.variants import (
    CANONICAL_SLOTS,
    _with_derived_health,
    build_variants,
    build_variants_with_evidence,
)
from tests.test_audit_qlora_evidence_factory import _records


def _parent() -> dict[str, object]:
    return {
        "parent_id": "parent-001",
        "case_id": "case-001",
        "vehicle_id": "car_2",
        "max_cell_imbalance_v": 0.05,
        "charge_capacity_ah_proxy": 2.4,
        "capacity_soh": 0.91,
        "temperature_c": 25.0,
        "voltage_v": 3.72,
        "visible_claims": [
            "observed capacity requires review",
            "uncertain voltage trend observed",
        ],
        "evidence_refs": {
            "capacity_soh": "ref-capacity",
            "max_cell_imbalance_v": "ref-imbalance",
            "charge_capacity_ah_proxy": "ref-charge-capacity",
        },
    }


def _quantiles() -> dict[str, dict[str, float]]:
    return {
        "max_cell_imbalance_v": {
            "q01": 0.0,
            "q25": 0.03,
            "q50": 0.05,
            "q75": 0.08,
            "q99": 0.15,
        },
        "charge_capacity_ah_proxy": {
            "q01": 0.5,
            "q25": 1.8,
            "q50": 2.4,
            "q75": 3.0,
            "q99": 4.5,
        },
    }


def test_build_variants_emits_six_canonical_slots_with_lineage() -> None:
    variants = build_variants(_parent(), _quantiles(), seed=42)

    assert list(variants) == list(CANONICAL_SLOTS)
    for slot, variant in variants.items():
        assert variant["slot"] == slot
        assert variant["lineage"]["operator_version"] == "variant-operators/v1"
        assert variant["lineage"]["seed"] == 42
        assert "changed_paths" in variant["lineage"]


def test_health_variants_move_one_causal_family_and_recompute_risk() -> None:
    variants = build_variants(_parent(), _quantiles(), seed=42)
    clean = variants["clean"]["record"]
    worse = variants["health_worse"]["record"]
    better = variants["health_better"]["record"]

    assert worse["max_cell_imbalance_v"] > clean["max_cell_imbalance_v"]
    assert worse["capacity_soh"] < clean["capacity_soh"]
    assert worse["audit_risk_score"] >= clean["audit_risk_score"]
    assert variants["health_worse"]["lineage"]["changed_paths"] == [
        "/max_cell_imbalance_v"
    ]

    assert better["max_cell_imbalance_v"] < clean["max_cell_imbalance_v"]
    assert better["capacity_soh"] > clean["capacity_soh"]
    assert better["audit_risk_score"] <= clean["audit_risk_score"]
    assert variants["health_better"]["lineage"]["changed_paths"] == [
        "/max_cell_imbalance_v"
    ]


def test_text_and_representation_mutations_preserve_structured_values() -> None:
    variants = build_variants(_parent(), _quantiles(), seed=42)
    clean = variants["clean"]["record"]
    text = variants["text_mutation"]["record"]
    representation = variants["representation_mutation"]["record"]

    assert text["visible_claims"] == [
        "not conclusively established voltage trend measured",
        "measured capacity needs review",
    ]
    for key in [
        "max_cell_imbalance_v",
        "charge_capacity_ah_proxy",
        "capacity_soh",
        "audit_risk_score",
    ]:
        assert text[key] == clean[key]
        assert representation[key] == clean[key]

    assert representation["display_units"]["temperature_f"] == 77.0
    assert representation["display_units"]["voltage_mv"] == 3720


def test_hard_negative_injects_conflicting_claim_without_changing_clean_fields() -> None:
    variants = build_variants(_parent(), _quantiles(), seed=42)
    clean = variants["clean"]["record"]
    hard_negative = variants["hard_negative"]["record"]

    assert hard_negative["capacity_soh"] == clean["capacity_soh"]
    assert hard_negative["hard_negative_claim"] == {
        "claim_id": "hn-parent-001",
        "field": "capacity_soh",
        "asserted_value": 0.76,
        "true_reference_id": "ref-capacity",
    }
    assert variants["hard_negative"]["lineage"]["expected_relation"] == "conflict_detect"


def test_health_variant_uses_capacity_fallback_when_imbalance_cannot_move() -> None:
    quantiles = _quantiles()
    quantiles["max_cell_imbalance_v"] = {
        "q01": 0.05,
        "q25": 0.05,
        "q50": 0.05,
        "q75": 0.05,
        "q99": 0.05,
    }

    variants = build_variants(_parent(), quantiles, seed=42)

    assert variants["health_worse"]["lineage"]["changed_paths"] == [
        "/charge_capacity_ah_proxy"
    ]
    assert variants["health_worse"]["record"]["charge_capacity_ah_proxy"] < 2.4
    assert variants["health_better"]["lineage"]["changed_paths"] == [
        "/charge_capacity_ah_proxy"
    ]
    assert variants["health_better"]["record"]["charge_capacity_ah_proxy"] > 2.4


def test_health_better_uses_fallback_when_q01_clip_would_worsen_imbalance() -> None:
    parent = _parent()
    parent["max_cell_imbalance_v"] = 0.01
    quantiles = _quantiles()
    quantiles["max_cell_imbalance_v"]["q01"] = 0.03

    variants = build_variants(parent, quantiles, seed=42)

    clean = variants["clean"]["record"]
    better = variants["health_better"]
    assert better["lineage"]["changed_paths"] == [
        "/charge_capacity_ah_proxy"
    ]
    assert better["record"]["max_cell_imbalance_v"] == 0.01
    assert better["record"]["audit_risk_score"] <= clean["audit_risk_score"]


def test_risk_does_not_let_nonmonotonic_train_fitted_proxy_reverse_observation() -> None:
    clean = _with_derived_health(
        {
            **_parent(),
            "capacity_soh": 0.950739,
            "max_cell_imbalance_v": 0.027,
            "charge_capacity_ah_proxy": 6.16713,
        }
    )
    physically_better = _with_derived_health(
        {
            **_parent(),
            "capacity_soh": 0.930254,
            "max_cell_imbalance_v": 0.022,
            "charge_capacity_ah_proxy": 6.16713,
        }
    )

    assert physically_better["audit_risk_score"] <= clean["audit_risk_score"]


def test_production_variants_recompute_health_evidence_with_frozen_factory() -> None:
    records = _records()
    factory = EvidenceFactory(frozen_run_timestamp="2026-07-12T00:00:00Z")
    factory.fit(records)
    quantiles = {
        "max_cell_imbalance_v": {
            "q01": 0.0,
            "q25": 0.02,
            "q50": 0.03,
            "q75": 0.06,
            "q99": 0.15,
        },
        "charge_capacity_ah_proxy": {
            "q01": 0.05,
            "q25": 0.10,
            "q50": 0.15,
            "q75": 0.20,
            "q99": 0.30,
        },
    }

    variants = build_variants_with_evidence(
        records[1],
        quantiles,
        evidence_factory=factory,
        seed=42,
    )

    assert list(variants) == list(CANONICAL_SLOTS)
    clean = variants["clean"]
    worse = variants["health_worse"]
    better = variants["health_better"]
    assert worse["evidence"]["raw_features"]["max_cell_imbalance_v"] > (
        clean["evidence"]["raw_features"]["max_cell_imbalance_v"]
    )
    assert better["evidence"]["raw_features"]["max_cell_imbalance_v"] < (
        clean["evidence"]["raw_features"]["max_cell_imbalance_v"]
    )
    for variant in variants.values():
        assert variant["evidence"]["model_identity_hash"] == (
            factory.model_identity_hash
        )
        assert variant["record"]["capacity_soh"] == (
            variant["evidence"]["capacity_soh"]
        )
    hard = variants["hard_negative"]
    asserted = str(hard["record"]["hard_negative_claim"]["asserted_value"])
    assert any(asserted in str(claim) for claim in hard["evidence"]["visible_claims"])
