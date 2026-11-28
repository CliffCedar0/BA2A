from __future__ import annotations

import re
from statistics import mean

from .credibility_profile import evaluate_distribution_support


def credibility_level(score: float) -> str:
    score = round(_clamp(score), 4)
    if score <= 0.0:
        return "BLOCKED"
    if score >= 0.80:
        return "HIGH"
    if score >= 0.50:
        return "MEDIUM"
    return "LOW"


def policy_support_strength_from_similarity(similarity: float | None) -> tuple[str, float]:
    if similarity is None:
        return "none", 0.0
    if similarity >= 0.70:
        return "direct policy support", 1.0
    if similarity >= 0.50:
        return "advisory support only", 0.6
    if similarity > 0.0:
        return "retrieved context only", 0.3
    return "none", 0.0


def policy_support_strength_from_label(label: str | None) -> float:
    norm = str(label or "").strip().lower()
    if norm == "direct policy support":
        return 1.0
    if norm == "advisory support only":
        return 0.6
    if norm == "retrieved context only":
        return 0.3
    return 0.0


def evaluate_process_credibility(
    *,
    report: str,
    evidence_package: dict[str, object],
    assessment: dict[str, float],
    triage_decision: str,
    triage_details: dict[str, object] | None = None,
    expected_decision_use: str,
    credibility_profile: dict[str, object] | None = None,
) -> dict[str, object]:
    triage = _triage_credibility(
        triage_decision=triage_decision,
        triage_details=triage_details or {},
    )
    perception = _perception_credibility(
        evidence_package=evidence_package,
        credibility_profile=credibility_profile,
    )
    computation = _computation_credibility(evidence_package=evidence_package)
    audit = _audit_credibility(
        report=report,
        evidence_package=evidence_package,
        assessment=assessment,
        expected_decision_use=expected_decision_use,
    )

    audit_admissibility = {
        "status": str(triage.get("status", triage_decision or "block")),
        "reasons": list(triage.get("reasons", []) or []),
        "evidence_refs": list(triage.get("evidence_refs", []) or []),
    }

    stages = {
        "triage": triage,
        "perception": perception,
        "computation": computation,
        "audit": audit,
    }
    gating_status = _gating_status(triage_decision=triage_decision, stages=stages)
    if triage_decision == "block":
        bottleneck_stage = "triage"
        top_reasons = _process_top_reasons(bottleneck_stage=bottleneck_stage, stages=stages)
        summary = {
            "evaluable": False,
            "overall_score": None,
            "overall_level": "NOT_EVALUABLE",
            "gating_status": gating_status,
            "bottleneck_stage": bottleneck_stage,
            "top_reasons": top_reasons,
            "profile_version": credibility_profile.get("profile_version") if credibility_profile else None,
        }
    else:
        conditional_stage_scores = {
            "perception": float(perception["score"]),
            "computation": float(computation["score"]),
            "audit": float(audit["score"]),
        }
        bottleneck_stage = min(conditional_stage_scores, key=conditional_stage_scores.get)
        overall_score = round(conditional_stage_scores[bottleneck_stage], 4)
        top_reasons = _process_top_reasons(bottleneck_stage=bottleneck_stage, stages=stages)
        summary = {
            "evaluable": True,
            "overall_score": overall_score,
            "overall_level": credibility_level(overall_score),
            "gating_status": gating_status,
            "bottleneck_stage": bottleneck_stage,
            "top_reasons": top_reasons,
            "profile_version": credibility_profile.get("profile_version") if credibility_profile else None,
        }

    return {
        "audit_admissibility": audit_admissibility,
        "summary": summary,
        "triage": triage,
        "perception": perception,
        "computation": computation,
        "audit": audit,
    }


