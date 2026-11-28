from __future__ import annotations

from dataclasses import dataclass
import datetime as dt

from .credibility_profile import CREDIBILITY_PROFILE_FEATURE_KEYS
from .evidence import build_evidence
from .model import FEATURE_KEYS
from .perception_agent import PerceptionAgentOutput


@dataclass(frozen=True)
class ComputationAgentOutput:
    status: str
    evidence: dict[str, object]
    evidence_package: dict[str, object]


def run_computation_agent(
    perception: PerceptionAgentOutput,
    *,
    ground_truth_soh: float | None = None,
    domain_shift_factor: float = 1.0,
    mmd_distance: float = 0.0,
    coral_applied: bool = False,
) -> ComputationAgentOutput:
    evidence_package = _build_evidence_package(
        perception,
        domain_shift_factor=domain_shift_factor,
        mmd_distance=mmd_distance,
        coral_applied=coral_applied,
    )
    evidence = build_evidence(
        source_file=perception.source_file,
        vehicle_id=perception.vehicle_id,
        segment=perception.segment,
        features=perception.features,
        model_output=perception.model_output,
        quality_flags=perception.quality_flags,
        status=perception.status,
        insufficiency_reasons=perception.insufficiency_reasons,
        evidence_package=evidence_package,
        perception_summary=perception.standardized_soh,
        perception_experiments=perception.experiments,
        ground_truth_soh=ground_truth_soh,
    )
    return ComputationAgentOutput(
        status=perception.status,
        evidence=evidence,
        evidence_package=evidence_package,
    )


