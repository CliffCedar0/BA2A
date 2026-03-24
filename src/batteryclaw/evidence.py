from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path

from .features import FeatureBundle
from .segments import DEFAULT_VOLTAGE_WINDOW, Segment


def build_evidence(
    *,
    source_file: Path,
    vehicle_id: str,
    segment: Segment | None,
    features: FeatureBundle | None,
    model_output: dict[str, object] | None,
    quality_flags: list[str],
    status: str,
    insufficiency_reasons: list[str],
    evidence_package: dict[str, object],
    perception_summary: dict[str, object],
    perception_experiments: dict[str, object],
    ground_truth_soh: float | None = None,
) -> dict[str, object]:
    voltage_window = {
        "start_v": DEFAULT_VOLTAGE_WINDOW[0],
        "end_v": DEFAULT_VOLTAGE_WINDOW[1],
        "observed_min_v": segment.voltage_min if segment else None,
        "observed_max_v": segment.voltage_max if segment else None,
    }
    modalities_present = features.modalities_present if features else {
        "feature_map_2d": False,
        "sequence_count": 0,
        "point_feature_count": 0,
    }
    ocv_status = (model_output or {}).get("ocv_status", "fallback_bms_soc")
    label_method = "liu_ocv_ah" if ocv_status == "ocv_table_present" else "bms_soc_fallback"
    soh_estimate = {
        "value": (model_output or {}).get("value"),
        "unit": "fraction",
        "model_mode": (model_output or {}).get("model_mode"),
    }
    uncertainty = {
        "absolute": (model_output or {}).get("uncertainty_abs"),
        "confidence_label": (model_output or {}).get("confidence_label"),
        "downgraded": ocv_status != "ocv_table_present",
    }
    evaluation_metrics = _build_metrics(features, model_output, quality_flags, status, ground_truth_soh)
    applicability_boundary = _build_boundary(ocv_status, quality_flags, status)
    claim_trace = _build_claim_trace(status, vehicle_id, quality_flags, ocv_status, model_output)

    return {
        "status": status,
        "source_files": [str(source_file.resolve())],
        "vehicle_id": vehicle_id,
        "segment_id": None if segment is None else f"segment-{segment.start_index}-{segment.end_index}",
        "label_method": label_method,
        "ocv_status": ocv_status,
        "voltage_window": voltage_window,
        "quality_flags": quality_flags,
        "modalities_present": modalities_present,
        "soh_estimate": soh_estimate,
        "capacity_soh": perception_summary.get("capacity_soh"),
        "energy_soh": perception_summary.get("energy_soh"),
        "uncertainty": uncertainty,
        "evaluation_metrics": evaluation_metrics,
        "applicability_boundary": applicability_boundary,
        "claim_trace": claim_trace,
        "insufficiency_reasons": insufficiency_reasons,
        "agent_chain": {
            "perception_agent": {
                "standardized_soh": perception_summary,
                "experiments": perception_experiments,
            },
            "computation_agent": {
                "evidence_package": evidence_package,
            },
        },
        "artifact_hashes": {
            "source_sha256": _hash_file(source_file),
            "report_sha256": "",
            "evidence_sha256": "",
        },
        "feature_summary": None if features is None else {
            "point_features": features.point_features,
        },
    }


def finalize_artifact_hashes(evidence: dict[str, object], report_text: str) -> dict[str, object]:
    evidence["artifact_hashes"]["report_sha256"] = sha256(report_text.encode("utf-8")).hexdigest()
    # Set evidence_sha256 to the empty-string sentinel before serializing so that
    # the hash is computed over a deterministic representation.  A verifier must
    # reset this field to "" and re-hash to confirm integrity.
    evidence["artifact_hashes"]["evidence_sha256"] = ""
    serialized = json.dumps(evidence, indent=2, sort_keys=True, ensure_ascii=True)
    evidence["artifact_hashes"]["evidence_sha256"] = sha256(serialized.encode("utf-8")).hexdigest()
    return evidence


def verify_evidence_hash(evidence: dict[str, object]) -> bool:
    """Re-derive the evidence hash and check it matches the stored value.

    Verification follows the same self-hashing protocol used by
    ``finalize_artifact_hashes``: the ``evidence_sha256`` field is temporarily
    replaced with the empty-string sentinel before serialization so that the
    computed digest matches the one produced at finalization time.
    """
    stored_hash = evidence["artifact_hashes"]["evidence_sha256"]
    evidence["artifact_hashes"]["evidence_sha256"] = ""
    serialized = json.dumps(evidence, indent=2, sort_keys=True, ensure_ascii=True)
    computed_hash = sha256(serialized.encode("utf-8")).hexdigest()
    evidence["artifact_hashes"]["evidence_sha256"] = stored_hash
    return computed_hash == stored_hash