def _triage_credibility(
    *,
    triage_decision: str,
    triage_details: dict[str, object],
) -> dict[str, object]:
    candidate_segment_count = int(triage_details.get("candidate_segment_count", 0) or 0)
    consistency_flags = list(triage_details.get("consistency_flags", []) or [])
    failure_flags = list(triage_details.get("failure_flags", []) or [])
    required_columns = list(triage_details.get("required_columns", []) or [])
    row_count = int(triage_details.get("row_count", 0) or 0)

    segment_admissibility = 1.0 if candidate_segment_count > 0 else 0.0
    sequence_integrity = _quality_bucket(len(consistency_flags))
    field_validity = 0.2 if failure_flags else 1.0
    metadata_presence = 1.0 if row_count > 0 and bool(required_columns) else 0.0
    subscores = {
        "segment_admissibility": segment_admissibility,
        "sequence_integrity": sequence_integrity,
        "field_validity": field_validity,
        "metadata_presence": metadata_presence,
    }

    reasons: list[str] = []
    if triage_decision == "block":
        reasons.append("triage_block")
    elif triage_decision == "restricted":
        reasons.append("quality_flags_present")
    reasons.extend(consistency_flags[:2])
    reasons.extend(flag for flag in failure_flags[:2] if flag not in reasons)

    if triage_decision == "block":
        score = 0.0
        level = "BLOCKED"
        status = "block"
    else:
        score = _mean(subscores.values())
        if triage_decision == "restricted":
            score = min(score, 0.60)
            status = "restricted"
        else:
            status = "pass"
        level = credibility_level(score)

    return _stage_payload(
        score=score,
        level=level,
        status=status,
        subscores=subscores,
        reasons=reasons,
        evidence_refs=["triage_gate.details"],
    )


def _perception_credibility(
    *,
    evidence_package: dict[str, object],
    credibility_profile: dict[str, object] | None,
) -> dict[str, object]:
    proto = dict(evidence_package.get("protocol_binding", {}) or {})
    quality_flags = list(evidence_package.get("quality_flags", []) or [])
    distribution_diag = _distribution_support(
        evidence_package=evidence_package,
        credibility_profile=credibility_profile,
    )
    applicability = str(proto.get("applicability_status", "IN_PROTOCOL") or "IN_PROTOCOL")
    protocol_conformity = _protocol_conformity_score(applicability)
    sensor_consistency = _sensor_consistency_score(quality_flags)
    uncertainty_readiness = _uncertainty_readiness_score(evidence_package)
    distribution_support = round(
        _mean(
            [
                float(distribution_diag["degree_of_outlier_support"]),
                float(distribution_diag["distribution_match_support"]),
            ]
        ),
        4,
    )

    # --- Layer 3: Population-level MMD domain alignment ---
    domain_shift = dict(evidence_package.get("domain_shift", {}) or {})
    mmd_distance = float(domain_shift.get("mmd_distance", 0.0) or 0.0)
    if mmd_distance > 0.0:
        from .generalization import mmd_credibility_score
        mmd_domain_alignment: float | None = mmd_credibility_score(mmd_distance)
    else:
        mmd_domain_alignment = None  # absent → do not include in score

    reasons: list[str] = []
    if distribution_diag.get("profile_missing"):
        reasons.append("credibility_profile_missing")
    if distribution_support <= 0.20 or protocol_conformity <= 0.20:
        reasons.append("applicability_support_limited")
    elif distribution_support < 0.80:
        reasons.append("distribution_shift_detected")
    if mmd_domain_alignment is not None and mmd_domain_alignment < 0.50:
        reasons.append("mmd_domain_shift_severe")
    elif mmd_domain_alignment is not None and mmd_domain_alignment < 0.80:
        if "distribution_shift_detected" not in reasons:
            reasons.append("distribution_shift_detected")

    score_values = [protocol_conformity, sensor_consistency, uncertainty_readiness, distribution_support]
    if mmd_domain_alignment is not None:
        score_values.append(mmd_domain_alignment)
    score = _mean(score_values)

    status = "restricted" if score < 0.80 or distribution_support <= 0.20 else "pass"

    subscores: dict[str, float] = {
        "protocol_conformity": protocol_conformity,
        "sensor_consistency": sensor_consistency,
        "uncertainty_readiness": uncertainty_readiness,
        "distribution_support": distribution_support,
    }
    if mmd_domain_alignment is not None:
        subscores["mmd_domain_alignment"] = mmd_domain_alignment

    diagnostics: dict[str, object] = {
        "doo_value": distribution_diag.get("doo_value"),
        "doo_support": distribution_diag.get("degree_of_outlier_support"),
        "ommd_value": distribution_diag.get("ommd_value"),
        "ommd_support": distribution_diag.get("distribution_match_support"),
        "feature_outliers": distribution_diag.get("feature_outliers", []),
        "profile_version": distribution_diag.get("profile_version"),
    }
    if mmd_domain_alignment is not None:
        diagnostics["mmd_distance"] = mmd_distance
        diagnostics["mmd_domain_alignment"] = mmd_domain_alignment

    return _stage_payload(
        score=score,
        level=credibility_level(score),
        status=status,
        subscores=subscores,
        reasons=reasons,
        evidence_refs=["protocol_binding", "quality_flags", "credibility_features"],
        diagnostics=diagnostics,
    )


