from __future__ import annotations

from copy import deepcopy
from typing import Any

from .canonical import canonical_bytes, sha256_bytes


STATUS_CLASSES = ("supported", "unsupported", "conflict", "uncertain")


class MetricGlobalFailure(RuntimeError):
    pass


def claim_status_macro_f1(
    gold_status_by_claim: dict[str, str],
    pred_status_by_claim: dict[str, str],
) -> float:
    scores = []
    keys = set(gold_status_by_claim) | set(pred_status_by_claim)
    for klass in STATUS_CLASSES:
        tp = sum(
            1
            for key in keys
            if gold_status_by_claim.get(key) == klass
            and pred_status_by_claim.get(key) == klass
        )
        fp = sum(
            1
            for key in keys
            if gold_status_by_claim.get(key) != klass
            and pred_status_by_claim.get(key) == klass
        )
        fn = sum(
            1
            for key in keys
            if gold_status_by_claim.get(key) == klass
            and pred_status_by_claim.get(key) != klass
        )
        scores.append(_f1_from_counts(tp, fp, fn))
    return sum(scores) / len(scores)


def evidence_reference_f1(
    gold_claims: list[dict[str, Any]],
    pred_claims: list[dict[str, Any]],
) -> dict[str, float]:
    gold_pairs = _claim_ref_pairs(gold_claims)
    pred_pairs = _claim_ref_pairs(pred_claims)
    return _set_prf(gold_pairs, pred_pairs)


def numeric_fidelity(
    gold_claims: list[dict[str, Any]],
    pred_claims: list[dict[str, Any]],
    *,
    tolerances: dict[str, dict[str, float]],
) -> dict[str, float]:
    gold_items = _numeric_items(gold_claims)
    pred_items = _numeric_items(pred_claims)
    matched_gold: set[int] = set()
    true_positive = 0
    for pred in pred_items:
        for index, gold in enumerate(gold_items):
            if index in matched_gold:
                continue
            if _numeric_match(gold, pred, tolerances):
                matched_gold.add(index)
                true_positive += 1
                break
    precision = (
        true_positive / len(pred_items) if pred_items else (1.0 if not gold_items else 0.0)
    )
    recall = (
        true_positive / len(gold_items) if gold_items else (1.0 if not pred_items else 0.0)
    )
    return {
        "precision": precision,
        "recall": recall,
        "f1": _f1(precision, recall),
    }


def score_direction(
    *,
    clean_risk: float,
    variant_risk: float,
    expected_relation: str,
) -> float:
    if expected_relation == "increase":
        return 1.0 if variant_risk >= clean_risk else 0.0
    if expected_relation == "decrease":
        return 1.0 if variant_risk <= clean_risk else 0.0
    if expected_relation == "nonincrease":
        return 1.0 if variant_risk <= clean_risk else 0.0
    if expected_relation == "nondecrease":
        return 1.0 if variant_risk >= clean_risk else 0.0
    if expected_relation == "equal":
        return 1.0 if variant_risk == clean_risk else 0.0
    raise ValueError(f"direction score is not defined for {expected_relation}")


def score_mutation_invariance(
    *,
    clean_completion_hash: str,
    variant_completion_hash: str,
) -> float:
    return 1.0 if clean_completion_hash == variant_completion_hash else 0.0


def score_hard_negative(claims: list[dict[str, Any]]) -> float:
    for claim in claims:
        if str(claim.get("claim_id", "")).startswith("hn-") and claim.get(
            "support_status"
        ) in {"conflict", "unsupported"}:
            return 1.0
    return 0.0


def score_status_row(row: dict[str, Any]) -> dict[str, Any]:
    if row.get("status") != "ok":
        return _worst_row(row_failed=True)
    gold = row.get("gold")
    if isinstance(gold, dict) and "unresolved_reference" in gold:
        raise MetricGlobalFailure(
            f"unresolved gold reference: {gold['unresolved_reference']}"
        )
    prediction = row.get("prediction")
    if isinstance(prediction, dict) and "unresolved_reference" in prediction:
        failed = _worst_row(row_failed=True)
        failed["failure_reason"] = "unresolved prediction reference"
        return failed
    return {
        "row_failed": False,
        "schema_validity": 1.0,
    }


