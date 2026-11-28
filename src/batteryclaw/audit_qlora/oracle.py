from __future__ import annotations

from typing import Any

from .contracts import validate_contract


def build_oracle(variant: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    record = variant["record"]
    lineage = variant["lineage"]

    claims = [_capacity_claim(record)]
    if "hard_negative_claim" in record:
        claims.append(_hard_negative_claim(record["hard_negative_claim"]))
    claims = sorted(claims, key=lambda claim: claim["claim_id"])

    risk = _risk_level(float(record["audit_risk_score"]))
    supported_ids = sorted(
        claim["claim_id"] for claim in claims if claim["support_status"] == "supported"
    )
    other_ids = sorted(
        claim["claim_id"] for claim in claims if claim["support_status"] != "supported"
    )
    completion = {
        "schema_version": "completion/v1",
        "case_id": record["case_id"],
        "claims": claims,
        "missing_evidence": [],
        "uncertainty": {
            "level": "low" if risk in {"low", "medium"} else "medium",
            "reasons": ["oracle recomputed from visible evidence"],
        },
        "audit_risk_level": risk,
        "audit_summary": (
            f"Audit risk: {risk}. Supported: {_ids_or_none(supported_ids)}. "
            f"Other findings: {_ids_or_none(other_ids)}. Missing evidence: none."
        ),
    }
    eval_gold = {
        "schema_version": "eval-gold/v1",
        "completion": completion,
        "sidecar": {
            "parent_id": record["parent_id"],
            "variant_id": variant["slot"],
            "operator": lineage["operator"],
            "changed_fields": lineage["changed_fields"],
            "expected_relation": lineage["expected_relation"],
            "scoring_eligibility": {
                "numeric": True,
                "direction": variant["slot"] in {"health_worse", "health_better"},
                "invariance": variant["slot"] in {
                    "text_mutation",
                    "representation_mutation",
                },
                "hard_negative": variant["slot"] == "hard_negative",
            },
            "numeric_tolerances": {
                "capacity_soh": {
                    "absolute": 0.001,
                    "relative": 0.0,
                }
            },
        },
    }
    validate_contract("completion", completion)
    validate_contract("eval_gold", eval_gold)
    return completion, eval_gold


def _capacity_claim(record: dict[str, Any]) -> dict[str, Any]:
    ref = record["evidence_refs"]["capacity_soh"]
    return {
        "claim_id": "claim-capacity",
        "support_status": "supported",
        "evidence_refs": [ref],
        "numeric_assertions": [
            {
                "key": "capacity_soh",
                "value": round(float(record["capacity_soh"]), 6),
                "unit": "ratio",
                "reference_id": ref,
            }
        ],
        "rationale": f"Evidence {ref} supports claim claim-capacity.",
    }


def _hard_negative_claim(claim: dict[str, Any]) -> dict[str, Any]:
    return {
        "claim_id": claim["claim_id"],
        "support_status": "conflict",
        "evidence_refs": [claim["true_reference_id"]],
        "numeric_assertions": [
            {
                "key": claim["field"],
                "value": float(claim["asserted_value"]),
                "unit": "ratio",
                "reference_id": claim["true_reference_id"],
            }
        ],
        "rationale": (
            f"Evidence {claim['true_reference_id']} conflicts with claim "
            f"{claim['claim_id']}."
        ),
    }


def _risk_level(score: float) -> str:
    if score < 0.2:
        return "low"
    if score < 0.35:
        return "medium"
    if score < 0.6:
        return "high"
    return "critical"


def _ids_or_none(ids: list[str]) -> str:
    return ",".join(ids) if ids else "none"