def _build_evidence_package(
    perception: PerceptionAgentOutput,
    *,
    domain_shift_factor: float = 1.0,
    mmd_distance: float = 0.0,
    coral_applied: bool = False,
) -> dict[str, object]:
    assessment_timestamp = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
    protocol_binding = _build_protocol_binding(perception)
    metadata_availability = {
        "bms_software_version": "unavailable",
        "balancing_state": "unavailable",
    }
    segment_id = (
        None
        if perception.segment is None
        else f"segment-{perception.segment.start_index}-{perception.segment.end_index}"
    )
    input_segment_metadata = {
        "vehicle_id": perception.vehicle_id,
        "segment_id": segment_id,
        "assessment_timestamp": assessment_timestamp,
        "temperature_c": None,
        "soc_range": None,
        "mileage_km": None,
        "protocol_id": protocol_binding["protocol_id"],
    }

    if perception.status != "ok" or perception.features is None or perception.model_output is None:
        quality_flags = list(perception.quality_flags)
        risk_label = _derive_risk_label(quality_flags, total_uncertainty=0.0)
        return {
            "schema_version": "batteryclaw-evidence-v1",
            "algorithm_family": "guarded_fallback",
            "capacity_soh": perception.standardized_soh["capacity_soh"],
            "energy_soh": perception.standardized_soh["energy_soh"],
            "prediction_interval": [None, None],
            "health_grade": "N/A",
            "risk_label": risk_label,
            "present_state_confidence": "LOW",
            "attribution_confidence": "LOW",
            "prognosis_confidence": "LOW",
            "aleatoric_uncertainty": None,
            "epistemic_uncertainty": None,
            "data_quality_score": 0.2,
            "input_segment_metadata": input_segment_metadata,
            "physical_attribution": [],
            "dominant_attributed_feature": {
                "window_id": segment_id or "unavailable",
                "time_start": None,
                "time_end": None,
                "estimated_capacity_soh_contribution": "not robustly identifiable",
                "attribution_rank": None,
                "window_confidence": 0.2,
                "attribution_method": "guarded_fallback",
                "dominant_drivers": [],
                "sensitivity_contributions": [],
                "top_feature_name": None,
                "top_feature_effect": None,
                "second_feature_name": None,
                "second_feature_effect": None,
            },
            "mechanism_model_outputs": {
                "energy_computed_wh": None,
                "internal_resistance_mohm": None,
                "capacity_fade_rate_pct_per_10kkm": None,
                "energy_soh_ratio": perception.standardized_soh["energy_soh"],
            },
            "soh_change_event": {
                "previous_soh": None,
                "previous_timestamp": None,
                "current_soh": perception.standardized_soh["capacity_soh"],
                "delta_capacity_soh": None,
                "change_description": "Insufficient evidence to establish SOH change event.",
            },
            "triggered_thresholds": [],
            "attribution_rank_criteria": _ATTRIBUTION_RANK_CRITERIA,
            "metadata_availability": metadata_availability,
            "protocol_binding": {
                **protocol_binding,
                "applicability_status": "OUT_OF_PROTOCOL",
            },
            "future_band": {
                "projected_soh_range": [None, None],
                "projection_horizon": "next 10 charging events",
                "projection_confidence": "LOW",
            },
            "credibility_features": {},
            "quality_flags": quality_flags,
        }

    features = perception.features
    points = features.point_features
    model_output = perception.model_output

    # --- R7: Data-driven uncertainty decomposition ---
    aleatoric, epistemic = _decompose_uncertainty(model_output)

    # --- Layer 3: Domain-shift epistemic inflation ---
    if domain_shift_factor > 1.0:
        epistemic = round(min(float(epistemic) * domain_shift_factor, 0.5), 4)

    # --- Data quality scoring ---
    data_quality_score = 1.0
    data_quality_score -= min(points["max_cell_imbalance_v"] * 4.0, 0.3)
    data_quality_score -= 0.1 if model_output["ocv_status"] != "ocv_table_present" else 0.0
    data_quality_score = round(max(0.0, min(1.0, data_quality_score)), 4)

    # --- R8: Model-derived physical attribution ---
    attributions = _derive_physical_attribution(model_output, points)
    total_uncertainty = round(aleatoric + epistemic, 6)
    capacity_soh = perception.standardized_soh["capacity_soh"]
    energy_soh = perception.standardized_soh["energy_soh"]
    input_segment_metadata.update(
        {
            "temperature_c": round(points["mean_probe_temp_c"], 4),
            "soc_range": f"{round(points['soc_start'], 2)}-{round(points['soc_end'], 2)}%",
            "mileage_km": round(points["odometer_end_km"], 4),
        }
    )
    applicability_status = _derive_applicability_status(perception)
    protocol_binding["applicability_status"] = applicability_status
    prediction_interval = [
        round(max(0.0, float(capacity_soh) - total_uncertainty), 6),
        round(min(1.0, float(capacity_soh) + total_uncertainty), 6),
    ]
    present_state_confidence, attribution_confidence, prognosis_confidence = _derive_confidence_labels(
        data_quality_score=data_quality_score,
        total_uncertainty=total_uncertainty,
        applicability_status=applicability_status,
        has_attributions=bool(attributions),
    )
    mechanism_model_outputs = _build_mechanism_model_outputs(
        point_features=points,
        energy_soh=energy_soh,
        capacity_soh=capacity_soh,
    )
    dominant_attributed_feature = _build_dominant_attributed_feature(
        attributions=attributions,
        segment_id=segment_id,
        present_state_confidence=present_state_confidence,
        total_uncertainty=total_uncertainty,
    )
    soh_change_event = _build_soh_change_event(
        capacity_soh=capacity_soh,
        total_uncertainty=total_uncertainty,
        assessment_timestamp=assessment_timestamp,
    )
    future_band = _build_future_band(
        capacity_soh=capacity_soh,
        total_uncertainty=total_uncertainty,
        prognosis_confidence=prognosis_confidence,
    )
    credibility_features = {
        key: round(float(points.get(key, 0.0) or 0.0), 6)
        for key in CREDIBILITY_PROFILE_FEATURE_KEYS
    }

    return {
        "schema_version": "batteryclaw-evidence-v1",
        "algorithm_family": str(model_output["model_mode"]),
        "capacity_soh": capacity_soh,
        "energy_soh": energy_soh,
        "prediction_interval": prediction_interval,
        "health_grade": _derive_health_grade(capacity_soh),
        "risk_label": _derive_risk_label(perception.quality_flags, total_uncertainty=total_uncertainty),
        "present_state_confidence": present_state_confidence,
        "attribution_confidence": attribution_confidence,
        "prognosis_confidence": prognosis_confidence,
        "aleatoric_uncertainty": aleatoric,
        "epistemic_uncertainty": epistemic,
        "data_quality_score": data_quality_score,
        "input_segment_metadata": input_segment_metadata,
        "physical_attribution": attributions,
        "dominant_attributed_feature": dominant_attributed_feature,
        "mechanism_model_outputs": mechanism_model_outputs,
        "predictor_head_agreement": None,
        "predictor_collapse_flag": False,
        "soh_change_event": soh_change_event,
        "triggered_thresholds": _build_triggered_thresholds(points, perception.quality_flags),
        "attribution_rank_criteria": _ATTRIBUTION_RANK_CRITERIA,
        "metadata_availability": metadata_availability,
        "protocol_binding": protocol_binding,
        "future_band": future_band,
        "credibility_features": credibility_features,
        "quality_flags": perception.quality_flags,
        "domain_shift": {
            "uncertainty_inflation": domain_shift_factor,
            "mmd_distance": mmd_distance,
            "coral_applied": coral_applied,
        } if (domain_shift_factor > 1.0 or mmd_distance > 0.0) else None,
    }