def _build_metrics(
    features: FeatureBundle | None,
    model_output: dict[str, object] | None,
    quality_flags: list[str],
    status: str,
    ground_truth_soh: float | None = None,
) -> dict[str, object]:
    if status != "ok" or features is None or model_output is None:
        return {
            "error_metrics": {"mae": None, "rmse": None, "mape": None, "max_ae": None},
            "repeatability_proxy": "not_available",
            "calibration_proxy": "not_available",
            "reliability_proxy": "low",
        }

    points = features.point_features
    reliability_score = 1.0
    reliability_score -= min(points["max_cell_imbalance_v"] * 4.0, 0.2)
    reliability_score -= 0.15 if quality_flags else 0.0
    reliability_score -= 0.15 if model_output["ocv_status"] != "ocv_table_present" else 0.0
    reliability_score = max(0.0, min(1.0, reliability_score))

    # Compute error metrics when ground truth is available
    error_metrics: dict[str, float | None] = {"mae": None, "rmse": None, "mape": None, "max_ae": None}
    if ground_truth_soh is not None:
        predicted = float(model_output["value"])
        ae = abs(predicted - ground_truth_soh)
        error_metrics["mae"] = round(ae, 6)
        error_metrics["rmse"] = round(ae, 6)  # single-sample RMSE = MAE
        error_metrics["max_ae"] = round(ae, 6)
        if ground_truth_soh != 0:
            error_metrics["mape"] = round(ae / ground_truth_soh, 6)

    return {
        "error_metrics": error_metrics,
        "repeatability_proxy": {
            "method": "single_segment_consistency",
            "value": round(max(0.0, 1.0 - points["max_cell_imbalance_v"] * 10.0), 4),
        },
        "calibration_proxy": {
            "method": "uncertainty_coverage_proxy",
            "value": round(max(0.0, 1.0 - float(model_output["uncertainty_abs"])), 4),
        },
        "reliability_proxy": {
            "label": "guarded" if reliability_score < 0.75 else "usable",
            "value": round(reliability_score, 4),
        },
    }


def _build_boundary(ocv_status: str, quality_flags: list[str], status: str) -> dict[str, object]:
    notes = []
    if ocv_status != "ocv_table_present":
        notes.append("OCV lookup table is unavailable; BMS-SOC fallback reduces comparability to the original Liu labeling workflow.")
    if "voltage_window_missing" in quality_flags:
        notes.append("The charging data do not fully span the required Liu voltage window [3.90 V, 4.05 V].")
    if status != "ok":
        notes.append("This artifact is not disclosure-grade and should not be used as a final SOH claim.")
    return {"notes": notes}


def _build_claim_trace(
    status: str,
    vehicle_id: str,
    quality_flags: list[str],
    ocv_status: str,
    model_output: dict[str, object] | None,
) -> list[dict[str, object]]:
    confidence_label = (model_output or {}).get("confidence_label", "insufficient")
    model_mode = str((model_output or {}).get("model_mode", "unknown"))
    claims = [
        {
            "claim_id": "source-vehicle",
            "text": f"Vehicle identifier resolved to {vehicle_id}.",
            "evidence_refs": ["source_files[0]"],
            "confidence_label": "high",
            "provenance_chain": [
                {"agent": "perception", "artifact": "source_file", "field": "vehicle_id"},
                {"agent": "triage", "source": vehicle_id, "field": "source_files[0]"},
            ],
        },
        {
            "claim_id": "ocv-status",
            "text": f"OCV handling mode is {ocv_status}.",
            "evidence_refs": ["ocv_status"],
            "confidence_label": "high",
            "provenance_chain": [
                {"agent": "computation", "artifact": "evidence_package", "field": "ocv_status"},
                {"agent": "perception", "artifact": "model_output", "field": "ocv_status"},
            ],
        },
    ]
    if status == "ok" and model_output is not None:
        claims.append(
            {
                "claim_id": "soh-estimate",
                "text": f"SOH estimate is {model_output['value']:.4f} with uncertainty {model_output['uncertainty_abs']:.4f}.",
                "evidence_refs": ["soh_estimate.value", "uncertainty.absolute"],
                "confidence_label": confidence_label,
                "provenance_chain": [
                    {"agent": "audit", "artifact": "constrained_report", "field": "soh_assessment"},
                    {"agent": "computation", "artifact": "evidence_package", "field": "capacity_soh"},
                    {"agent": "perception", "artifact": "standardized_soh", "field": "capacity_soh"},
                    {"agent": "perception", "source": "model.evaluate_soh", "model_mode": model_mode},
                ],
            }
        )
    if quality_flags:
        claims.append(
            {
                "claim_id": "quality-flags",
                "text": f"Quality flags raised: {', '.join(quality_flags)}.",
                "evidence_refs": ["quality_flags"],
                "confidence_label": "high",
                "provenance_chain": [
                    {"agent": "computation", "artifact": "evidence_package", "field": "quality_flags"},
                    {"agent": "perception", "artifact": "quality_flags", "field": "validate_sequence_consistency"},
                    {"agent": "triage", "source": "ingest.load_liu_csv", "field": "sequence_validation"},
                ],
            }
        )
    return claims


def _hash_file(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()
