from __future__ import annotations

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


def evaluate_audit_credibility(
    *,
    report: str,
    evidence_package: dict[str, object],
    assessment: dict[str, float],
    triage_decision: str,
    expected_decision_use: str,
    credibility_profile: dict[str, object] | None = None,
) -> dict[str, object]:
    claims = _parse_claim_table(report)
    audit_consistency, consistency_diag = _audit_consistency_score(
        report=report,
        evidence_package=evidence_package,
        assessment=assessment,
        expected_decision_use=expected_decision_use,
        claims=claims,
    )
    distribution_diag = _distribution_scores(
        evidence_package=evidence_package,
        credibility_profile=credibility_profile,
    )
    degree_of_outlier_support = float(distribution_diag["degree_of_outlier_support"])
    distribution_match_support = float(distribution_diag["distribution_match_support"])
    governance_validity, governance_diag = _governance_validity_score(
        report=report,
        evidence_package=evidence_package,
        assessment=assessment,
        expected_decision_use=expected_decision_use,
    )

    criteria_scores = {
        "CR1 Audit Consistency": round(audit_consistency, 4),
        "CR2 Degree of Outlier Support": round(degree_of_outlier_support, 4),
        "CR3 Distribution Match Support": round(distribution_match_support, 4),
        "CR4 Governance Validity": round(governance_validity, 4),
    }

    score = (
        0.35 * criteria_scores["CR1 Audit Consistency"]
        + 0.20 * criteria_scores["CR2 Degree of Outlier Support"]
        + 0.20 * criteria_scores["CR3 Distribution Match Support"]
        + 0.25 * criteria_scores["CR4 Governance Validity"]
    )

    failures: list[str] = []
    gating_status = "pass"
    if triage_decision == "block":
        score = min(score, 0.20)
        gating_status = "block"
        failures.append("triage_block")

    metadata_availability = dict(evidence_package.get("metadata_availability", {}) or {})
    compliance_gaps = list(evidence_package.get("compliance_gaps", []) or [])
    missing_key_metadata = any(
        str(metadata_availability.get(key, "")).lower() == "unavailable"
        for key in ("bms_software_version", "balancing_state")
    )
    if missing_key_metadata and compliance_gaps:
        score = min(score, 0.60)
        gating_status = "restricted" if gating_status != "block" else gating_status
        failures.append("missing_metadata_with_compliance_gaps")
    if criteria_scores["CR1 Audit Consistency"] < 0.50:
        score = min(score, 0.50)
        gating_status = "restricted" if gating_status != "block" else gating_status
        failures.append("audit_consistency_limited")
    if criteria_scores["CR4 Governance Validity"] < 0.50:
        score = min(score, 0.60)
        gating_status = "restricted" if gating_status != "block" else gating_status
        failures.append("governance_validity_limited")
    if credibility_profile is None:
        score = min(score, 0.60)
        gating_status = "restricted" if gating_status != "block" else gating_status
        failures.append("credibility_profile_missing")

    score = round(_clamp(score), 4)
    level = "BLOCKED" if triage_decision == "block" else credibility_level(score)
    if gating_status == "pass" and level != "HIGH":
        gating_status = "restricted"

    top_reasons = _top_reasons(criteria_scores, failures)
    summary = _credibility_summary(level=level, gating_status=gating_status, top_reasons=top_reasons)

    return {
        "score": score,
        "level": level,
        "summary": summary,
        "criteria_scores": criteria_scores,
        "gating_status": gating_status,
        "top_reasons": top_reasons,
        "evidence_refs": [
            "claim_trace",
            "policy_context",
            "compliance_gaps",
            "metadata_availability",
            "credibility_features",
        ],
        "profile_version": distribution_diag.get("profile_version"),
        "distribution_diagnostics": distribution_diag,
        "audit_consistency_diagnostics": consistency_diag,
        "governance_diagnostics": governance_diag,
    }


def _audit_consistency_score(
    *,
    report: str,
    evidence_package: dict[str, object],
    assessment: dict[str, float],
    expected_decision_use: str,
    claims: list[dict[str, str]],
) -> tuple[float, dict[str, object]]:
    claim_evidence_coverage = float(assessment.get("evidence_traceability", 0.0) or 0.0)
    numeric_consistency = _numeric_consistency_score(report, evidence_package)
    uncertainty_wording_alignment = _uncertainty_wording_alignment(report, evidence_package)
    decision_use_consistency = _decision_use_consistency(report, expected_decision_use)
    score = mean(
        [
            claim_evidence_coverage,
            numeric_consistency,
            uncertainty_wording_alignment,
            decision_use_consistency,
        ]
    )
    return score, {
        "claim_count": len(claims),
        "claim_evidence_coverage": round(claim_evidence_coverage, 4),
        "numeric_consistency": round(numeric_consistency, 4),
        "uncertainty_wording_alignment": round(uncertainty_wording_alignment, 4),
        "decision_use_consistency": round(decision_use_consistency, 4),
    }


def _distribution_scores(
    *,
    evidence_package: dict[str, object],
    credibility_profile: dict[str, object] | None,
) -> dict[str, object]:
    features = dict(evidence_package.get("credibility_features", {}) or {})
    if credibility_profile is None:
        return {
            "doo_value": None,
            "degree_of_outlier_support": 0.6,
            "ommd_value": None,
            "distribution_match_support": 0.6,
            "profile_version": None,
            "feature_outliers": [],
        }
    if not features:
        return {
            "doo_value": None,
            "degree_of_outlier_support": 0.6,
            "ommd_value": None,
            "distribution_match_support": 0.6,
            "profile_version": credibility_profile.get("profile_version"),
            "feature_outliers": [],
        }
    return evaluate_distribution_support(credibility_profile, features)


