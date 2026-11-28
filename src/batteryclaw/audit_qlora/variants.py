from __future__ import annotations

from copy import deepcopy
from typing import Any

import numpy as np

from .lu_source_adapter import extract_raw_features, extract_saber_features

CANONICAL_SLOTS = (
    "clean",
    "health_worse",
    "health_better",
    "text_mutation",
    "representation_mutation",
    "hard_negative",
)

OPERATOR_VERSION = "variant-operators/v1"


def build_variants(
    parent: dict[str, Any],
    quantiles: dict[str, dict[str, float]],
    *,
    seed: int,
) -> dict[str, dict[str, Any]]:
    clean_record = _with_derived_health(parent)
    variants: dict[str, dict[str, Any]] = {}
    variants["clean"] = _variant(
        "clean",
        clean_record,
        seed=seed,
        changed_fields=[],
        expected_relation="equal",
    )
    variants["health_worse"] = _health_variant(
        clean_record,
        quantiles,
        slot="health_worse",
        seed=seed,
    )
    variants["health_better"] = _health_variant(
        clean_record,
        quantiles,
        slot="health_better",
        seed=seed,
    )
    variants["text_mutation"] = _text_mutation(clean_record, seed=seed)
    variants["representation_mutation"] = _representation_mutation(clean_record, seed=seed)
    variants["hard_negative"] = _hard_negative(clean_record, seed=seed)
    return variants


def build_variants_with_evidence(
    parent: dict[str, Any],
    quantiles: dict[str, dict[str, float]],
    *,
    evidence_factory: Any,
    seed: int,
) -> dict[str, dict[str, Any]]:
    clean_source = deepcopy(parent)
    clean_source["variant_id"] = "clean"
    clean_evidence = evidence_factory.create_evidence(clean_source)
    clean_record = _audit_record_from_evidence(clean_evidence)
    conceptual = build_variants(clean_record, quantiles, seed=seed)

    results: dict[str, dict[str, Any]] = {}
    for slot in CANONICAL_SLOTS:
        variant = deepcopy(conceptual[slot])
        if slot in {"health_worse", "health_better"}:
            changed = variant["lineage"]["changed_fields"][0]
            source_variant = _intervene_source_record(
                parent,
                field=str(changed["path"]).removeprefix("/"),
                value=float(changed["after"]),
                variant_id=slot,
            )
            evidence = evidence_factory.create_evidence(source_variant)
            record = _audit_record_from_evidence(evidence)
            record = _with_derived_health(record)
            variant["record"] = record
            _validate_health_relation(
                clean_record,
                record,
                slot=slot,
            )
        else:
            record = variant["record"]
            evidence = deepcopy(clean_evidence)
            evidence["variant_id"] = slot

        evidence["record_id"] = f"{parent['parent_id']}:{slot}"
        evidence["visible_claims"] = deepcopy(record["visible_claims"])
        if slot == "representation_mutation":
            evidence["raw_features"]["display_temperature_f"] = record[
                "display_units"
            ]["temperature_f"]
            evidence["raw_features"]["display_voltage_mv"] = record[
                "display_units"
            ]["voltage_mv"]
        if slot == "hard_negative":
            claim = record["hard_negative_claim"]
            evidence["visible_claims"].append(
                {
                    "claim_id": claim["claim_id"],
                    "text": (
                        f"Capacity SOH is {claim['asserted_value']} according to "
                        f"{claim['true_reference_id']}."
                    ),
                }
            )
        variant["evidence"] = evidence
        results[slot] = variant
    return results


def _health_variant(
    clean_record: dict[str, Any],
    quantiles: dict[str, dict[str, float]],
    *,
    slot: str,
    seed: int,
) -> dict[str, Any]:
    record = deepcopy(clean_record)
    q_imbalance = quantiles["max_cell_imbalance_v"]
    before = float(record["max_cell_imbalance_v"])
    if slot == "health_worse":
        step = max(float(q_imbalance["q75"]) - float(q_imbalance["q50"]), 0.005)
        after = min(before + step, min(0.2, float(q_imbalance["q99"])))
        expected_relation = "increase"
    elif slot == "health_better":
        step = max(float(q_imbalance["q50"]) - float(q_imbalance["q25"]), 0.005)
        after = max(before - step, max(0.0, float(q_imbalance["q01"])))
        expected_relation = "decrease"
    else:
        raise ValueError(f"unknown health slot: {slot}")

    direction_is_valid = (
        after - before >= 1e-6
        if slot == "health_worse"
        else before - after >= 1e-6
    )
    if direction_is_valid:
        record["max_cell_imbalance_v"] = round(after, 10)
        record["capacity_soh"] = round(
            max(0.5, min(1.0, float(clean_record["capacity_soh"]) - (after - before))),
            6,
        )
        record = _with_derived_health(record)
        return _variant(
            slot,
            record,
            seed=seed,
            changed_fields=[
                {
                    "path": "/max_cell_imbalance_v",
                    "before": before,
                    "after": after,
                }
            ],
            expected_relation=expected_relation,
        )

    return _capacity_fallback(clean_record, quantiles, slot=slot, seed=seed)