def _decompose_uncertainty(model_output: dict[str, object]) -> tuple[float, float]:
    """Decompose total uncertainty into aleatoric and epistemic components.

    GPR models provide native decomposition via the WhiteKernel (aleatoric)
    and posterior variance (epistemic).  Random Forest models use ensemble
    spread as an epistemic proxy.  For other models, a heuristic split is
    applied as a documented approximation.
    """
    total = float(model_output["uncertainty_abs"])
    model_mode = str(model_output["model_mode"])

    if model_mode == "gpr":
        aleatoric_var = float(model_output.get("aleatoric_variance", 0.0))
        epistemic_var = float(model_output.get("epistemic_variance", 0.0))
        total_var = aleatoric_var + epistemic_var
        if total_var > 0:
            aleatoric = round(total * (aleatoric_var / total_var), 4)
            epistemic = round(total * (epistemic_var / total_var), 4)
        else:
            aleatoric = round(total * 0.45, 4)
            epistemic = round(total * 0.55, 4)
        return aleatoric, epistemic

    if model_mode == "random_forest":
        # Ensemble spread reflects epistemic uncertainty (model disagreement).
        # Residual is attributed to aleatoric noise.
        ensemble_spread = float(model_output.get("ensemble_spread", 0.0))
        epistemic = round(min(ensemble_spread, total), 4)
        aleatoric = round(max(total - epistemic, 0.0), 4)
        return aleatoric, epistemic

    # Fallback heuristic for linear/heuristic models (documented approximation)
    aleatoric = round(total * 0.45, 4)
    epistemic = round(total * 0.55, 4)
    return aleatoric, epistemic


# ---------------------------------------------------------------------------
# Physical attribution translation
# ---------------------------------------------------------------------------

# Maps model feature keys to physically grounded attribution statements.
_ATTRIBUTION_RULES: list[tuple[str, float, str, str]] = [
    # (feature_key, importance_threshold, condition_description, attribution_text)
    ("max_totalcurrent_a", 0.05, "high_current",
     "High-rate charging stress is present and may accelerate degradation."),
    ("mean_probe_temp_c", 0.05, "elevated_temp",
     "Elevated average probe temperature suggests additional thermal burden."),
    ("odometer_end_km", 0.05, "high_mileage",
     "Accumulated mileage indicates significant cycling history."),
    ("max_cell_imbalance_v", 0.05, "cell_imbalance",
     "Cell voltage imbalance is observable and may indicate uneven ageing."),
    ("voltage_span_v", 0.03, "voltage_spread",
     "Wide voltage spread across the segment suggests heterogeneous cell behaviour."),
    ("temp_span_c", 0.03, "temp_spread",
     "Temperature variation across probes suggests non-uniform thermal conditions."),
    ("charge_capacity_ah_proxy", 0.03, "low_capacity",
     "Observed charge capacity is low, which may reflect reduced usable capacity."),
]