def _computation_credibility(*, evidence_package: dict[str, object]) -> dict[str, object]:
    metadata_availability = dict(evidence_package.get("metadata_availability", {}) or {})
    missing_count = sum(
        1
        for value in metadata_availability.values()
        if str(value or "").strip().lower() == "unavailable"
    )
    evidence_completeness = _evidence_completeness_score(evidence_package)
    uncertainty_consistency = _uncertainty_consistency_score(evidence_package)
    metadata_coverage = 1.0 if missing_count == 0 else 0.6 if missing_count == 1 else 0.2
    attribution_reliability = _attribution_reliability_score(evidence_package, missing_count)

    score = _mean(
        [
            evidence_completeness,
            uncertainty_consistency,
            metadata_coverage,
            attribution_reliability,
        ]
    )
    reasons: list[str] = []
    if evidence_completeness < 0.80:
        reasons.append("evidence_fields_incomplete")
    if metadata_coverage < 0.80:
        reasons.append("missing_key_metadata")
    if attribution_reliability <= 0.40:
        reasons.append("proxy_heavy_attribution")

    status = "restricted" if score < 0.80 else "pass"
    return _stage_payload(
        score=score,
        level=credibility_level(score),
        status=status,
        subscores={
            "evidence_completeness": evidence_completeness,
            "uncertainty_consistency": uncertainty_consistency,
            "metadata_coverage": metadata_coverage,
            "attribution_reliability": attribution_reliability,
        },
        reasons=reasons,
        evidence_refs=[
            "prediction_interval",
            "metadata_availability",
            "quality_flags",
            "dominant_attributed_feature",
        ],
    )


def _audit_credibility(
    *,
    report: str,
    evidence_package: dict[str, object],
    assessment: dict[str, float],
    expected_decision_use: str,
) -> dict[str, object]:
    claim_grounding = float(assessment.get("evidence_traceability", 0.0) or 0.0)
    boundary_consistency = _boundary_consistency_score(report)
    policy_consistency = _policy_consistency_score(report, evidence_package)
    decision_use_consistency = _decision_use_consistency(report, expected_decision_use)
    score = _mean(
        [
            claim_grounding,
            boundary_consistency,
            policy_consistency,
            decision_use_consistency,
        ]
    )
    reasons: list[str] = []
    if claim_grounding < 0.80:
        reasons.append("audit_grounding_limited")
    if policy_consistency < 0.80:
        reasons.append("policy_alignment_limited")
    if score < 0.50:
        reasons.append("manual_review_required")
    status = "restricted" if score < 0.80 else "pass"
    return _stage_payload(
        score=score,
        level=credibility_level(score),
        status=status,
        subscores={
            "claim_grounding": claim_grounding,
            "boundary_consistency": boundary_consistency,
            "policy_consistency": policy_consistency,
            "decision_use_consistency": decision_use_consistency,
        },
        reasons=reasons,
        evidence_refs=["claim_trace", "policy_context", "compliance_gaps"],
    )