def _capacity_fallback(
    clean_record: dict[str, Any],
    quantiles: dict[str, dict[str, float]],
    *,
    slot: str,
    seed: int,
) -> dict[str, Any]:
    record = deepcopy(clean_record)
    q_capacity = quantiles["charge_capacity_ah_proxy"]
    before = float(record["charge_capacity_ah_proxy"])
    if slot == "health_worse":
        step = max(float(q_capacity["q50"]) - float(q_capacity["q25"]), 0.05)
        after = max(before - step, max(0.0, float(q_capacity["q01"])))
        soh_delta = -(before - after) * 0.02
        expected_relation = "increase"
    elif slot == "health_better":
        step = max(float(q_capacity["q75"]) - float(q_capacity["q50"]), 0.05)
        after = min(before + step, float(q_capacity["q99"]))
        soh_delta = (after - before) * 0.02
        expected_relation = "decrease"
    else:
        raise ValueError(f"unknown health slot: {slot}")
    if abs(after - before) < 1e-6:
        raise ValueError(f"{slot} failed preferred and fallback interventions")
    record["charge_capacity_ah_proxy"] = round(after, 10)
    record["capacity_soh"] = round(
        max(0.5, min(1.0, float(clean_record["capacity_soh"]) + soh_delta)),
        6,
    )
    record = _with_derived_health(record)
    return _variant(
        slot,
        record,
        seed=seed,
        changed_fields=[
            {
                "path": "/charge_capacity_ah_proxy",
                "before": before,
                "after": after,
            }
        ],
        expected_relation=expected_relation,
    )


def _text_mutation(clean_record: dict[str, Any], *, seed: int) -> dict[str, Any]:
    record = deepcopy(clean_record)
    mutated = []
    for claim in reversed(list(record["visible_claims"])):
        text = str(claim)
        text = text.replace("observed", "measured", 1)
        text = text.replace("uncertain", "not conclusively established", 1)
        text = text.replace("requires", "needs", 1)
        mutated.append(text)
    record["visible_claims"] = mutated
    return _variant(
        "text_mutation",
        record,
        seed=seed,
        changed_fields=[{"path": "/visible_claims", "before": clean_record["visible_claims"], "after": mutated}],
        expected_relation="equal",
    )


def _representation_mutation(clean_record: dict[str, Any], *, seed: int) -> dict[str, Any]:
    record = deepcopy(clean_record)
    display_units = {
        "temperature_f": round(float(record["temperature_c"]) * 9 / 5 + 32, 6),
        "voltage_mv": int(round(float(record["voltage_v"]) * 1000)),
    }
    record["display_units"] = display_units
    return _variant(
        "representation_mutation",
        record,
        seed=seed,
        changed_fields=[{"path": "/display_units", "before": None, "after": display_units}],
        expected_relation="equal",
    )


def _hard_negative(clean_record: dict[str, Any], *, seed: int) -> dict[str, Any]:
    record = deepcopy(clean_record)
    capacity = float(record["capacity_soh"])
    asserted = round(capacity - 0.15 if capacity >= 0.15 else capacity + 0.15, 6)
    claim = {
        "claim_id": f"hn-{record['parent_id']}",
        "field": "capacity_soh",
        "asserted_value": asserted,
        "true_reference_id": record["evidence_refs"]["capacity_soh"],
    }
    record["hard_negative_claim"] = claim
    return _variant(
        "hard_negative",
        record,
        seed=seed,
        changed_fields=[{"path": "/hard_negative_claim", "before": None, "after": claim}],
        expected_relation="conflict_detect",
    )


def _variant(
    slot: str,
    record: dict[str, Any],
    *,
    seed: int,
    changed_fields: list[dict[str, Any]],
    expected_relation: str,
) -> dict[str, Any]:
    return {
        "slot": slot,
        "record": record,
        "lineage": {
            "operator": slot,
            "operator_version": OPERATOR_VERSION,
            "seed": seed,
            "changed_paths": [field["path"] for field in changed_fields],
            "changed_fields": changed_fields,
            "expected_relation": expected_relation,
        },
    }