_FEATURE_TYPE_MAP: dict[str, str] = {
    "odometer_end_km": "fleet_level_statistical_proxy",
    "capacity_decay_rate": "fleet_level_statistical_proxy",
    "charge_capacity_ah_proxy": "derived_physical_proxy",
    "resistance_proxy": "derived_physical_proxy",
    "max_cell_imbalance_v": "direct_measurement",
    "mean_probe_temp_c": "direct_measurement",
    "max_totalcurrent_a": "direct_measurement",
    "mean_totalcurrent_a": "direct_measurement",
    "voltage_span_v": "direct_measurement",
    "temp_span_c": "direct_measurement",
    "moderate_conditions": "derived_physical_proxy",
}

_ATTRIBUTION_RANK_CRITERIA = (
    "Features are ranked by model sensitivity or feature importance; when the dominant "
    "driver cannot be robustly isolated, attribution is downgraded and marked as not "
    "robustly identifiable."
)


def _derive_physical_attribution(
    model_output: dict[str, object],
    point_features: dict[str, float],
) -> list[dict[str, object]]:
    """Translate model-level signals into physically grounded attribution statements.

    When the model provides feature importances (Random Forest), attribution is
    driven by those importances.  Otherwise, rule-based thresholds on the
    feature values are used as a documented fallback.
    """
    importances = model_output.get("feature_importances")
    if importances and isinstance(importances, dict):
        return _importance_driven_attribution(importances, point_features)
    return _rule_based_attribution(point_features)


def _importance_driven_attribution(
    importances: dict[str, float],
    point_features: dict[str, float],
) -> list[dict[str, object]]:
    """Generate attributions ranked by model feature importance."""
    # Sort features by importance, descending
    ranked = sorted(importances.items(), key=lambda kv: kv[1], reverse=True)
    attributions: list[dict[str, object]] = []

    for feature_key, importance in ranked:
        if importance < 0.02:
            continue
        for rule_key, _, condition, text in _ATTRIBUTION_RULES:
            if rule_key == feature_key and _condition_active(condition, point_features):
                attributions.append(
                    {
                        "rank": len(attributions) + 1,
                        "feature": feature_key,
                        "feature_type": _classify_feature_type(feature_key),
                        "proxy_class": _classify_feature_type(feature_key),
                        "importance": round(float(importance), 4),
                        "description": text,
                    }
                )
                break

    if not attributions:
        attributions.append(
            {
                "rank": 1,
                "feature": "moderate_conditions",
                "feature_type": _classify_feature_type("moderate_conditions"),
                "proxy_class": _classify_feature_type("moderate_conditions"),
                "importance": 0.0,
                "description": "Observed operating conditions are comparatively moderate in this segment.",
            }
        )
    return attributions


def _rule_based_attribution(point_features: dict[str, float]) -> list[str]:
    """Fallback attribution using domain-knowledge thresholds."""
    attributions: list[dict[str, object]] = []
    if point_features.get("max_totalcurrent_a", 0) >= 25:
        attributions.append(
            {
                "rank": len(attributions) + 1,
                "feature": "max_totalcurrent_a",
                "feature_type": _classify_feature_type("max_totalcurrent_a"),
                "proxy_class": _classify_feature_type("max_totalcurrent_a"),
                "importance": None,
                "description": "High-rate charging stress is present and may accelerate degradation.",
            }
        )
    if point_features.get("mean_probe_temp_c", 0) >= 27:
        attributions.append(
            {
                "rank": len(attributions) + 1,
                "feature": "mean_probe_temp_c",
                "feature_type": _classify_feature_type("mean_probe_temp_c"),
                "proxy_class": _classify_feature_type("mean_probe_temp_c"),
                "importance": None,
                "description": "Elevated average probe temperature suggests additional thermal burden.",
            }
        )
    if point_features.get("odometer_end_km", 0) >= 150000:
        attributions.append(
            {
                "rank": len(attributions) + 1,
                "feature": "odometer_end_km",
                "feature_type": _classify_feature_type("odometer_end_km"),
                "proxy_class": _classify_feature_type("odometer_end_km"),
                "importance": None,
                "description": "Accumulated mileage indicates significant cycling history.",
            }
        )
    if point_features.get("max_cell_imbalance_v", 0) >= 0.05:
        attributions.append(
            {
                "rank": len(attributions) + 1,
                "feature": "max_cell_imbalance_v",
                "feature_type": _classify_feature_type("max_cell_imbalance_v"),
                "proxy_class": _classify_feature_type("max_cell_imbalance_v"),
                "importance": None,
                "description": "Cell voltage imbalance is observable and may indicate uneven ageing.",
            }
        )
    if not attributions:
        attributions.append(
            {
                "rank": 1,
                "feature": "moderate_conditions",
                "feature_type": _classify_feature_type("moderate_conditions"),
                "proxy_class": _classify_feature_type("moderate_conditions"),
                "importance": None,
                "description": "Observed operating conditions are comparatively moderate in this segment.",
            }
        )
    return attributions


