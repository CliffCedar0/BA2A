from __future__ import annotations

from dataclasses import dataclass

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
) -> ComputationAgentOutput:
    evidence_package = _build_evidence_package(perception)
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


def _build_evidence_package(perception: PerceptionAgentOutput) -> dict[str, object]:
    if perception.status != "ok" or perception.features is None or perception.model_output is None:
        return {
            "schema_version": "batteryclaw-evidence-v1",
            "algorithm_family": "guarded_fallback",
            "capacity_soh": perception.standardized_soh["capacity_soh"],
            "energy_soh": perception.standardized_soh["energy_soh"],
            "aleatoric_uncertainty": None,
            "epistemic_uncertainty": None,
            "data_quality_score": 0.2,
            "input_segment_metadata": {"vehicle_id": perception.vehicle_id, "segment_id": None},
            "physical_attribution": [],
            "quality_flags": perception.quality_flags,
        }

    features = perception.features
    points = features.point_features
    model_output = perception.model_output

    # --- R7: Data-driven uncertainty decomposition ---
    aleatoric, epistemic = _decompose_uncertainty(model_output)

    # --- Data quality scoring ---
    data_quality_score = 1.0
    data_quality_score -= min(points["max_cell_imbalance_v"] * 4.0, 0.3)
    data_quality_score -= 0.1 if model_output["ocv_status"] != "ocv_table_present" else 0.0
    data_quality_score = round(max(0.0, min(1.0, data_quality_score)), 4)

    # --- R8: Model-derived physical attribution ---
    attributions = _derive_physical_attribution(model_output, points)

    return {
        "schema_version": "batteryclaw-evidence-v1",
        "algorithm_family": str(model_output["model_mode"]),
        "capacity_soh": perception.standardized_soh["capacity_soh"],
        "energy_soh": perception.standardized_soh["energy_soh"],
        "aleatoric_uncertainty": aleatoric,
        "epistemic_uncertainty": epistemic,
        "data_quality_score": data_quality_score,
        "input_segment_metadata": {
            "vehicle_id": perception.vehicle_id,
            "segment_id": f"segment-{perception.segment.start_index}-{perception.segment.end_index}",
            "protocol_id": perception.standardized_soh["protocol_id"],
        },
        "physical_attribution": attributions,
        "quality_flags": perception.quality_flags,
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


def _derive_physical_attribution(
    model_output: dict[str, object],
    point_features: dict[str, float],
) -> list[str]:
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
) -> list[str]:
    """Generate attributions ranked by model feature importance."""
    # Sort features by importance, descending
    ranked = sorted(importances.items(), key=lambda kv: kv[1], reverse=True)
    attributions: list[str] = []

    for feature_key, importance in ranked:
        if importance < 0.02:
            continue
        for rule_key, _, condition, text in _ATTRIBUTION_RULES:
            if rule_key == feature_key and _condition_active(condition, point_features):
                attributions.append(f"[importance={importance:.3f}] {text}")
                break

    if not attributions:
        attributions.append("Observed operating conditions are comparatively moderate in this segment.")
    return attributions


def _rule_based_attribution(point_features: dict[str, float]) -> list[str]:
    """Fallback attribution using domain-knowledge thresholds."""
    attributions: list[str] = []
    if point_features.get("max_totalcurrent_a", 0) >= 25:
        attributions.append("High-rate charging stress is present and may accelerate degradation.")
    if point_features.get("mean_probe_temp_c", 0) >= 27:
        attributions.append("Elevated average probe temperature suggests additional thermal burden.")
    if point_features.get("odometer_end_km", 0) >= 150000:
        attributions.append("Accumulated mileage indicates significant cycling history.")
    if point_features.get("max_cell_imbalance_v", 0) >= 0.05:
        attributions.append("Cell voltage imbalance is observable and may indicate uneven ageing.")
    if not attributions:
        attributions.append("Observed operating conditions are comparatively moderate in this segment.")
    return attributions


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
