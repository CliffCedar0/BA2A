"""Layer 2: Criterion Card generation.

Each criterion card evaluates one aspect of battery health evidence.
Cards are the sole input to Layer 3 (Aggregation / Audit Decision).
Layer 3 must NOT read raw timeseries — only criterion cards and retrieval context.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Any


@dataclass
class CriterionCard:
    criterion_id: str
    criterion_name: str
    criterion_type: str  # "gate", "quantitative", "qualitative"
    evidence_refs: list[str]
    evidence_text: str
    mechanistic_prior: dict[str, Any] | None
    residual_signal: dict[str, Any] | None
    judgment: str  # "PASS", "FAIL", "DEGRADED", "OUT_OF_SCOPE"
    confidence: str  # "HIGH", "MEDIUM", "LOW"
    applicability: str  # "in_protocol", "partially_out_of_protocol", "out_of_scope"
    out_of_scope: str | None
    notes: str | None
    # ── Optional policy fields (populated when policy retrieval is active) ──
    policy_refs: list[str] | None = None
    policy_support_text: str | None = None
    policy_authority_level: int | None = None
    policy_confidence: str | None = None  # "HIGH", "MEDIUM", "LOW", "unavailable"
    compliance_gap_refs: list[str] | None = None
    human_review_required: bool = False

    def to_dict(self) -> dict:
        return asdict(self)


def generate_criterion_cards(
    evidence_package: dict,
    protocol_meta: dict | None = None,
    shift_severity: dict | None = None,
) -> list[CriterionCard]:
    """Generate all 11 required criterion cards from an evidence package."""
    cards = []

    cap_soh = evidence_package.get("capacity_soh")
    energy_soh = evidence_package.get("energy_soh")
    aleatoric = evidence_package.get("aleatoric_uncertainty", 0)
    epistemic = evidence_package.get("epistemic_uncertainty", 0)
    dq_score = evidence_package.get("data_quality_score", 0)
    quality_flags = evidence_package.get("quality_flags", [])
    attribution = evidence_package.get("physical_attribution", [])
    mechanism = evidence_package.get("mechanism_model_outputs", {})
    meta_avail = evidence_package.get("metadata_availability", {})
    proto = evidence_package.get("protocol_binding", protocol_meta or {})
    shift = shift_severity or {}

    # ── C-PROTO: Protocol Applicability ──
    temp_peak = float(proto.get("observed_peak_temperature", "25").replace(" C", "")) if isinstance(proto.get("observed_peak_temperature"), str) else proto.get("observed_peak_temperature", 25)
    proto_pass = 15 <= temp_peak <= 35
    cards.append(CriterionCard(
        criterion_id="C-PROTO",
        criterion_name="Protocol Applicability",
        criterion_type="gate",
        evidence_refs=["protocol_binding.applicability_status", "protocol_binding.observed_peak_temperature"],
        evidence_text=f"Peak temperature {temp_peak}°C; protocol range [15, 35]°C",
        mechanistic_prior={"source": "protocol_standard", "value": "[15, 35] C"},
        residual_signal=None,
        judgment="PASS" if proto_pass else "DEGRADED",
        confidence="HIGH",
        applicability="in_protocol" if proto_pass else "partially_out_of_protocol",
        out_of_scope=None if proto_pass else "Temperature outside protocol range; comparability reduced",
        notes=None,
    ))

    # ── C-DQ: Data Quality Sufficiency ──
    dq_pass = dq_score >= 0.5 and len(quality_flags) == 0
    cards.append(CriterionCard(
        criterion_id="C-DQ",
        criterion_name="Data Quality Sufficiency",
        criterion_type="gate",
        evidence_refs=["data_quality_score", "quality_flags"],
        evidence_text=f"Data quality score: {dq_score:.2f}; flags: {quality_flags or 'none'}",
        mechanistic_prior=None,
        residual_signal=None,
        judgment="PASS" if dq_pass else "DEGRADED",
        confidence="HIGH",
        applicability="in_protocol",
        out_of_scope=None,
        notes=f"Quality flags: {', '.join(quality_flags)}" if quality_flags else None,
    ))

    # ── C-CAP-SOH: Capacity SOH Evidence ──
    fade_rate = mechanism.get("capacity_fade_rate_pct_per_10kkm")
    cards.append(CriterionCard(
        criterion_id="C-CAP-SOH",
        criterion_name="Capacity SOH Evidence",
        criterion_type="quantitative",
        evidence_refs=["capacity_soh", "prediction_interval"],
        evidence_text=f"Capacity SOH: {cap_soh:.4f}" if cap_soh else "Capacity SOH unavailable",
        mechanistic_prior={
            "source": "fleet_fade_rate_prior",
            "value": f"{fade_rate} %/10k km" if fade_rate else "unavailable",
        },
        residual_signal={
            "source": f"{evidence_package.get('algorithm_family', 'unknown')}_residual",
            "value": "ML estimate deviates from prior",
        },
        judgment="PASS" if cap_soh and cap_soh >= 0.7 else "DEGRADED" if cap_soh else "FAIL",
        confidence="HIGH" if dq_score >= 0.7 else "MEDIUM",
        applicability="in_protocol" if proto_pass else "partially_out_of_protocol",
        out_of_scope=None,
        notes=None,
    ))

    # ── C-ENR-SOH: Energy SOH Evidence ──
    energy_wh = mechanism.get("energy_computed_wh")
    cards.append(CriterionCard(
        criterion_id="C-ENR-SOH",
        criterion_name="Energy SOH Evidence",
        criterion_type="quantitative",
        evidence_refs=["energy_soh", "mechanism_model_outputs.energy_computed_wh"],
        evidence_text=f"Energy SOH: {energy_soh:.4f}" if energy_soh else "Energy SOH unavailable",
        mechanistic_prior={
            "source": "trapezoidal_VI_integration",
            "value": f"{energy_wh:.1f} Wh" if energy_wh else "unavailable",
        },
        residual_signal=None,
        judgment="PASS" if energy_soh and energy_soh >= 0.7 else "DEGRADED" if energy_soh else "FAIL",
        confidence="MEDIUM",
        applicability="in_protocol" if proto_pass else "partially_out_of_protocol",
        out_of_scope="Energy SOH capped at 1.0; low interpretability" if energy_soh and energy_soh >= 1.0 else None,
        notes=None,
    ))

    # ── C-UNC: Uncertainty Adequacy ──
    total_unc = (aleatoric or 0) + (epistemic or 0)
    cards.append(CriterionCard(
        criterion_id="C-UNC",
        criterion_name="Uncertainty Adequacy",
        criterion_type="quantitative",
        evidence_refs=["aleatoric_uncertainty", "epistemic_uncertainty"],
        evidence_text=f"Aleatoric: {aleatoric:.4f}, Epistemic: {epistemic:.4f}, Total: {total_unc:.4f}",
        mechanistic_prior=None,
        residual_signal=None,
        judgment="PASS" if total_unc < 0.05 else "DEGRADED" if total_unc < 0.10 else "FAIL",
        confidence="HIGH" if total_unc < 0.05 else "MEDIUM",
        applicability="in_protocol",
        out_of_scope=None,
        notes=None,
    ))

    # ── C-THERM: Thermal Condition ──
    cards.append(CriterionCard(
        criterion_id="C-THERM",
        criterion_name="Thermal Condition",
        criterion_type="qualitative",
        evidence_refs=["protocol_binding.observed_peak_temperature"],
        evidence_text=f"Peak temperature: {temp_peak}°C",
        mechanistic_prior={"source": "thermal_threshold", "value": "optimal [15, 35]°C"},
        residual_signal=None,
        judgment="PASS" if 15 <= temp_peak <= 35 else "DEGRADED",
        confidence="HIGH",
        applicability="in_protocol" if 15 <= temp_peak <= 35 else "partially_out_of_protocol",
        out_of_scope=None if 15 <= temp_peak <= 35 else f"Temperature {temp_peak}°C outside optimal range",
        notes=None,
    ))

    # ── C-IMBAL: Imbalance / Resistance Condition ──
    r_int = mechanism.get("internal_resistance_mohm")
    cards.append(CriterionCard(
        criterion_id="C-IMBAL",
        criterion_name="Imbalance / Resistance Condition",
        criterion_type="qualitative",
        evidence_refs=["mechanism_model_outputs.internal_resistance_mohm"],
        evidence_text=f"Internal resistance: {r_int:.2f} mΩ" if r_int else "Resistance unavailable",
        mechanistic_prior={"source": "delta_V_delta_I", "value": f"{r_int:.2f} mΩ" if r_int else "N/A"},
        residual_signal=None,
        judgment="PASS" if r_int and r_int < 1.0 else "DEGRADED" if r_int else "OUT_OF_SCOPE",
        confidence="MEDIUM",
        applicability="in_protocol",
        out_of_scope=None if r_int else "Resistance estimation unavailable",
        notes=None,
    ))

    # ── C-HIST: Historical Change Evidence ──
    soh_change = evidence_package.get("soh_change_event", {})
    delta = soh_change.get("delta_capacity_soh")
    cards.append(CriterionCard(
        criterion_id="C-HIST",
        criterion_name="Historical Change Evidence",
        criterion_type="quantitative",
        evidence_refs=["soh_change_event.delta_capacity_soh"],
        evidence_text=f"SOH change: {delta:+.4f}" if delta is not None else "No historical comparison available",
        mechanistic_prior=None,
        residual_signal=None,
        judgment="PASS" if delta is not None else "OUT_OF_SCOPE",
        confidence="MEDIUM" if delta is not None else "LOW",
        applicability="in_protocol" if delta is not None else "out_of_scope",
        out_of_scope=None if delta is not None else "No prior assessment available for comparison",
        notes=soh_change.get("change_description"),
    ))

    # ── C-ATTR: Mechanism Attribution Adequacy ──
    # attribution may be list of strings or list of dicts
    if attribution:
        attr_items = []
        for a in attribution[:2]:
            if isinstance(a, dict):
                attr_items.append(a.get("description", str(a)))
            else:
                attr_items.append(str(a))
        attr_text = "; ".join(attr_items)
    else:
        attr_text = "No attribution available"
    cards.append(CriterionCard(
        criterion_id="C-ATTR",
        criterion_name="Mechanism Attribution Adequacy",
        criterion_type="qualitative",
        evidence_refs=["physical_attribution", "dominant_attributed_feature"],
        evidence_text=attr_text[:200],
        mechanistic_prior=None,
        residual_signal=None,
        judgment="PASS" if attribution else "OUT_OF_SCOPE",
        confidence="MEDIUM" if attribution else "LOW",
        applicability="in_protocol",
        out_of_scope=None if attribution else "Attribution not computable from available evidence",
        notes="Statistical attribution only; not a resolved physical mechanism",
    ))

    # ── C-PROG: Prognosis Adequacy ──
    future = evidence_package.get("future_band", {})
    cards.append(CriterionCard(
        criterion_id="C-PROG",
        criterion_name="Prognosis Adequacy",
        criterion_type="quantitative",
        evidence_refs=["future_band.projected_soh_range"],
        evidence_text=f"Projected: {future.get('projected_soh_range')}" if future else "No prognosis available",
        mechanistic_prior=None,
        residual_signal=None,
        judgment="DEGRADED" if future else "OUT_OF_SCOPE",
        confidence="LOW",
        applicability="inferential_caveat",
        out_of_scope="Prognosis is advisory only; insufficient historical data for reliable projection",
        notes=None,
    ))

    # ── C-META: Metadata Completeness ──
    bms_avail = meta_avail.get("bms_software_version", "unavailable") != "unavailable"
    bal_avail = meta_avail.get("balancing_state", "unavailable") != "unavailable"
    cards.append(CriterionCard(
        criterion_id="C-META",
        criterion_name="Metadata Completeness",
        criterion_type="gate",
        evidence_refs=["metadata_availability"],
        evidence_text=f"BMS version: {'available' if bms_avail else 'unavailable'}; Balancing: {'available' if bal_avail else 'unavailable'}",
        mechanistic_prior=None,
        residual_signal=None,
        judgment="PASS" if bms_avail and bal_avail else "DEGRADED",
        confidence="HIGH",
        applicability="in_protocol",
        out_of_scope=None,
        notes="Missing metadata limits warranty-level conclusions",
    ))

    return cards


def compute_shift_severity(source_stats: dict, target_features: dict) -> dict:
    """Compute domain-shift severity between source training distribution and target segment.

    Returns a dict with per-dimension shift scores and an overall severity.
    """
    shifts = {}
    for key in ["mean_probe_temp_c", "odometer_end_km", "mean_totalcurrent_a",
                 "max_cell_imbalance_v", "soc_delta", "voltage_span_v"]:
        src_mean = source_stats.get(f"{key}_mean", 0)
        src_std = source_stats.get(f"{key}_std", 1)
        tgt_val = target_features.get(key, 0)
        if src_std > 0:
            z_score = abs(tgt_val - src_mean) / src_std
        else:
            z_score = 0.0
        shifts[key] = {
            "source_mean": round(src_mean, 4),
            "source_std": round(src_std, 4),
            "target_value": round(tgt_val, 4),
            "z_score": round(z_score, 2),
            "severity": "low" if z_score < 1.5 else "medium" if z_score < 3.0 else "high",
        }

    # Overall severity = max of individual severities
    max_z = max(s["z_score"] for s in shifts.values()) if shifts else 0
    overall = "low" if max_z < 1.5 else "medium" if max_z < 3.0 else "high"

    return {
        "per_dimension": shifts,
        "max_z_score": round(max_z, 2),
        "overall_severity": overall,
    }


def criterion_summary(cards: list[CriterionCard]) -> dict:
    """Summarize criterion card results."""
    judgments = [c.judgment for c in cards]
    return {
        "total": len(cards),
        "passed": judgments.count("PASS"),
        "degraded": judgments.count("DEGRADED"),
        "failed": judgments.count("FAIL"),
        "out_of_scope": judgments.count("OUT_OF_SCOPE"),
    }