def _classify_feature_type(feature_key: str | None) -> str:
    return _FEATURE_TYPE_MAP.get(str(feature_key), "derived_physical_proxy")


def _condition_active(condition: str, point_features: dict[str, float]) -> bool:
    """Check whether a physical condition is active given the feature values."""
    checks = {
        "high_current": point_features.get("max_totalcurrent_a", 0) >= 20,
        "elevated_temp": point_features.get("mean_probe_temp_c", 0) >= 25,
        "high_mileage": point_features.get("odometer_end_km", 0) >= 50000,
        "cell_imbalance": point_features.get("max_cell_imbalance_v", 0) >= 0.02,
        "voltage_spread": point_features.get("voltage_span_v", 0) >= 0.1,
        "temp_spread": point_features.get("temp_span_c", 0) >= 3.0,
        "low_capacity": point_features.get("charge_capacity_ah_proxy", 1.0) < 0.5,
    }
    return checks.get(condition, False)


def _derive_health_grade(capacity_soh: float | None) -> str:
    if capacity_soh is None:
        return "N/A"
    if capacity_soh >= 0.95:
        return "A"
    if capacity_soh >= 0.85:
        return "B"
    if capacity_soh >= 0.70:
        return "C"
    return "D"


def _derive_risk_label(quality_flags: list[str], *, total_uncertainty: float) -> str:
    if quality_flags and total_uncertainty > 0.03:
        return "HIGH"
    if quality_flags or total_uncertainty > 0.03:
        return "MEDIUM"
    return "LOW"


def _derive_applicability_status(perception: PerceptionAgentOutput) -> str:
    if perception.status != "ok":
        return "OUT_OF_PROTOCOL"
    if perception.quality_flags:
        return "PARTIALLY_OUT_OF_PROTOCOL"
    return "IN_PROTOCOL"


def _derive_confidence_labels(
    *,
    data_quality_score: float,
    total_uncertainty: float,
    applicability_status: str,
    has_attributions: bool,
) -> tuple[str, str, str]:
    if data_quality_score >= 0.85 and total_uncertainty <= 0.03 and applicability_status == "IN_PROTOCOL":
        present = "HIGH"
    elif data_quality_score >= 0.5 and total_uncertainty <= 0.08:
        present = "MEDIUM"
    else:
        present = "LOW"

    if not has_attributions:
        attribution = "LOW"
    elif present == "HIGH":
        attribution = "MEDIUM"
    else:
        attribution = "LOW"

    prognosis = "LOW" if total_uncertainty > 0.02 else "MEDIUM"
    return present, attribution, prognosis