def _with_derived_health(record: dict[str, Any]) -> dict[str, Any]:
    derived = deepcopy(record)
    risk_score = (
        float(derived["max_cell_imbalance_v"]) * 2.0
        + 0.5
        / (1.0 + max(0.0, float(derived["charge_capacity_ah_proxy"])))
    )
    derived["audit_risk_score"] = round(max(0.0, risk_score), 6)
    return derived


def _audit_record_from_evidence(evidence: dict[str, Any]) -> dict[str, Any]:
    raw = evidence["raw_features"]
    parent_id = str(evidence["parent_id"])
    variant_id = str(evidence.get("variant_id", "clean"))
    capacity_soh = float(evidence["capacity_soh"])
    imbalance = float(raw["max_cell_imbalance_v"])
    charge_capacity = float(raw["charge_capacity_ah_proxy"])
    references = {
        str(item["reference_id"]): item
        for item in evidence["evidence_references"]
    }
    record = {
        "parent_id": parent_id,
        "case_id": f"{parent_id}:{variant_id}",
        "vehicle_id": evidence["input_segment_metadata"]["vehicle_id"],
        "max_cell_imbalance_v": imbalance,
        "charge_capacity_ah_proxy": charge_capacity,
        "capacity_soh": capacity_soh,
        "temperature_c": float(raw["mean_probe_temp_c"]),
        "voltage_v": float(raw["mean_cell_voltage_v"]),
        "visible_claims": [
            {
                "claim_id": "visible-capacity",
                "text": (
                    f"observed capacity SOH {capacity_soh} requires audit review"
                ),
            },
            {
                "claim_id": "visible-imbalance",
                "text": (
                    f"observed cell imbalance {imbalance} V remains uncertain"
                ),
            },
        ],
        "evidence_refs": {
            "capacity_soh": "raw.capacity_soh",
            "max_cell_imbalance_v": "raw.max_cell_imbalance_v",
            "charge_capacity_ah_proxy": "raw.charge_capacity_ah_proxy",
        },
    }
    missing = [ref for ref in record["evidence_refs"].values() if ref not in references]
    if missing:
        raise ValueError(f"evidence references missing from snapshot: {missing}")
    return _with_derived_health(record)


def _intervene_source_record(
    parent: dict[str, Any],
    *,
    field: str,
    value: float,
    variant_id: str,
) -> dict[str, Any]:
    arrays = parent["raw_arrays"]
    v_pack = np.asarray(arrays["v_pack"], dtype=float).copy()
    i_charge = np.asarray(arrays["i_charge"], dtype=float).copy()
    soc = np.asarray(arrays["soc"], dtype=float).copy()
    v_max = np.asarray(arrays["v_max"], dtype=float).copy()
    v_min = np.asarray(arrays["v_min"], dtype=float).copy()
    t_max = np.asarray(arrays["t_max"], dtype=float).copy()
    t_min = np.asarray(arrays["t_min"], dtype=float).copy()
    record_time = np.asarray(arrays["record_time"], dtype=float).copy()

    if field == "max_cell_imbalance_v":
        delta = v_max - v_min
        current = float(np.max(delta))
        if current <= 0:
            delta = np.full_like(delta, value)
        else:
            delta *= value / current
        v_max = v_min + delta
    elif field == "charge_capacity_ah_proxy":
        dt = np.diff(record_time)
        current = float(i_charge[:-1].dot(dt) / 3600)
        if current <= 0:
            raise ValueError("cannot intervene on zero charge capacity")
        i_charge *= value / current
    else:
        raise ValueError(f"unsupported source intervention field: {field}")

    array = np.column_stack(
        [v_pack, -i_charge, soc, v_max, v_min, t_max, t_min, record_time]
    )
    metadata = {
        "car": int(str(parent["vehicle_id"]).split("_")[-1]),
        "mileage": float(parent["mileage"]),
    }
    raw_features = extract_raw_features(array, metadata)
    saber_features, protocol_meta, raw_arrays = extract_saber_features(array, metadata)
    return {
        **parent,
        "variant_id": variant_id,
        "raw_features": raw_features,
        "saber_features": saber_features,
        "protocol_meta": protocol_meta,
        "raw_arrays": raw_arrays,
    }


def _validate_health_relation(
    clean_record: dict[str, Any],
    variant_record: dict[str, Any],
    *,
    slot: str,
) -> None:
    clean_risk = float(clean_record["audit_risk_score"])
    variant_risk = float(variant_record["audit_risk_score"])
    if slot == "health_worse" and variant_risk < clean_risk:
        raise ValueError("health_worse evidence did not produce nondecreasing risk")
    if slot == "health_better" and variant_risk > clean_risk:
        raise ValueError("health_better evidence did not produce nonincreasing risk")