def _governance_validity_score(
    *,
    report: str,
    evidence_package: dict[str, object],
    assessment: dict[str, float],
    expected_decision_use: str,
) -> tuple[float, dict[str, object]]:
    boundary_declaration_validity = 1.0 if "## 8. Audit Confidence and Boundaries" in report else 0.2
    decision_use_restriction_validity = _decision_use_consistency(report, expected_decision_use)
    compliance_gaps = list(evidence_package.get("compliance_gaps", []) or [])
    if not compliance_gaps:
        compliance_gap_consistency = 1.0 if "No compliance gaps identified." in report else 0.6
    else:
        compliance_gap_consistency = 1.0 if "Compliance gap:" in report else 0.2

    top_policy_hit = dict((evidence_package.get("policy_context", {}) or {}).get("top_policy_hit", {}) or {})
    support_label = str(top_policy_hit.get("support_level", "") or "").strip()
    policy_support_strength = policy_support_strength_from_label(support_label)
    if policy_support_strength == 0.0:
        _, policy_support_strength = policy_support_strength_from_similarity(top_policy_hit.get("similarity_score"))
    if not top_policy_hit and not compliance_gaps:
        policy_support_strength = max(policy_support_strength, float(assessment.get("meta_cognitive_declaration_coverage", 0.0) or 0.0))

    score = mean(
        [
            boundary_declaration_validity,
            decision_use_restriction_validity,
            compliance_gap_consistency,
            policy_support_strength,
        ]
    )
    return score, {
        "boundary_declaration_validity": round(boundary_declaration_validity, 4),
        "decision_use_restriction_validity": round(decision_use_restriction_validity, 4),
        "compliance_gap_consistency": round(compliance_gap_consistency, 4),
        "policy_support_strength": round(policy_support_strength, 4),
    }


def _numeric_consistency_score(report: str, evidence_package: dict[str, object]) -> float:
    matches = []
    cap_soh = evidence_package.get("capacity_soh")
    energy_soh = evidence_package.get("energy_soh")
    prediction_interval = list(evidence_package.get("prediction_interval", []) or [])
    grade = evidence_package.get("health_grade")

    if cap_soh is not None:
        matches.append(_number_present(report, float(cap_soh)))
    if energy_soh is not None:
        matches.append(_number_present(report, float(energy_soh)))
    if len(prediction_interval) >= 2 and all(item is not None for item in prediction_interval[:2]):
        matches.append(_number_present(report, float(prediction_interval[0])))
        matches.append(_number_present(report, float(prediction_interval[1])))
    if grade is not None:
        matches.append(f"Health Grade: **`{grade}`**" in report)

    if not matches:
        return 0.6
    ratio = sum(1.0 if matched else 0.0 for matched in matches) / len(matches)
    if ratio >= 0.95:
        return 1.0
    if ratio >= 0.50:
        return 0.6
    return 0.2


def _uncertainty_wording_alignment(report: str, evidence_package: dict[str, object]) -> float:
    confidence = str(evidence_package.get("present_state_confidence", "LOW"))
    exact_confidence = f"Confidence is {confidence}" in report
    exact_summary = f"Present-State Confidence: `{confidence}`" in report
    if exact_confidence and exact_summary:
        return 1.0
    if exact_confidence or exact_summary:
        return 0.6
    return 0.2


def _decision_use_consistency(report: str, expected_decision_use: str) -> float:
    exact = f"Decision Use Level: `{expected_decision_use}`" in report
    if exact:
        return 1.0
    if "Decision Use Level:" in report:
        return 0.2
    return 0.2


def _parse_claim_table(report: str) -> list[dict[str, str]]:
    claims: list[dict[str, str]] = []
    in_table = False
    headers: list[str] = []
    for line in report.splitlines():
        stripped = line.strip()
        if "claim_id" in stripped and "claim_type" in stripped and "|" in stripped:
            headers = [header.strip() for header in stripped.split("|") if header.strip()]
            in_table = True
            continue
        if in_table and stripped.startswith("|---"):
            continue
        if in_table and stripped.startswith("|") and "C0" in stripped:
            cells = [cell.strip() for cell in stripped.split("|") if cell.strip()]
            if len(cells) >= len(headers):
                claims.append({header: cells[idx] if idx < len(cells) else "" for idx, header in enumerate(headers)})
        elif in_table and not stripped.startswith("|"):
            in_table = False
    return claims


def _number_present(report: str, value: float) -> bool:
    variants = {
        f"{value:.6f}",
        f"{value:.4f}",
        f"{value:.3f}",
        f"{value:.1f}",
    }
    return any(variant in report for variant in variants)


def _top_reasons(criteria_scores: dict[str, float], failures: list[str]) -> list[str]:
    ordered_criteria = sorted(criteria_scores.items(), key=lambda item: (item[1], item[0]))
    reasons = [f"{name} is the weakest credibility criterion." for name, _ in ordered_criteria[:2]]
    for failure in failures:
        if failure not in reasons:
            reasons.append(failure)
    return reasons[:3]


def _credibility_summary(*, level: str, gating_status: str, top_reasons: list[str]) -> str:
    if level == "BLOCKED":
        return "The audit is not credible for downstream use because admissibility gating blocked the case."
    if level == "HIGH" and gating_status == "pass":
        return "The audit is credible for downstream use because audit consistency, distribution support, and governance validity are all strong."
    if level == "MEDIUM":
        return "The audit is partially credible but should remain restricted because one or more credibility criteria are only moderate."
    return "The audit is low-credibility and should be treated as informational because key credibility criteria remain weak."


def _clamp(value: float) -> float:
    return max(0.0, min(1.0, float(value)))