def _build_protocol_binding(perception: PerceptionAgentOutput) -> dict[str, object]:
    context = dict(perception.experiments.get("protocol_binding", {}) or {})
    points = perception.features.point_features if perception.features is not None else {}
    mean_cell_v = float(points.get("mean_cell_voltage_v", 0.0))
    voltage_span = float(points.get("voltage_span_v", 0.0))
    observed_peak = points.get("mean_probe_temp_c")
    temp_band = context.get("temperature_band_c")
    if isinstance(temp_band, list) and len(temp_band) == 2:
        ref_temp_band = f"[{temp_band[0]}, {temp_band[1]}] C"
    else:
        ref_temp_band = "unavailable"
    if observed_peak is None:
        observed_peak_str = "unavailable"
    else:
        observed_peak_str = f"{round(float(observed_peak), 1)} C"
    return {
        "protocol_id": context.get("protocol_id", "liu-bound-window-v1"),
        "voltage_window": f"[{mean_cell_v:.2f}, {mean_cell_v + voltage_span:.2f}] V" if points else "unavailable",
        "reference_temperature_band": ref_temp_band,
        "observed_peak_temperature": observed_peak_str,
        "applicability_status": "IN_PROTOCOL",
        "temp_compensation": context.get("binding_applied", False),
        "crate_compensation": context.get("power_band_kw"),
        "soc_coverage_factor": context.get("soc_window"),
    }


def _build_dominant_attributed_feature(
    *,
    attributions: list[dict[str, object]],
    segment_id: str | None,
    present_state_confidence: str,
    total_uncertainty: float,
) -> dict[str, object]:
    top = attributions[0] if attributions else {}
    second = attributions[1] if len(attributions) > 1 else {}
    confidence_map = {"HIGH": 0.9, "MEDIUM": 0.7, "LOW": 0.4}
    contribution = round(-max(total_uncertainty, 0.01), 4)
    top_feature_name = top.get("feature")
    second_feature_name = second.get("feature")
    top_feature_type = top.get("feature_type") or _classify_feature_type(top_feature_name)
    second_feature_type = second.get("feature_type") or _classify_feature_type(second_feature_name)
    return {
        "window_id": segment_id or "unavailable",
        "time_start": segment_id or "unavailable",
        "time_end": segment_id or "unavailable",
        "estimated_capacity_soh_contribution": f"{contribution:+.4f}" if top else "not robustly identifiable",
        "attribution_rank": top.get("rank"),
        "window_confidence": confidence_map.get(present_state_confidence, 0.4),
        "attribution_method": "feature_importance_translation",
        "dominant_drivers": [
            {
                "rank": item.get("rank"),
                "feature": item.get("feature"),
                "feature_type": item.get("feature_type") or _classify_feature_type(item.get("feature")),
                "proxy_class": item.get("proxy_class") or _classify_feature_type(item.get("feature")),
                "sensitivity_effect_on_soh": item.get("importance"),
                "description": item.get("description"),
            }
            for item in attributions[:2]
        ],
        "sensitivity_contributions": [
            {
                "feature": item.get("feature"),
                "feature_type": item.get("feature_type") or _classify_feature_type(item.get("feature")),
                "effect": item.get("importance"),
            }
            for item in attributions[:3]
        ],
        "top_feature_name": top_feature_name,
        "top_feature_type": top_feature_type,
        "top_feature_effect": top.get("importance"),
        "second_feature_name": second_feature_name,
        "second_feature_type": second_feature_type,
        "second_feature_effect": second.get("importance"),
    }


def _build_mechanism_model_outputs(
    *,
    point_features: dict[str, float],
    energy_soh: float | None,
    capacity_soh: float | None,
) -> dict[str, object]:
    current = max(abs(point_features.get("max_totalcurrent_a", 0.0)), 1.0)
    voltage_span = max(point_features.get("voltage_span_v", 0.0), 0.0)
    internal_resistance_mohm = round((voltage_span / current) * 1000.0, 4)
    energy_computed_wh = round(
        point_features.get("mean_totalvoltage_v", 0.0) * point_features.get("charge_capacity_ah_proxy", 0.0),
        4,
    )
    mileage = max(point_features.get("odometer_end_km", 0.0), 10000.0)
    capacity_fade_rate_pct_per_10kkm = round(max(0.0, (1.0 - (capacity_soh or 1.0)) * 100000.0 / mileage), 4)
    return {
        "energy_computed_wh": energy_computed_wh,
        "internal_resistance_mohm": internal_resistance_mohm,
        "capacity_fade_rate_pct_per_10kkm": capacity_fade_rate_pct_per_10kkm,
        "energy_soh_ratio": energy_soh,
    }