def _distribution_support(
    *,
    evidence_package: dict[str, object],
    credibility_profile: dict[str, object] | None,
) -> dict[str, object]:
    features = dict(evidence_package.get("credibility_features", {}) or {})
    if credibility_profile is None or not features:
        return {
            "doo_value": None,
            "degree_of_outlier_support": 0.6,
            "ommd_value": None,
            "distribution_match_support": 0.6,
            "profile_version": credibility_profile.get("profile_version") if credibility_profile else None,
            "feature_outliers": [],
            "profile_missing": credibility_profile is None,
        }
    result = evaluate_distribution_support(credibility_profile, features)
    result["profile_missing"] = False
    return result


def _protocol_conformity_score(applicability: str) -> float:
    norm = applicability.strip().upper()
    if norm in {"IN_PROTOCOL", "IN PROTOCOL"}:
        return 1.0
    if "PARTIAL" in norm or "RESTRICTED" in norm:
        return 0.6
    return 0.2


def _sensor_consistency_score(quality_flags: list[str]) -> float:
    severe_flags = {
        "battery_sequence_missing",
        "probe_sequence_missing",
        "charging_segment_missing",
        "segment_quality_insufficient",
        "voltage_window_missing",
    }
    if any(flag in severe_flags for flag in quality_flags):
        return 0.2
    if quality_flags:
        return 0.6
    return 1.0


def _uncertainty_readiness_score(evidence_package: dict[str, object]) -> float:
    aleatoric = evidence_package.get("aleatoric_uncertainty")
    epistemic = evidence_package.get("epistemic_uncertainty")
    interval = list(evidence_package.get("prediction_interval", []) or [])
    if (
        aleatoric is not None
        and epistemic is not None
        and len(interval) >= 2
        and all(value is not None for value in interval[:2])
    ):
        return 1.0
    if (aleatoric is not None or epistemic is not None) or interval:
        return 0.6
    return 0.2


def _evidence_completeness_score(evidence_package: dict[str, object]) -> float:
    required = (
        "capacity_soh",
        "prediction_interval",
        "risk_label",
        "metadata_availability",
        "quality_flags",
        "protocol_binding",
    )
    missing = 0
    for key in required:
        value = evidence_package.get(key)
        if value is None:
            missing += 1
        elif isinstance(value, (list, dict)) and not value:
            missing += 1
    if missing == 0:
        return 1.0
    if missing == 1:
        return 0.6
    return 0.2


def _uncertainty_consistency_score(evidence_package: dict[str, object]) -> float:
    aleatoric = evidence_package.get("aleatoric_uncertainty")
    epistemic = evidence_package.get("epistemic_uncertainty")
    interval = list(evidence_package.get("prediction_interval", []) or [])
    capacity_soh = evidence_package.get("capacity_soh")
    if (
        aleatoric is None
        or epistemic is None
        or capacity_soh is None
        or len(interval) < 2
        or any(value is None for value in interval[:2])
    ):
        return 0.2
    half_width = max(float(interval[1]) - float(capacity_soh), float(capacity_soh) - float(interval[0]))
    discrepancy = abs((float(aleatoric) + float(epistemic)) - half_width)
    if discrepancy <= 0.01:
        return 1.0
    if discrepancy <= 0.03:
        return 0.6
    return 0.2


def _attribution_reliability_score(evidence_package: dict[str, object], missing_count: int) -> float:
    daf = dict(evidence_package.get("dominant_attributed_feature", {}) or {})
    drivers = list(daf.get("dominant_drivers", []) or [])
    driver = dict(drivers[0] or {}) if drivers else {}
    feature_type = str(
        driver.get("feature_type")
        or driver.get("proxy_class")
        or daf.get("top_feature_type")
        or ""
    ).strip()
    if feature_type == "direct_measurement":
        score = 1.0
    elif feature_type == "derived_physical_proxy":
        score = 0.8
    elif feature_type == "fleet_level_statistical_proxy":
        score = 0.6
    elif feature_type:
        score = 0.6
    else:
        score = 0.6 if drivers else 0.2
    if feature_type == "fleet_level_statistical_proxy" and missing_count > 0:
        score = min(score, 0.4)
    return round(score, 4)