def score_completion_families(
    rows: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    from .contracts import validate_contract

    scored: list[dict[str, Any]] = []
    for row in rows:
        base = deepcopy(row)
        if row.get("status") != "ok":
            scored.append({**base, **_worst_row(row_failed=True)})
            continue
        prediction = row.get("prediction")
        gold = row.get("gold")
        if not isinstance(prediction, dict) or not isinstance(gold, dict):
            scored.append({**base, **_worst_row(row_failed=True)})
            continue
        gold_completion = gold.get("completion")
        sidecar = gold.get("sidecar")
        if not isinstance(gold_completion, dict) or not isinstance(sidecar, dict):
            raise MetricGlobalFailure("gold completion or sidecar is missing")
        try:
            validate_contract("completion", prediction)
        except Exception as exc:  # noqa: BLE001 - malformed predictions are row failures.
            failed = _worst_row(row_failed=True)
            failed["failure_reason"] = f"invalid completion: {exc}"
            scored.append({**base, **failed})
            continue

        gold_status = {
            str(claim["claim_id"]): str(claim["support_status"])
            for claim in gold_completion["claims"]
        }
        pred_status = {
            str(claim["claim_id"]): str(claim["support_status"])
            for claim in prediction["claims"]
        }
        reference = evidence_reference_f1(
            gold_completion["claims"],
            prediction["claims"],
        )
        numeric = numeric_fidelity(
            gold_completion["claims"],
            prediction["claims"],
            tolerances=sidecar.get("numeric_tolerances", {}),
        )
        slot = str(row.get("slot") or row.get("variant_id") or "")
        scored.append(
            {
                **base,
                "row_failed": False,
                "schema_validity": 1.0,
                "claim_status_macro_f1": claim_status_macro_f1(
                    gold_status,
                    pred_status,
                ),
                "evidence_reference_f1": reference["f1"],
                "numeric_fidelity": numeric["f1"],
                "counterfactual_direction_accuracy": 1.0,
                "mutation_invariance": 1.0,
                "hard_negative_detection_rate": (
                    score_hard_negative(prediction["claims"])
                    if slot == "hard_negative"
                    else 1.0
                ),
            }
        )

    by_parent: dict[str, list[dict[str, Any]]] = {}
    for row in scored:
        by_parent.setdefault(str(row.get("parent_id")), []).append(row)
    risk_rank = {"low": 0.0, "medium": 1.0, "high": 2.0, "critical": 3.0}
    for family in by_parent.values():
        clean = next(
            (
                row
                for row in family
                if str(row.get("slot") or row.get("variant_id")) == "clean"
                and not row.get("row_failed")
            ),
            None,
        )
        for row in family:
            if row.get("row_failed"):
                continue
            slot = str(row.get("slot") or row.get("variant_id"))
            if slot in {"health_worse", "health_better"}:
                if clean is None:
                    row["counterfactual_direction_accuracy"] = 0.0
                else:
                    expected = row["gold"]["sidecar"]["expected_relation"]
                    row["counterfactual_direction_accuracy"] = score_direction(
                        clean_risk=risk_rank[clean["prediction"]["audit_risk_level"]],
                        variant_risk=risk_rank[row["prediction"]["audit_risk_level"]],
                        expected_relation=expected,
                    )
            if slot in {"text_mutation", "representation_mutation"}:
                if clean is None:
                    row["mutation_invariance"] = 0.0
                else:
                    row["mutation_invariance"] = score_mutation_invariance(
                        clean_completion_hash=_structured_completion_hash(
                            clean["prediction"]
                        ),
                        variant_completion_hash=_structured_completion_hash(
                            row["prediction"]
                        ),
                    )
    return scored


def _worst_row(*, row_failed: bool) -> dict[str, Any]:
    return {
        "row_failed": row_failed,
        "schema_validity": 0.0,
        "claim_status_macro_f1": 0.0,
        "evidence_reference_f1": 0.0,
        "numeric_fidelity": 0.0,
        "counterfactual_direction_accuracy": 0.0,
        "mutation_invariance": 0.0,
        "hard_negative_detection_rate": 0.0,
    }


def _claim_ref_pairs(claims: list[dict[str, Any]]) -> set[tuple[str, str]]:
    return {
        (str(claim["claim_id"]), str(ref))
        for claim in claims
        for ref in claim.get("evidence_refs", [])
    }


def _numeric_items(claims: list[dict[str, Any]]) -> list[dict[str, Any]]:
    items = []
    for claim in claims:
        for assertion in claim.get("numeric_assertions", []):
            item = dict(assertion)
            item["claim_id"] = claim["claim_id"]
            items.append(item)
    return items


def _numeric_match(
    gold: dict[str, Any],
    pred: dict[str, Any],
    tolerances: dict[str, dict[str, float]],
) -> bool:
    key = str(gold["key"])
    if (
        gold["claim_id"] != pred.get("claim_id")
        or key != pred.get("key")
        or gold["unit"] != pred.get("unit")
        or gold["reference_id"] != pred.get("reference_id")
    ):
        return False
    tolerance = float(tolerances.get(key, {}).get("absolute", 0.0))
    return abs(float(gold["value"]) - float(pred["value"])) <= tolerance


def _set_prf(
    gold: set[tuple[str, str]],
    pred: set[tuple[str, str]],
) -> dict[str, float]:
    tp = len(gold & pred)
    precision = tp / len(pred) if pred else (1.0 if not gold else 0.0)
    recall = tp / len(gold) if gold else (1.0 if not pred else 0.0)
    return {
        "precision": precision,
        "recall": recall,
        "f1": _f1(precision, recall),
    }


def _f1_from_counts(tp: int, fp: int, fn: int) -> float:
    if tp == 0 and fp == 0 and fn == 0:
        return 1.0
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    return _f1(precision, recall)


def _structured_completion_hash(completion: dict[str, Any]) -> str:
    projection = {
        "claims": [
            {
                "claim_id": claim["claim_id"],
                "support_status": claim["support_status"],
                "evidence_refs": claim["evidence_refs"],
                "numeric_assertions": claim.get("numeric_assertions", []),
            }
            for claim in completion["claims"]
        ],
        "missing_evidence": completion["missing_evidence"],
        "uncertainty": completion["uncertainty"],
        "audit_risk_level": completion["audit_risk_level"],
    }
    return sha256_bytes(canonical_bytes(projection))


def _f1(precision: float, recall: float) -> float:
    if precision + recall == 0:
        return 0.0
    return 2 * precision * recall / (precision + recall)