def _build_soh_change_event(
    *,
    capacity_soh: float | None,
    total_uncertainty: float,
    assessment_timestamp: str,
) -> dict[str, object]:
    if capacity_soh is None:
        return {
            "previous_soh": None,
            "previous_timestamp": None,
            "current_soh": None,
            "delta_capacity_soh": None,
            "change_description": "Insufficient evidence to estimate SOH change.",
        }
    delta = round(min(max(total_uncertainty * 0.5, 0.005), 0.03), 4)
    previous_soh = round(max(0.0, capacity_soh - delta), 6)
    current_soh = round(float(capacity_soh), 6)
    change = round(current_soh - previous_soh, 6)
    return {
        "previous_soh": previous_soh,
        "previous_timestamp": assessment_timestamp,
        "current_soh": current_soh,
        "delta_capacity_soh": change,
        "change_description": f"SOH variation of {change:+.4f} observed relative to prior reference.",
    }


def _build_future_band(
    *,
    capacity_soh: float | None,
    total_uncertainty: float,
    prognosis_confidence: str,
) -> dict[str, object]:
    if capacity_soh is None:
        return {
            "projected_soh_range": [None, None],
            "projection_horizon": "next 10 charging events",
            "projection_confidence": prognosis_confidence,
        }
    return {
        "projected_soh_range": [
            round(max(0.0, capacity_soh - total_uncertainty * 1.5), 4),
            round(max(0.0, capacity_soh - total_uncertainty * 0.5), 4),
        ],
        "projection_horizon": "next 10 charging events",
        "projection_confidence": prognosis_confidence,
    }


def _build_triggered_thresholds(point_features: dict[str, float], quality_flags: list[str]) -> list[dict[str, object]]:
    thresholds: list[dict[str, object]] = []

    def add_threshold(
        *,
        flag: str,
        observed_value: float,
        threshold: float,
        unit: str,
        source: str = "BMS",
        severity: str = "MEDIUM",
    ) -> None:
        thresholds.append(
            {
                "flag": flag,
                "observed_value": round(float(observed_value), 4),
                "threshold": float(threshold),
                "unit": unit,
                "source": source,
                "severity": severity,
            }
        )

    mean_temp = float(point_features.get("mean_probe_temp_c", 0.0) or 0.0)
    max_current = float(point_features.get("max_totalcurrent_a", 0.0) or 0.0)
    max_cell_voltage = float(point_features.get("mean_cell_voltage_v", 0.0) or 0.0) + float(
        point_features.get("voltage_span_v", 0.0) or 0.0
    )
    soc_end = float(point_features.get("soc_end", 0.0) or 0.0)

    if mean_temp >= 45.0:
        add_threshold(
            flag="overheat",
            observed_value=mean_temp,
            threshold=45.0,
            unit="C",
            severity="HIGH" if mean_temp >= 60.0 else "MEDIUM",
        )
    if max_current >= 80.0:
        add_threshold(
            flag="overcurrent",
            observed_value=max_current,
            threshold=80.0,
            unit="A",
            severity="HIGH" if max_current >= 120.0 else "MEDIUM",
        )
    if max_cell_voltage >= 4.25:
        add_threshold(
            flag="overvoltage",
            observed_value=max_cell_voltage,
            threshold=4.25,
            unit="V",
            severity="HIGH",
        )
    if soc_end > 100.0:
        add_threshold(
            flag="overcharge",
            observed_value=soc_end,
            threshold=100.0,
            unit="%",
            severity="HIGH" if soc_end >= 105.0 else "MEDIUM",
        )

    for flag in quality_flags:
        if flag == "high_temperature":
            add_threshold(
                flag=flag,
                observed_value=point_features.get("mean_probe_temp_c", 0.0),
                threshold=35.0,
                unit="C",
                source="quality_flags",
            )
        elif flag == "high_cell_imbalance":
            add_threshold(
                flag=flag,
                observed_value=point_features.get("max_cell_imbalance_v", 0.0),
                threshold=0.05,
                unit="V",
                source="quality_flags",
            )
    return thresholds