def _boundary_consistency_score(report: str) -> float:
    has_section = bool(re.search(r"^##\s+\d+\.\s+Audit Confidence and Boundaries\s*$", report, flags=re.MULTILINE))
    has_decision = "Decision Use Level:" in report
    if has_section and has_decision:
        return 1.0
    if has_section or has_decision:
        return 0.6
    return 0.2


def _policy_consistency_score(report: str, evidence_package: dict[str, object]) -> float:
    policy_context = dict(evidence_package.get("policy_context", {}) or {})
    compliance_gaps = list(evidence_package.get("compliance_gaps", []) or [])
    top_policy_hit = dict(policy_context.get("top_policy_hit", {}) or {})
    if top_policy_hit:
        support_label = str(top_policy_hit.get("support_level", "") or "").strip()
        support_score = policy_support_strength_from_label(support_label)
        if support_score == 0.0:
            _, support_score = policy_support_strength_from_similarity(top_policy_hit.get("similarity_score"))
        appendix_present = "## Appendix E: Policy Context" in report
        support_line_present = "- Support level:" in report
        if appendix_present and support_line_present:
            return round(max(0.6, support_score), 4)
        return 0.2
    if compliance_gaps:
        return 1.0 if "## Appendix F: Compliance Gaps" in report else 0.2
    return 1.0


def _decision_use_consistency(report: str, expected_decision_use: str) -> float:
    exact = f"Decision Use Level: `{expected_decision_use}`" in report
    if exact:
        return 1.0
    if "Decision Use Level:" in report:
        return 0.2
    return 0.2


def _gating_status(*, triage_decision: str, stages: dict[str, dict[str, object]]) -> str:
    if triage_decision == "block":
        return "block"
    if triage_decision == "restricted":
        return "restricted"
    if any(str(stage.get("status", "pass")) == "restricted" for stage in stages.values() if stage):
        return "restricted"
    return "pass"


def _process_top_reasons(*, bottleneck_stage: str, stages: dict[str, dict[str, object]]) -> list[str]:
    reasons: list[str] = []
    bottleneck_reasons = list(dict(stages[bottleneck_stage]).get("reasons", []) or [])
    reasons.extend(bottleneck_reasons)
    reasons.append(f"{bottleneck_stage}_bottleneck")
    for stage_name in ("triage", "perception", "computation", "audit"):
        for reason in list(dict(stages[stage_name]).get("reasons", []) or []):
            if reason not in reasons:
                reasons.append(reason)
    return reasons[:3]


def _quality_bucket(flag_count: int) -> float:
    if flag_count <= 0:
        return 1.0
    if flag_count == 1:
        return 0.6
    return 0.2


def _mean(values) -> float:
    values = [float(value) for value in values]
    return round(mean(values), 4) if values else 0.0


def _stage_payload(
    *,
    score: float,
    level: str,
    status: str,
    subscores: dict[str, float],
    reasons: list[str],
    evidence_refs: list[str],
    diagnostics: dict[str, object] | None = None,
) -> dict[str, object]:
    payload = {
        "score": round(_clamp(score), 4),
        "level": level,
        "status": status,
        "subscores": {key: round(_clamp(value), 4) for key, value in subscores.items()},
        "reasons": list(dict.fromkeys(str(reason) for reason in reasons if reason)),
        "evidence_refs": evidence_refs,
    }
    if diagnostics:
        payload["diagnostics"] = diagnostics
    return payload


def _clamp(value: float) -> float:
    return max(0.0, min(1.0, float(value)))
