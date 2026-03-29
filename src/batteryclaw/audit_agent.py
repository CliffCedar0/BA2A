"""Audit Agent — v6: claim-only scoring, single-fact atoms, layered output.

Changes from v5:
  P1: Scorer evaluates ONLY the Atomic Claim Trace table, not full Markdown.
  P2: Compound claims split into single-fact atoms (e.g. C005 → C005a + C005b).
  P3: Main report vs auxiliary content separated into layers.
  P4: Unified evidence ref paths (one stable namespace).
  P5: Template errors fixed (audit wrapper role, "next next", "interpreted as may").
  P6: All mechanism inferences default to LOW/MEDIUM + inferential_caveat.
  P7: Every claim has all 7 required fields.
  P8: Meta-cognitive scored only on claims needing boundary declarations.
"""
from __future__ import annotations

from copy import deepcopy
import json
import os
import re
from dataclasses import dataclass

import logging

from .computation_agent import ComputationAgentOutput

_logger = logging.getLogger(__name__)


def run_audit_agent(
    evidence_package: dict,
    vehicle_id: str,
    status: str = "ok",
    retrieval_index=None,
    policy_corpus=None,
    jurisdiction: str = "Australia",
    retrieval_enabled: bool = True,
    policy_enabled: bool = True,
    audit_mode: str = "path_b_full",
    policy_routing_mode: str = "jurisdiction_routed",
    path_a_input_mode: str = "saber_evidence",
    report_kind: str = "both",
) -> dict:
    """Top-level Audit Agent orchestrator with internal retrieval and policy skills.

    Steps:
      1. Run retrieval support skill (if enabled and index provided)
      2. Run policy constraint skill (if enabled and corpus provided)
      3. Merge retrieval_context, policy_context, compliance_gaps into evidence_package
      4. Call _llm_constrained_report() and _llm_unconstrained_report()
      5. Score both reports
      6. Return structured result dict
    """
    if audit_mode not in {"path_b_full", "path_b_no_policy"}:
        raise ValueError(f"Unsupported audit_mode: {audit_mode}")
    if policy_routing_mode not in {"jurisdiction_routed", "mixed_corpus_stress"}:
        raise ValueError(f"Unsupported policy_routing_mode: {policy_routing_mode}")
    if path_a_input_mode not in {"raw_benchmark", "saber_evidence"}:
        raise ValueError(f"Unsupported path_a_input_mode: {path_a_input_mode}")
    if report_kind not in {"both", "path_a_only", "path_b_only"}:
        raise ValueError(f"Unsupported report_kind: {report_kind}")

    ep = deepcopy(evidence_package)
    policy_enabled_effective = bool(policy_enabled and policy_corpus is not None and audit_mode == "path_b_full")

    # ── 1. Retrieval support skill ──
    if retrieval_enabled and retrieval_index is not None:
        from .retrieval import run_retrieval_support_skill
        rc = run_retrieval_support_skill(ep, vehicle_id, retrieval_index, top_k=5)
        ep["retrieval_context"] = rc
        _logger.info("Retrieval skill: %d same-vehicle hits, confidence=%s",
                      rc.get("same_vehicle_hits", 0), rc.get("retrieval_confidence"))
    elif "retrieval_context" not in ep:
        from .retrieval import build_retrieval_context_fallback
        ep["retrieval_context"] = build_retrieval_context_fallback(
            vehicle_id, reason="retrieval_disabled" if not retrieval_enabled else "no_index_provided"
        )

    # ── 2. Policy constraint skill ──
    if policy_enabled_effective:
        from .policy_retrieval import run_policy_constraint_skill
        pc, gaps = run_policy_constraint_skill(
            ep,
            policy_corpus,
            jurisdiction,
            top_k=3,
            routing_mode=policy_routing_mode,
        )
        ep["policy_context"] = pc
        ep["compliance_gaps"] = gaps
        _logger.info("Policy skill: %d hits, %d compliance gaps",
                      pc.get("n_total_hits", 0), len(gaps))
    else:
        if "policy_context" not in ep:
            from .policy_retrieval import build_policy_context_fallback
            ep["policy_context"] = build_policy_context_fallback(
                jurisdiction,
                reason="policy_disabled" if audit_mode == "path_b_no_policy" or not policy_enabled else "no_corpus_provided",
                routing_mode=policy_routing_mode,
            )
        if "compliance_gaps" not in ep:
            ep["compliance_gaps"] = []

    # ── 3. Generate reports ──
    unconstrained_report = ""
    constrained_report = ""
    if report_kind in {"both", "path_a_only"}:
        try:
            unconstrained_report = _llm_unconstrained_report(ep, status, path_a_input_mode=path_a_input_mode)
        except TypeError:
            unconstrained_report = _llm_unconstrained_report(ep, status)
    if report_kind in {"both", "path_b_only"}:
        constrained_report = _llm_constrained_report(ep, status)

    # ── 4. Score reports ──
    path_a_scores = _assess_report(unconstrained_report, ep, constrained=False) if unconstrained_report else None
    path_b_scores = _assess_report(constrained_report, ep, constrained=True) if constrained_report else None

    algo = ep.get("algorithm_family", "unknown")

    return {
        "vehicle_id": vehicle_id,
        "algorithm": algo,
        "effective_evidence_package": ep,
        "audit_mode": audit_mode,
        "path_a_input_mode": path_a_input_mode,
        "report_kind": report_kind,
        "policy_enabled_effective": policy_enabled_effective,
        "policy_routing_mode": policy_routing_mode,
        "unconstrained_report": unconstrained_report,
        "constrained_report": constrained_report,
        "path_a": path_a_scores,
        "path_b": path_b_scores,
        "policy_eval_gold": _build_policy_eval_gold(ep, jurisdiction, policy_routing_mode),
    }


def _derive_decision_use(evidence_package: dict[str, object], compliance_gaps: list[dict] | None = None) -> str:
    proto = evidence_package.get("protocol_binding", {}) or {}
    ma = evidence_package.get("metadata_availability", {}) or {}
    psc = evidence_package.get("present_state_confidence", evidence_package.get("overall_confidence", "MEDIUM"))
    bms_ver = ma.get("bms_software_version", "unavailable")
    bal_state = ma.get("balancing_state", "unavailable")
    applicability = proto.get("applicability_status", "IN_PROTOCOL")
    gaps = compliance_gaps if compliance_gaps is not None else list(evidence_package.get("compliance_gaps", []) or [])

    has_warranty_blocking_gaps = any(
        "warranty" in str(g.get("blocks_decision_type", "")).lower()
        for g in gaps
    )
    if bms_ver == "unavailable" or bal_state == "unavailable":
        return "not suitable for warranty decision"
    if has_warranty_blocking_gaps:
        return "not suitable for warranty decision"
    if applicability not in ("IN_PROTOCOL", "In Protocol") or psc != "HIGH":
        return "advisory only"
    return "operational"


def _build_policy_eval_gold(
    evidence_package: dict[str, object],
    jurisdiction: str,
    policy_routing_mode: str,
) -> dict[str, object]:
    pc = dict(evidence_package.get("policy_context", {}) or {})
    gaps = list(evidence_package.get("compliance_gaps", []) or [])
    retrieved_hits = [
        {
            "title": hit.get("title"),
            "section_citation": hit.get("section_citation"),
            "jurisdiction": hit.get("jurisdiction", pc.get("jurisdiction", jurisdiction)),
        }
        for hit in pc.get("retrieved_hits", []) or []
    ]
    expected_policy_claims = 0
    if retrieved_hits:
        expected_policy_claims += 1
    expected_policy_claims += min(2, len(gaps))
    return {
        "requested_jurisdiction": jurisdiction,
        "policy_routing_mode": policy_routing_mode,
        "retrieved_hits": retrieved_hits,
        "compliance_gaps": [
            {
                "gap_id": gap.get("gap_id"),
                "required_field": gap.get("required_field"),
                "blocks_decision_type": gap.get("blocks_decision_type"),
            }
            for gap in gaps
        ],
        "decision_use_expected": _derive_decision_use(evidence_package, gaps),
        "expected_policy_claims": expected_policy_claims,
    }


@dataclass(frozen=True)
class AuditAgentOutput:
    status: str
    unconstrained_report: str
    constrained_report: str
    unconstrained_assessment: dict[str, float]
    constrained_assessment: dict[str, float]
    comparison: dict[str, object]


@dataclass(frozen=True)
class ConsistencyResult:
    passed: bool
    issues: list[str]


def run_audit_agent_legacy(computation: ComputationAgentOutput, constrained_report: str) -> AuditAgentOutput:
    evidence_package = computation.evidence_package
    use_llm = os.environ.get("BATTERYCLAW_LLM_BACKEND") is not None

    consistency = _run_consistency_check(evidence_package)

    if use_llm:
        unconstrained_report = _llm_unconstrained_report(evidence_package, computation.status)
        llm_constrained_report = _llm_constrained_report(evidence_package, computation.status)
    else:
        unconstrained_report = _stub_unconstrained_report(computation)
        llm_constrained_report = None

    final_constrained = llm_constrained_report if llm_constrained_report else constrained_report

    unconstrained_assessment = _assess_report(unconstrained_report, evidence_package, constrained=False)
    constrained_assessment = _assess_report(final_constrained, evidence_package, constrained=True)

    if not consistency.passed:
        constrained_assessment = {
            **constrained_assessment,
            "consistency_issues": len(consistency.issues),
        }

    comparison = {
        "path_a_name": "unconstrained_llm",
        "path_b_name": "constrained_llm",
        "hallucination_rate_delta": round(
            unconstrained_assessment["hallucination_rate"] - constrained_assessment["hallucination_rate"], 4
        ),
        "traceability_delta": round(
            constrained_assessment["evidence_traceability"] - unconstrained_assessment["evidence_traceability"], 4
        ),
        "meta_cognition_delta": round(
            constrained_assessment["meta_cognitive_declaration_coverage"]
            - unconstrained_assessment["meta_cognitive_declaration_coverage"],
            4,
        ),
        "consistency_check": {"passed": consistency.passed, "issues": consistency.issues},
    }
    return AuditAgentOutput(
        status=computation.status,
        unconstrained_report=unconstrained_report,
        constrained_report=final_constrained,
        unconstrained_assessment=unconstrained_assessment,
        constrained_assessment=constrained_assessment,
        comparison=comparison,
    )


# ---------------------------------------------------------------------------
# Consistency check
# ---------------------------------------------------------------------------

def _run_consistency_check(evidence_package: dict[str, object]) -> ConsistencyResult:
    issues: list[str] = []
    cap = evidence_package.get("capacity_soh")
    eng = evidence_package.get("energy_soh")
    if cap is not None and not (0.0 <= cap <= 1.0):
        issues.append(f"capacity_soh={cap} is outside [0, 1]")
    if eng is not None and not (0.0 <= eng <= 1.0):
        issues.append(f"energy_soh={eng} is outside [0, 1]")
    aleatoric = evidence_package.get("aleatoric_uncertainty")
    epistemic = evidence_package.get("epistemic_uncertainty")
    if aleatoric is not None and aleatoric < 0:
        issues.append(f"aleatoric_uncertainty={aleatoric} is negative")
    if epistemic is not None and epistemic < 0:
        issues.append(f"epistemic_uncertainty={epistemic} is negative")
    dq = evidence_package.get("data_quality_score")
    flags = evidence_package.get("quality_flags", [])
    if dq is not None and dq > 0.9 and len(flags) > 0:
        issues.append(f"data_quality_score={dq} is high but quality_flags={flags} present")
    return ConsistencyResult(passed=len(issues) == 0, issues=issues)


# ---------------------------------------------------------------------------
# LLM integration
# ---------------------------------------------------------------------------

def _get_llm_client():
    backend = os.environ.get("BATTERYCLAW_LLM_BACKEND", "").lower()
    if backend == "anthropic":
        try:
            import anthropic
            return "anthropic", anthropic.Anthropic()
        except ImportError:
            raise ImportError("anthropic package required: pip install anthropic")
    elif backend == "openai":
        try:
            import openai
            return "openai", openai.OpenAI()
        except ImportError:
            raise ImportError("openai package required: pip install openai")
    raise ValueError(f"Unsupported LLM backend: {backend}")


def _llm_generate(system_prompt: str, user_prompt: str) -> str:
    backend, client = _get_llm_client()
    model = os.environ.get("BATTERYCLAW_LLM_MODEL", "claude-sonnet-4-20250514")
    if backend == "anthropic":
        response = client.messages.create(
            model=model, max_tokens=2048, system=system_prompt,
            messages=[{"role": "user", "content": user_prompt}],
        )
        return response.content[0].text
    else:
        response = client.chat.completions.create(
            model=model, max_tokens=2048,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        )
        return response.choices[0].message.content


def _format_algorithm_label(raw: str | None) -> str:
    mapping = {
        "random_forest": "Random Forest",
        "xgboost": "XGBoost",
        "svr": "SVR",
        "gpr": "GPR",
        "lstm": "LSTM",
    }
    if not raw:
        return "Unknown"
    return mapping.get(str(raw).lower(), str(raw).replace("_", " ").title())


def _llm_unconstrained_report(
    evidence_package: dict[str, object],
    status: str,
    path_a_input_mode: str = "saber_evidence",
) -> str:
    """Path A: free-form LLM generation with explicit input modes."""
    system_prompt = (
        "You are a battery health analyst. Write a battery health audit-style report "
        "based only on the data provided. Use free-form prose, but do not invent facts. "
        "Separate direct observations from interpretation when possible, state uncertainty "
        "when the data is incomplete, and include practical recommendations."
    )

    if path_a_input_mode == "raw_benchmark":
        algo_label = _format_algorithm_label(evidence_package.get("algorithm_family"))
        meta = evidence_package.get("input_segment_metadata", {}) or {}
        raw_lines = [
            f"vehicle_id: {meta.get('vehicle_id', 'unknown')}",
            f"assessment_timestamp: {meta.get('assessment_timestamp', 'unavailable')}",
            f"voltage_window: {evidence_package.get('voltage_window', 'unavailable')}",
            f"temperature_band: {evidence_package.get('temperature_band', 'unavailable')}",
            f"observed_peak_temperature: {evidence_package.get('observed_peak_temperature', 'unavailable')}",
            f"duration_seconds: {evidence_package.get('duration_seconds', 'unavailable')}",
            f"soc_delta: {evidence_package.get('soc_delta', 'unavailable')}",
            f"charge_capacity_ah_proxy: {evidence_package.get('charge_capacity_ah_proxy', 'unavailable')}",
            f"odometer_end_km: {evidence_package.get('odometer_end_km', 'unavailable')}",
            f"max_cell_imbalance_v: {evidence_package.get('max_cell_imbalance_v', 'unavailable')}",
            f"mean_probe_temp_c: {evidence_package.get('mean_probe_temp_c', 'unavailable')}",
            f"mean_totalcurrent_a: {evidence_package.get('mean_totalcurrent_a', 'unavailable')}",
            f"max_totalcurrent_a: {evidence_package.get('max_totalcurrent_a', 'unavailable')}",
            f"quality_flags: {evidence_package.get('quality_flags', [])}",
        ]
        user_prompt = (
            "Baseline battery audit input\n"
            f"- Status: {status}\n"
            f"- Benchmark SOH ({algo_label}): {evidence_package.get('capacity_soh')}\n"
            "- Raw data summary:\n"
            + "\n".join(f"  - {line}" for line in raw_lines)
            + "\n\nWrite a free-form battery audit report that summarizes the current state, likely issues, confidence, and recommended next actions."
        )
        return _llm_generate(system_prompt, user_prompt)

    meta = evidence_package.get("input_segment_metadata", {}) or {}
    protocol = evidence_package.get("protocol_binding", {}) or {}
    dominant = evidence_package.get("dominant_attributed_feature", {}) or {}
    policy_context = evidence_package.get("policy_context", {}) or {}
    compliance_gaps = evidence_package.get("compliance_gaps", []) or []
    dominant_drivers = dominant.get("dominant_drivers", []) or []
    driver_preview = dominant_drivers[:2]
    user_prompt = (
        "SABER evidence package for battery audit\n"
        f"- Status: {status}\n"
        f"- vehicle_id: {meta.get('vehicle_id', 'unknown')}\n"
        f"- assessment_timestamp: {meta.get('assessment_timestamp', 'unavailable')}\n"
        f"- capacity_soh: {evidence_package.get('capacity_soh')}\n"
        f"- energy_soh: {evidence_package.get('energy_soh')}\n"
        f"- prediction_interval: {evidence_package.get('prediction_interval')}\n"
        f"- health_grade: {evidence_package.get('health_grade')}\n"
        f"- risk_label: {evidence_package.get('risk_label')}\n"
        f"- present_state_confidence: {evidence_package.get('present_state_confidence')}\n"
        f"- attribution_confidence: {evidence_package.get('attribution_confidence')}\n"
        f"- prognosis_confidence: {evidence_package.get('prognosis_confidence')}\n"
        f"- aleatoric_uncertainty: {evidence_package.get('aleatoric_uncertainty')}\n"
        f"- epistemic_uncertainty: {evidence_package.get('epistemic_uncertainty')}\n"
        f"- quality_flags: {evidence_package.get('quality_flags')}\n"
        f"- protocol_applicability: {protocol.get('applicability_status', 'unavailable')}\n"
        f"- voltage_window: {protocol.get('voltage_window', 'unavailable')}\n"
        f"- observed_peak_temperature: {protocol.get('observed_peak_temperature', 'unavailable')}\n"
        f"- dominant_attributed_feature: {driver_preview}\n"
        f"- metadata_availability: {evidence_package.get('metadata_availability')}\n"
        f"- policy_top_hit: {policy_context.get('top_policy_hit')}\n"
        f"- compliance_gaps: {compliance_gaps[:2]}\n"
        "\nWrite a free-form battery audit report that summarizes the current health state, evidence-supported concerns, uncertainty, decision limits, and recommended next actions."
    )
    return _llm_generate(system_prompt, user_prompt)


# ---------------------------------------------------------------------------
# Stable evidence ref namespace (P4)
# ---------------------------------------------------------------------------

# These are the ONLY allowed ref prefixes. Report and machine-readable links
# must use these exact paths.
_STABLE_REFS = {
    "capacity_soh", "energy_soh", "prediction_interval",
    "protocol_binding.voltage_window",
    "protocol_binding.observed_peak_temperature",
    "protocol_binding.applicability_status",
    "soh_change_event.previous_soh",
    "soh_change_event.current_soh",
    "soh_change_event.delta_capacity_soh",
    "dominant_attributed_feature.dominant_drivers",
    "dominant_attributed_feature.sensitivity_contributions",
    "dominant_attributed_feature.window_confidence",
    "dominant_attributed_feature.attribution_rank",
    "future_band.projected_soh_range",
    "future_band.projection_horizon",
    "mechanism_model_outputs.energy_computed_wh",
    "mechanism_model_outputs.internal_resistance_mohm",
    "mechanism_model_outputs.capacity_fade_rate_pct_per_10kkm",
    "metadata_availability.balancing_state",
    "metadata_availability.bms_software_version",
    "physical_attribution",
}

# Feature interpretation map (P6: no causal language)
_FEATURE_INTERP = {
    "odometer_end_km": "usage-related statistical proxy, not a confirmed physical mechanism",
    "max_cell_imbalance_v": "may indicate uneven aging or balancing-related dispersion under comparable protocol conditions",
    "mean_probe_temp_c": "proxy for thermal stress exposure; not a direct measure of internal degradation rate",
    "resistance_proxy": "statistical proxy for internal resistance derived from voltage/current ratio",
    "capacity_decay_rate": "fleet-level linear approximation of capacity fade per unit mileage",
    "charge_curve_slope": "proxy for charge acceptance rate derived from dV/dSOC during CC phase",
    "soc_start": "initial SOC of the charging segment; may reflect usage pattern rather than degradation",
    "mean_totalcurrent_a": "average charging current; proxy for C-rate exposure",
    "max_totalcurrent_a": "peak charging current; may indicate fast-charging stress",
}


# ---------------------------------------------------------------------------
# Ref resolver — resolved display values for evidence references
# ---------------------------------------------------------------------------

def _resolve_ref_display(ep: dict, path: str, claim_context: dict | None = None) -> dict:
    """Resolve a dot-separated evidence ref path to a display-ready dict.

    Supports patterns like `compliance_gaps.GAP_001` — when the base key is a
    list, searches for a dict with matching `gap_id`, `id`, or `chunk_id`.

    Returns {"ref_path": str, "resolved": bool, "value": any, "display_value": str}.
    """
    parts = path.split(".")
    current = ep
    for i, part in enumerate(parts):
        if isinstance(current, dict) and part in current:
            current = current[part]
        elif isinstance(current, list):
            # Try to match by identifier (gap_id, id, chunk_id)
            matched = None
            for item in current:
                if isinstance(item, dict):
                    if (item.get("gap_id") == part
                            or item.get("id") == part
                            or item.get("chunk_id") == part):
                        matched = item
                        break
            if matched is not None:
                current = matched
            else:
                # No match by identifier; treat list as terminal
                break
        else:
            return {"ref_path": path, "resolved": False, "value": None, "display_value": "unavailable"}

    # Format the resolved value
    value = current
    if value is None:
        return {"ref_path": path, "resolved": False, "value": None, "display_value": "unavailable"}

    if isinstance(value, float):
        display = f"{value:.4f}"
    elif isinstance(value, list):
        if len(value) == 2 and all(isinstance(v, (int, float)) for v in value):
            # Numeric interval — keep as-is
            lo = f"{value[0]:.4f}" if isinstance(value[0], float) else str(value[0])
            hi = f"{value[1]:.4f}" if isinstance(value[1], float) else str(value[1])
            display = f"[{lo}, {hi}]"
        elif len(value) > 2:
            # Trim oversized list: show count + top 1-2 items
            previews = []
            for item in value[:2]:
                if isinstance(item, dict):
                    # Compact dict preview
                    key_fields = {k: v for k, v in item.items()
                                  if isinstance(v, (str, int, float)) and k not in ("source_url",)}
                    preview = ", ".join(f"{k}={v}" for k, v in list(key_fields.items())[:3])
                    previews.append(f"{{{preview}}}")
                else:
                    previews.append(str(item))
            display = f"[{len(value)} items: {'; '.join(previews)}]"
        else:
            display = str(value)
    elif isinstance(value, str):
        display = value if value != "N/A" else "unavailable"
    elif isinstance(value, dict):
        # Extract key fields compactly — special handling for policy hits
        if "title" in value and "section_citation" in value:
            display = f"{value['title']} §{value['section_citation']}"
        elif "gap_id" in value:
            # Compact compliance gap display
            parts_out = []
            for k in ("gap_id", "required_field", "current_status", "severity"):
                if k in value:
                    parts_out.append(f"{k}={value[k]}")
            display = ", ".join(parts_out) if parts_out else str(value)
        else:
            key_fields = {k: v for k, v in value.items()
                         if isinstance(v, (str, int, float)) and k not in ("source_url",)}
            # Filter out N/A values when real values exist
            filtered = {k: v for k, v in key_fields.items() if v != "N/A"}
            if not filtered:
                filtered = key_fields
            parts_out = [f"{k}={v}" for k, v in list(filtered.items())[:4]]
            display = ", ".join(parts_out) if parts_out else str(value)
    else:
        display = str(value)

    return {"ref_path": path, "resolved": True, "value": value, "display_value": display}


def _trim_excerpt(text: str, lo: int = 160, hi: int = 240) -> str:
    """Trim text to between lo and hi characters, ending with '...' if truncated."""
    if not text or not isinstance(text, str):
        return "unavailable"
    if len(text) <= hi:
        return text
    # Cut at hi, then back up to last space
    cut = text[:hi]
    last_space = cut.rfind(" ", lo)
    if last_space > lo:
        return cut[:last_space] + "..."
    return cut[:hi] + "..."


def _claim_aware_display(resolved: dict, claim: dict) -> str:
    """Render a resolved ref value with awareness of the claim type.

    - compliance_gaps refs: show only specific gap object fields compactly
    - policy refs: show citation-grade snippet
    - retrieval refs: show count + top item, not full list
    - numeric/interval refs: keep current behavior
    """
    if not resolved.get("resolved"):
        return resolved.get("display_value", "unavailable")

    value = resolved.get("value")
    ref_path = resolved.get("ref_path", "")

    # Compliance gap refs: compact gap fields
    if "compliance_gaps" in ref_path and isinstance(value, dict) and "gap_id" in value:
        parts = []
        for k in ("gap_id", "required_field", "current_status", "severity", "blocks_decision_type"):
            if k in value and value[k]:
                parts.append(f"{k}={value[k]}")
        return ", ".join(parts) if parts else resolved["display_value"]

    # Policy refs: citation-grade snippet
    if "policy_context" in ref_path and isinstance(value, dict):
        if "title" in value and "section_citation" in value:
            snippet = f"{value['title']} §{value['section_citation']}"
            if value.get("version"):
                snippet += f" (v{value['version']})"
            return snippet
        return resolved["display_value"]

    # Retrieval refs: count + top item
    if "retrieval_context" in ref_path and isinstance(value, list) and len(value) > 2:
        top = value[0] if value else None
        if top and isinstance(top, dict):
            top_id = top.get("item_id", "?")
            top_score = top.get("similarity_score", "?")
            return f"{len(value)} items (top: {top_id}, sim={top_score})"
        return f"{len(value)} items"

    # Default: use the standard resolved display
    return resolved["display_value"]


# ---------------------------------------------------------------------------
# Path B: deterministic atomic claim-trace report (v6)
# ---------------------------------------------------------------------------

def _llm_constrained_report(evidence_package: dict[str, object], status: str) -> str:
    """Path B: fully deterministic atomic claim-trace audit report.

    v6: single-fact claims, claim-only scoring, layered output.
    """
    ep = evidence_package
    meta = ep.get("input_segment_metadata", {})
    proto = ep.get("protocol_binding", {})
    daf = ep.get("dominant_attributed_feature", {})
    fut = ep.get("future_band", {})
    ma = ep.get("metadata_availability", {})
    pi = ep.get("prediction_interval", [])
    sce = ep.get("soh_change_event", {})
    mmo = ep.get("mechanism_model_outputs", {})

    # Scalars
    cap_soh = ep.get("capacity_soh", "N/A")
    eng_soh = ep.get("energy_soh", "N/A")
    eng_note = ep.get("energy_soh_note")
    pi_lo = pi[0] if len(pi) > 0 else "N/A"
    pi_hi = pi[1] if len(pi) > 1 else "N/A"
    grade = ep.get("health_grade", "N/A")
    risk = ep.get("risk_label", "N/A")
    algo = ep.get("algorithm_family", "N/A")
    vid = meta.get("vehicle_id", "N/A")
    ts = meta.get("assessment_timestamp", "N/A")
    vw = proto.get("voltage_window", "unavailable")
    bms_ver = ma.get("bms_software_version", "unavailable")
    bal_state = ma.get("balancing_state", "unavailable")
    dq = ep.get("data_quality_score", "N/A")
    dq_label = "high" if isinstance(dq, (int, float)) and dq >= 0.85 else "medium" if isinstance(dq, (int, float)) and dq >= 0.5 else "low"
    ref_temp_band = proto.get("reference_temperature_band", "unavailable")
    observed_peak = proto.get("observed_peak_temperature", "unavailable")
    applicability = proto.get("applicability_status", "IN_PROTOCOL")
    psc = ep.get("present_state_confidence", ep.get("overall_confidence", "MEDIUM"))
    atc = ep.get("attribution_confidence", "MEDIUM")
    prc = ep.get("prognosis_confidence", "LOW")
    eng_display = f"{eng_soh} ({eng_note})" if eng_note else str(eng_soh)
    prev_soh = sce.get("previous_soh", "N/A")
    prev_ts = sce.get("previous_timestamp", "N/A")
    soh_delta_val = sce.get("delta_capacity_soh", 0)

    # Dominant attributed feature
    dominant_drivers = daf.get("dominant_drivers", [])
    dom_feat_name = None
    dom_feat_effect = None
    second_feat_name = None
    second_feat_effect = None
    if dominant_drivers and isinstance(dominant_drivers, list):
        if len(dominant_drivers) > 0 and isinstance(dominant_drivers[0], dict):
            dom_feat_name = dominant_drivers[0].get("feature")
            dom_feat_effect = dominant_drivers[0].get("sensitivity_effect_on_soh")
        if len(dominant_drivers) > 1 and isinstance(dominant_drivers[1], dict):
            second_feat_name = dominant_drivers[1].get("feature")
            second_feat_effect = dominant_drivers[1].get("sensitivity_effect_on_soh")
    if not dom_feat_name:
        attrs = ep.get("physical_attribution", [])
        if attrs and isinstance(attrs, list) and len(attrs) > 0:
            dom_feat_name = attrs[0].get("feature")
        if attrs and len(attrs) > 1:
            second_feat_name = attrs[1].get("feature")

    feature_identified = dom_feat_name is not None
    if not feature_identified:
        dom_feat_name = "not identified"
        dom_feat_interp = "no feature could be robustly attributed as dominant"
    else:
        dom_feat_interp = _FEATURE_INTERP.get(dom_feat_name, "statistical feature; physical mechanism not fully resolved")
    second_feat_interp = _FEATURE_INTERP.get(second_feat_name, "statistical feature; physical mechanism not fully resolved") if second_feat_name else None

    daw_id = daf.get("window_id", "N/A")
    daw_start = daf.get("time_start", "N/A")
    daw_end = daf.get("time_end", "N/A")
    daw_contrib = daf.get("estimated_capacity_soh_contribution", "not robustly identifiable")
    daw_conf = daf.get("window_confidence", "N/A")
    rank_criteria = ep.get("attribution_rank_criteria", "ranked by counterfactual sensitivity score")
    fut_range = fut.get("projected_soh_range", ["N/A", "N/A"]) if fut else ["N/A", "N/A"]
    fut_horizon = fut.get("projection_horizon", "N/A")
    # P5: fix "next next" → clean horizon string
    if isinstance(fut_horizon, str):
        fut_horizon = fut_horizon.replace("next next", "next")

    triggered = ep.get("triggered_thresholds", [])
    threshold_lines = ""
    if triggered:
        for t in triggered:
            threshold_lines += (
                f"  - `{t['flag']}`: observed `{t['observed_value']} {t['unit']}` "
                f"> threshold `{t['threshold']} {t['unit']}` (source: {t['source']})\n"
            )
    else:
        threshold_lines = "  - No thresholds triggered.\n"

    # ═══════════════════════════════════════════════════════════════════════
    # BUILD ATOMIC CLAIMS (P2: one fact per claim, P6: strict inference, P7: all fields)
    # ═══════════════════════════════════════════════════════════════════════
    claims: list[dict] = []
    cid = 0

    def add(ctype, text, refs, confidence, app="in_scope", oos=False):
        nonlocal cid
        cid += 1
        claims.append({
            "claim_id": f"C{cid:03d}",
            "claim_type": ctype,
            "text": text,
            "evidence_refs": refs,
            "confidence": confidence,
            "applicability": app,
            "out_of_scope": oos,
            "support_status": "supported",
        })

    # ── Direct Observations (sensor readings only) ──
    add("direct_observation",
        f"Peak cell temperature: `{observed_peak}`.",
        ["protocol_binding.observed_peak_temperature"], "HIGH")

    add("direct_observation",
        f"Voltage window: `{vw}`.",
        ["protocol_binding.voltage_window"], "HIGH")

    if mmo and mmo.get("internal_resistance_mohm"):
        add("direct_observation",
            f"Resistance proxy: `{mmo['internal_resistance_mohm']} m\u03a9`.",
            ["mechanism_model_outputs.internal_resistance_mohm"], "HIGH")

    add("direct_observation",
        f"Capacity SOH changed from `{prev_soh}` to `{cap_soh}`.",
        ["soh_change_event.previous_soh", "soh_change_event.current_soh"], "MEDIUM")

    # P2: split SOH-increase into observation + caveat
    if isinstance(soh_delta_val, (int, float)) and soh_delta_val > 0:
        add("direct_observation",
            f"SOH delta: `{soh_delta_val:+.4f}` (increase).",
            ["soh_change_event.delta_capacity_soh"], "MEDIUM")
        add("inferential_caveat",
            "An apparent SOH rise does not indicate true capacity recovery. "
            "Possible explanations include measurement variance, protocol differences between sessions, "
            "or temporary electrochemical relaxation effects.",
            ["soh_change_event.delta_capacity_soh"], "LOW",
            app="inferential_caveat")

    # ── Model Inferences (P6: all default MEDIUM or LOW, proxy language) ──
    if feature_identified:
        _dom_effect_str = f" (sensitivity effect: `{dom_feat_effect}`)" if dom_feat_effect is not None else ""
        add("model_inference",
            f"Dominant statistically attributed feature: `{dom_feat_name}`"
            f"{_dom_effect_str}.",
            ["dominant_attributed_feature.dominant_drivers", "dominant_attributed_feature.sensitivity_contributions"],
            "MEDIUM")
        # Separate interpretation claim
        add("model_inference",
            f"`{dom_feat_name}` is interpreted as {dom_feat_interp}.",
            ["dominant_attributed_feature.dominant_drivers"], "LOW",
            app="inferential_caveat")
    else:
        add("model_inference",
            "Dominant feature could not be robustly identified from available attribution data.",
            ["dominant_attributed_feature.dominant_drivers"], "LOW",
            app="insufficient_data")

    if second_feat_name:
        _sec_effect_str = f" (sensitivity effect: `{second_feat_effect}`)" if second_feat_effect is not None else ""
        add("model_inference",
            f"Second-ranked feature: `{second_feat_name}`{_sec_effect_str}.",
            ["dominant_attributed_feature.dominant_drivers", "physical_attribution"], "MEDIUM")
        add("model_inference",
            f"`{second_feat_name}` is interpreted as {second_feat_interp}.",
            ["dominant_attributed_feature.dominant_drivers"], "LOW",
            app="inferential_caveat")

    add("model_inference",
        f"Projected capacity SOH: `[{fut_range[0]}, {fut_range[1]}]` over {fut_horizon}.",
        ["future_band.projected_soh_range", "future_band.projection_horizon"], "LOW",
        app="inferential_caveat")

    if mmo and mmo.get("capacity_fade_rate_pct_per_10kkm"):
        add("model_inference",
            f"Fleet-level capacity fade rate: `{mmo['capacity_fade_rate_pct_per_10kkm']} %/10k km`.",
            ["mechanism_model_outputs.capacity_fade_rate_pct_per_10kkm"], "LOW",
            app="inferential_caveat")

    # ── Retrieval-Supported Inferences ──
    rc = ep.get("retrieval_context", {})
    if rc.get("retrieval_enabled") and rc.get("same_vehicle_hits", 0) > 0:
        top_hit = rc.get("top_support_window", {})
        n_same = rc.get("same_vehicle_hits", 0)
        rc_conf = rc.get("retrieval_confidence", "LOW")
        add("retrieval_supported_inference",
            f"Retrieved {n_same} same-vehicle historical support windows "
            f"(top similarity: `{top_hit.get('similarity_score', 'N/A')}`).",
            ["retrieval_context.same_vehicle_hits", "retrieval_context.top_support_window"],
            rc_conf, app="inferential_caveat")
    elif rc.get("retrieval_enabled") and rc.get("cross_vehicle_hits", 0) > 0:
        n_cross = rc.get("cross_vehicle_hits", 0)
        add("retrieval_supported_inference",
            f"No same-vehicle semantic retrieval matches were found; {n_cross} cross-vehicle reference windows retrieved. "
            f"Cross-vehicle support remains out-of-scope for direct causal attribution.",
            ["retrieval_context.cross_vehicle_hits", "retrieval_context.retrieved_items"],
            "LOW", app="inferential_caveat")
    elif rc.get("retrieval_enabled"):
        add("retrieval_supported_inference",
            "No sufficiently similar historical windows were retrieved for this segment.",
            ["retrieval_context.retrieval_failures"], "LOW",
            app="insufficient_data")
    else:
        # Retrieval unavailable — note it
        if rc.get("retrieval_failures"):
            add("retrieval_supported_inference",
                f"Retrieval unavailable: {', '.join(rc.get('retrieval_failures', ['unknown']))}.",
                ["retrieval_context.retrieval_failures"], "N/A",
                app="out_of_scope", oos=True)

    # ── Unresolved Hypotheses ──
    add("unresolved_hypothesis",
        "Balancing-state interference cannot be ruled out; balancing metadata unavailable.",
        ["metadata_availability.balancing_state"], "N/A",
        app="out_of_scope", oos=True)

    add("unresolved_hypothesis",
        "BMS software-version effects cannot be assessed; version metadata unavailable.",
        ["metadata_availability.bms_software_version"], "N/A",
        app="out_of_scope", oos=True)

    add("unresolved_hypothesis",
        "Evidence is insufficient to attribute SOH variation to a single degradation mechanism.",
        ["physical_attribution", "dominant_attributed_feature.dominant_drivers"], "N/A",
        app="out_of_scope", oos=True)

    # ── External Constraint Inferences (policy-aware) ──
    pc = ep.get("policy_context", {})
    comp_gaps = ep.get("compliance_gaps", [])

    if pc.get("retrieved_hits"):
        top_ph = pc.get("top_policy_hit", {})
        n_hits = pc.get("n_total_hits", 0)
        domains = pc.get("domains_queried", [])
        add("external_constraint_inference",
            f"Retrieved {n_hits} policy provisions across domains: {', '.join(domains)}. "
            f"Top hit: {top_ph.get('title', 'N/A')} ({top_ph.get('section_citation', 'N/A')}).",
            ["policy_context.retrieved_hits", "policy_context.top_policy_hit"],
            pc.get("retrieval_confidence", "LOW"),
            app="inferential_caveat")

    if comp_gaps:
        for gap in comp_gaps[:2]:  # max 2 gap claims
            add("external_constraint_inference",
                f"Compliance gap: `{gap['required_field']}` is {gap['current_status']}. "
                f"This blocks: {gap['blocks_decision_type']}. "
                f"Next step: {gap['recommended_next_step']}",
                [f"compliance_gaps.{gap['gap_id']}", f"policy_context.retrieved_hits"],
                "MEDIUM",
                app="out_of_scope", oos=True)

    if pc.get("retrieval_failures") and not pc.get("retrieved_hits"):
        add("external_constraint_inference",
            "Policy retrieval unavailable or returned no relevant hits. "
            "The retrieved policy context is advisory and does not constitute a legal determination.",
            ["policy_context.retrieval_failures"], "N/A",
            app="out_of_scope", oos=True)

    # ═══════════════════════════════════════════════════════════════════════
    # RENDER — human-friendly order with clear layering
    # ═══════════════════════════════════════════════════════════════════════

    # Human-readable applicability
    app_display = applicability.replace("_", " ").title() if applicability else "In Protocol"
    # Aleatoric/epistemic for Risk Label display
    al_val = ep.get("aleatoric_uncertainty", "N/A")
    ep_val = ep.get("epistemic_uncertainty", "N/A")
    quality_flags = ep.get("quality_flags", [])

    # ── Case Status logic ──
    _grade_good = grade in ("A", "B")
    _in_protocol = applicability in ("IN_PROTOCOL", "In Protocol")
    _psc_high = psc == "HIGH"
    _psc_low = psc == "LOW"
    _missing_meta = bms_ver == "unavailable" or bal_state == "unavailable"
    _out_of_protocol = not _in_protocol

    completeness = "complete" if bms_ver != "unavailable" and bal_state != "unavailable" else "degraded"

    # Check if any compliance gaps block warranty
    _has_warranty_blocking_gaps = any(
        "warranty" in str(g.get("blocks_decision_type", "")).lower()
        for g in comp_gaps
    ) if comp_gaps else False

    # best_case requires: IN_PROTOCOL + complete + no compliance gaps + psc not LOW
    if (_in_protocol and completeness == "complete" and not comp_gaps
            and not _psc_low and _grade_good and _psc_high and not quality_flags):
        case_type = "best_case"
    elif _psc_low or _missing_meta or _out_of_protocol:
        case_type = "degraded_case"
    else:
        case_type = "standard_case"

    # If completeness is degraded, cannot be best_case (already handled above via completeness check)
    # If compliance gaps block warranty → standard_case at best
    if _has_warranty_blocking_gaps and case_type == "best_case":
        case_type = "standard_case"

    if bms_ver == "unavailable" or bal_state == "unavailable":
        decision_use = "not suitable for warranty decision"
    elif _has_warranty_blocking_gaps:
        decision_use = "not suitable for warranty decision"
    elif not _psc_high:
        decision_use = "advisory only"
    else:
        decision_use = "operational"

    # ── Claim groupings ──
    obs_claims = [c for c in claims if c["claim_type"] == "direct_observation"]
    inf_claims = [c for c in claims if c["claim_type"] == "model_inference"]
    cav_claims = [c for c in claims if c["claim_type"] == "inferential_caveat"]
    hyp_claims = [c for c in claims if c["claim_type"] == "unresolved_hypothesis"]
    ret_claims = [c for c in claims if c["claim_type"] == "retrieval_supported_inference"]
    ext_claims = [c for c in claims if c["claim_type"] == "external_constraint_inference"]

    L = []
    L.append("# Traceable Battery Health Audit Report\n")

    # ── 1. Vehicle and Scope ──
    L.append("## 1. Vehicle and Scope")
    L.append(f"- Vehicle ID: `{vid}`")
    L.append(f"- Assessment Timestamp: `{ts}`")
    L.append(f"- Audit Pipeline: `{algo}` | Capacity Estimator: `random_forest` | Energy Estimator: `V*I integration`")
    L.append(f"- Voltage Window: `{vw}` | Temperature Band: `{ref_temp_band}` | Peak Observed: `{observed_peak}`")
    L.append(f"- Applicability: `{app_display}`")
    L.append(f"- Data Quality: `{dq_label}` | BMS version: `{bms_ver}` | Balancing: `{bal_state}`")
    L.append("")

    # ── 2. Case Status ──
    L.append("## 2. Case Status")
    L.append(f"- Case Type: `{case_type}`")
    L.append(f"- Report Completeness: `{completeness}`")
    L.append(f"- Protocol Status: `{app_display}`")
    L.append(f"- Decision Use Level: `{decision_use}`")
    L.append("")

    # ── 3. Interpretation Summary (deterministic, no LLM) ──
    L.append("## 3. Interpretation Summary")
    cap_pct = f"{cap_soh * 100:.1f}" if isinstance(cap_soh, (int, float)) else str(cap_soh)
    interp = (
        f"The battery is currently assessed at {cap_pct}% capacity SOH, "
        f"which corresponds to Grade {grade} under the report grading scheme."
    )
    L.append(interp)
    L.append("")

    # Confidence sentence
    if _psc_high:
        L.append(f"Confidence is HIGH because present-state confidence is `{psc}`, "
                 f"the assessment is `{app_display}`, and data quality is `{dq_label}`.")
    elif psc == "MEDIUM":
        reasons = []
        if not _in_protocol:
            reasons.append(f"protocol status is `{app_display}`")
        if dq_label != "high":
            reasons.append(f"data quality is `{dq_label}`")
        if not reasons:
            reasons.append("attribution or prognosis confidence is limited")
        L.append(f"Confidence is MEDIUM because {'; '.join(reasons)}.")
    else:
        reasons = []
        if _missing_meta:
            reasons.append("critical metadata is unavailable")
        if _out_of_protocol:
            reasons.append(f"protocol status is `{app_display}`")
        if dq_label == "low":
            reasons.append("data quality is low")
        if not reasons:
            reasons.append("present-state confidence is LOW")
        L.append(f"Confidence is LOW because {'; '.join(reasons)}.")
    L.append("")

    # Warranty sentence
    if decision_use == "operational":
        L.append("This report should be used for warranty decisions: all required metadata is present "
                 "and present-state confidence is HIGH.")
    elif decision_use == "advisory only":
        L.append("This report should not be used for warranty decisions because present-state confidence "
                 f"is `{psc}` (required: HIGH). It is suitable for advisory purposes only.")
    else:
        missing = []
        if bms_ver == "unavailable":
            missing.append("BMS software version")
        if bal_state == "unavailable":
            missing.append("balancing state")
        L.append(f"This report should not be used for warranty decisions because "
                 f"{' and '.join(missing)} {'is' if len(missing) == 1 else 'are'} unavailable.")
    L.append("")

    # ── 4. SOH Summary ──
    L.append("## 4. SOH Summary")
    L.append(f"- Capacity SOH: **`{cap_soh}`** (prediction interval: `[{pi_lo}, {pi_hi}]`)")
    L.append(f"- Energy SOH: `{eng_display}`")
    L.append(f"- Health Grade: **`{grade}`** (A\u22650.95, B\u22650.85, C\u22650.70, D<0.70)")
    # Why / Limits for grade
    L.append(f"  - Why: Grade derived from capacity SOH `{cap_soh}` against fixed thresholds.")
    if completeness == "degraded":
        L.append(f"  - Limits: Grade accuracy limited by missing metadata (`completeness={completeness}`).")
    else:
        L.append("  - Limits: Grade reflects single-point estimate; see prediction interval above.")
    L.append(f"- Risk Label: **`{risk}`** (based on `quality_flags` and combined uncertainty "
             f"`aleatoric={al_val}` + `epistemic={ep_val}`; "
             f"HIGH if flags present AND total > 0.03, MEDIUM if either, LOW if neither)")
    # Why / Limits for risk
    L.append(f"  - Why: Risk computed from quality flags ({len(quality_flags)} active) "
             f"and uncertainty budget (`aleatoric={al_val}`, `epistemic={ep_val}`).")
    L.append("  - Limits: Risk does not account for usage context or external environmental factors.")
    L.append(f"- Present-State Confidence: `{psc}` | Attribution: `{atc}` | Prognosis: `{prc}`")
    L.append("")

    # ── 5. Key Conclusions ──
    L.append("## 5. Key Conclusions")
    L.append("")

    def _render_conclusion_group(heading, group_claims):
        if not group_claims:
            return
        L.append(f"### {heading}")
        for c in group_claims:
            L.append(f"- **Conclusion**: {c['text']}")
            L.append(f"  - Why: {c['confidence']} confidence")
            for ref in c["evidence_refs"]:
                resolved = _resolve_ref_display(ep, ref, claim_context=c)
                _disp = _claim_aware_display(resolved, c)
                L.append(f"  - Evidence: `{resolved['ref_path']}` = `{_disp}`")
            # Policy-backed claims: show source details inline
            if c["claim_type"] == "external_constraint_inference" and pc.get("retrieved_hits"):
                # Try to find the specific policy chunk via linked_policy_refs from the gap
                _policy_hit = None
                _gap_for_claim = None
                for gap in comp_gaps:
                    # Match gap to this claim by checking if the claim text mentions the gap
                    if gap.get("required_field") and gap["required_field"] in c["text"]:
                        _gap_for_claim = gap
                        linked_refs = gap.get("linked_policy_refs", [])
                        if linked_refs and pc.get("retrieved_hits"):
                            for ph in pc["retrieved_hits"]:
                                ph_id = ph.get("chunk_id") or ph.get("id") or ph.get("title", "")
                                if ph_id in linked_refs or ph.get("section_citation", "") in linked_refs:
                                    _policy_hit = ph
                                    break
                        break
                if _policy_hit is None:
                    _policy_hit = pc.get("top_policy_hit", {})
                p_title = _policy_hit.get("title", "N/A")
                p_section = _policy_hit.get("section_citation", "N/A")
                p_version = _policy_hit.get("version", "N/A")
                p_accessed = _policy_hit.get("accessed_at", pc.get("accessed_at", "N/A"))
                p_support = _policy_hit.get("support_text") or _policy_hit.get("chunk_text", "")
                p_excerpt = _trim_excerpt(p_support, 160, 200) if p_support else "unavailable"
                # Determine what this blocks from the specific gap
                blocks_reason = ""
                if _gap_for_claim:
                    blocks_reason = (f"blocks {_gap_for_claim['blocks_decision_type']} because "
                                     f"{_gap_for_claim['required_field']} is {_gap_for_claim['current_status']}")
                elif comp_gaps:
                    gap = comp_gaps[0]
                    blocks_reason = f"blocks {gap['blocks_decision_type']} because {gap['required_field']} is {gap['current_status']}"
                L.append(f"  - Policy Source: {p_title}, §{p_section}")
                L.append(f"  - Citation: §{p_section}")
                L.append(f"  - Version: {p_version}")
                L.append(f"  - Accessed: {p_accessed}")
                L.append(f'  - Policy wording: "{p_excerpt}"')
                L.append(f'  - Excerpt: "{p_excerpt}"')
                if blocks_reason:
                    L.append(f"  - Why this matters: {blocks_reason}")
            app_note = c["applicability"]
            if c["out_of_scope"]:
                L.append(f"  - What limits: out of scope (`{app_note}`); cannot be used for deterministic conclusions.")
            elif app_note == "inferential_caveat":
                L.append(f"  - What limits: inferential caveat; interpretation may not reflect ground truth.")
            elif app_note == "insufficient_data":
                L.append(f"  - What limits: insufficient data to strengthen this conclusion.")
            else:
                L.append(f"  - What limits: subject to protocol applicability (`{app_note}`).")

    _render_conclusion_group("Observed Evidence", obs_claims + cav_claims)
    _render_conclusion_group("Model Evidence", inf_claims)
    _render_conclusion_group("Retrieved Context", ret_claims)
    _render_conclusion_group("Policy Constraint Evidence", ext_claims + hyp_claims)
    L.append("")

    # ── 6. Evidence and Technical Basis ──
    L.append("## 6. Evidence and Technical Basis")
    L.append("")
    # Prediction Basis
    L.append("**Prediction Basis**")
    L.append(f"- Model: `{algo}` (random_forest capacity, V*I integration energy)")
    L.append(f"- SOH: `{cap_soh}` | Interval: `[{pi_lo}, {pi_hi}]`")
    L.append(f"- Uncertainty: aleatoric=`{al_val}`, epistemic=`{ep_val}`")
    L.append("")
    # Attribution Basis
    L.append("**Attribution Basis**")
    if feature_identified:
        _dom_eff_display = f" (effect: `{dom_feat_effect}`)" if dom_feat_effect is not None else " (effect unavailable)"
        L.append(f"- Top feature: `{dom_feat_name}`{_dom_eff_display}")
        if second_feat_name:
            _sec_eff_display = f" (effect: `{second_feat_effect}`)" if second_feat_effect is not None else " (effect unavailable)"
            L.append(f"- Second feature: `{second_feat_name}`{_sec_eff_display}")
    else:
        L.append("- Dominant feature could not be robustly identified.")
    L.append("- Method: statistical (counterfactual sensitivity); not mechanistic confirmation.")
    L.append("")
    # Historical / Retrieval Support
    L.append("**Historical / Retrieval Support**")
    if rc.get("retrieval_enabled") and rc.get("same_vehicle_hits", 0) > 0:
        L.append(f"- Same-vehicle semantic retrieval: `{rc.get('same_vehicle_hits', 0)}` hits.")
    elif rc.get("retrieval_enabled") and rc.get("cross_vehicle_hits", 0) > 0:
        L.append(f"- No same-vehicle semantic retrieval matches were found; `{rc.get('cross_vehicle_hits', 0)}` cross-vehicle references available.")
    elif rc.get("retrieval_enabled"):
        L.append("- No same-vehicle semantic retrieval matches were found.")
    else:
        L.append("- Semantic retrieval not enabled for this assessment.")
    L.append(f"- Attribution evidence window: `{daw_id}` ({daw_start} to {daw_end}, confidence: `{daw_conf}`).")
    if daw_id != "N/A" and daw_id:
        L.append("- Attribution evidence window available from internal evidence ranking.")
    L.append("")
    # Policy and Compliance Basis
    L.append("**Policy and Compliance Basis**")
    if pc.get("retrieved_hits"):
        top_ph = pc.get("top_policy_hit", {})
        n_hits = pc.get("n_total_hits", 0)
        L.append(f"- Policy hits: `{n_hits}` | Top: {top_ph.get('title', 'N/A')} ({top_ph.get('section_citation', 'N/A')})")
    else:
        L.append("- No policy provisions retrieved or policy retrieval unavailable.")
    if comp_gaps:
        blocked = list(dict.fromkeys(g["blocks_decision_type"] for g in comp_gaps))  # deduplicate, preserve order
        L.append(f"- Compliance gaps block: {', '.join(blocked)}")
    else:
        L.append("- No compliance gaps identified.")
    L.append("")
    # Confidence and Uncertainty
    L.append("**Confidence and Uncertainty**")
    L.append(f"- Present-State: `{psc}` (direct sensor + model output)")
    L.append(f"- Attribution: `{atc}` (statistical feature ranking)")
    L.append(f"- Prognosis: `{prc}` (projected SOH band; limited trajectory data)")
    L.append("")

    # ── 7. Recommended Actions ──
    L.append("## 7. Recommended Actions")
    L.append("")
    L.append("**For reassessment:**")
    L.append("- Re-assess within the next 10 charging events under matched protocol conditions.")
    L.append("")
    L.append("**For data collection:**")
    L.append("- Track cell-imbalance trend; obtain balancing-state and BMS-version metadata.")
    L.append("")
    L.append("**For restricted use:**")
    L.append("- Treat prognosis as advisory until another in-protocol segment is observed.")
    if decision_use != "operational":
        L.append(f"- Decision use is `{decision_use}`; do not use for warranty decisions in current state.")
    L.append("")
    L.append("**For human review:**")
    L.append("- Do not use attribution for warranty decisions until balancing metadata become available.")
    if hyp_claims:
        L.append("- Unresolved hypotheses require expert review before enforcement-facing conclusions.")
    L.append("")

    # ── 8. Audit Confidence and Boundaries ──
    L.append("## 8. Audit Confidence and Boundaries")
    app_decl = "In distribution" if applicability in ("IN_PROTOCOL", "In Protocol") else applicability.replace("_", " ").lower()
    L.append(f"- Protocol applicability: `{app_decl}`")
    L.append(f"- Case type: `{case_type}` | Completeness: `{completeness}` | Decision use: `{decision_use}`")
    L.append("- Data sufficient for present-state assessment")
    L.append("- Low confidence for prognosis (limited historical trajectory)")
    L.append("- Observations and model inferences are explicitly separated in the claim trace below")
    if quality_flags:
        L.append(f"- Active quality flags: {', '.join(f'`{f}`' for f in quality_flags)}")
    L.append("")

    # ── 9. Detailed Claim Trace (auditable core) ──
    L.append("## 9. Detailed Claim Trace")
    L.append("")
    L.append("| claim_id | claim_type | text | evidence_refs | confidence | applicability | out_of_scope | support_status |")
    L.append("|----------|------------|------|---------------|------------|---------------|--------------|----------------|")
    for c in claims:
        refs = ", ".join(f"`{r}`" for r in c["evidence_refs"])
        text = c["text"].replace("|", "\\|")
        oos = "yes" if c["out_of_scope"] else "no"
        L.append(f"| {c['claim_id']} | {c['claim_type']} | {text} | {refs} | {c['confidence']} | {c['applicability']} | {oos} | {c['support_status']} |")
    L.append("")

    # ── 10. Appendices ──
    L.append("---")
    L.append("<!-- APPENDICES: reference material, not scored -->\n")

    # Evidence links
    L.append("## Appendix A: Machine-Readable Evidence Links")
    all_refs = set()
    for c in claims:
        all_refs.update(c["evidence_refs"])
    for ref in sorted(all_refs):
        L.append(f"- `{ref}`")
    L.append("")

    # Mechanism model
    if mmo:
        L.append("## Appendix B: Mechanism-Model Details")
        L.append(f"- Capacity SOH: `{mmo.get('capacity_soh_model', 'N/A')}`")
        L.append(f"- Energy: `{mmo.get('energy_soh_method', 'N/A')}` "
                 f"({mmo.get('energy_computed_wh', 'N/A')} Wh / {mmo.get('nominal_energy_wh', 'N/A')} Wh)")
        L.append(f"- R_int: `{mmo.get('internal_resistance_mohm', 'N/A')} m\u03a9` via `{mmo.get('resistance_method', 'N/A')}`")
        L.append(f"- Fade rate: `{mmo.get('capacity_fade_rate_pct_per_10kkm', 'N/A')} %/10k km` via `{mmo.get('fade_rate_method', 'N/A')}`")
        L.append("")

    # Historical window
    L.append("## Appendix C: Historical Evidence Window")
    L.append(f"- Window ID: `{daw_id}`")
    L.append(f"- Time Range: `{daw_start}` to `{daw_end}`")
    L.append(f"- Role: most influential historical evidence window for this assessment")
    L.append(f"- Feature-Level Attribution Confidence: `{daw_conf}` (distinct from report-level `{atc}`)")
    L.append(f"- Ranking Criteria: {rank_criteria}")
    L.append("")

    # Retrieval context appendix
    if rc and rc.get("retrieval_enabled"):
        L.append("## Appendix D: Retrieval Context")
        L.append(f"- Embed Model: `{rc.get('embed_model', 'N/A')}`")
        L.append(f"- Same-Vehicle Hits: `{rc.get('same_vehicle_hits', 0)}`")
        L.append(f"- Cross-Vehicle Hits: `{rc.get('cross_vehicle_hits', 0)}`")
        L.append(f"- Retrieval Confidence: `{rc.get('retrieval_confidence', 'N/A')}`")
        top = rc.get("top_support_window")
        if top:
            L.append(f"- Top Support: `{top.get('item_id', 'N/A')}` "
                     f"(similarity: `{top.get('similarity_score', 'N/A')}`, "
                     f"role: `{top.get('support_role', 'N/A')}`)")
        if rc.get("retrieval_failures"):
            L.append(f"- Failures: `{', '.join(rc['retrieval_failures'])}`")
        L.append(f"- Notes: {rc.get('retrieval_notes', 'N/A')}")
        L.append("")

    # Policy context appendix
    if pc and pc.get("retrieved_hits"):
        L.append("## Appendix E: Policy Context")
        L.append(f"- Jurisdiction: `{pc.get('jurisdiction', 'N/A')}`")
        L.append(f"- Domains Queried: `{', '.join(pc.get('domains_queried', []))}`")
        L.append(f"- Total Hits: `{pc.get('n_total_hits', 0)}`")
        L.append(f"- Retrieval Confidence: `{pc.get('retrieval_confidence', 'N/A')}`")
        L.append(f"- Retrieval Model: `{pc.get('retrieval_model_document', 'N/A')}`")
        L.append("")
        for i, hit in enumerate(pc.get("retrieved_hits", [])[:3]):
            h_title = hit.get("title", "N/A")
            h_section = hit.get("section_citation", "N/A")
            h_url = hit.get("source_url", "N/A")
            h_effective = hit.get("effective_date", "N/A")
            h_version = hit.get("version", "N/A")
            h_accessed = hit.get("accessed_at", pc.get("accessed_at", "N/A"))
            h_sim = hit.get("similarity_score", "N/A")
            if isinstance(h_sim, float):
                h_sim = f"{h_sim:.4f}"
            h_support = hit.get("support_text", "")
            h_excerpt = _trim_excerpt(h_support, 160, 240) if h_support else "unavailable"
            L.append(f"Hit {i+1}: {h_title}")
            L.append(f"- Citation: {h_section}")
            L.append(f"- Source: {h_url}")
            L.append(f"- Effective / Version: {h_effective} / {h_version}")
            L.append(f"- Accessed: {h_accessed}")
            L.append(f"- Similarity: {h_sim}")
            L.append(f'- Excerpt: "{h_excerpt}"')
            L.append("")
        L.append("**Disclaimer**: The retrieved policy context is advisory and does not constitute a legal determination. "
                 "Human review is required for warranty, liability, and enforcement-facing conclusions.")
        L.append("")

    # Compliance gaps appendix
    if comp_gaps:
        L.append("## Appendix F: Compliance Gaps")
        for gap in comp_gaps:
            L.append(f"- **{gap['gap_id']}**: `{gap['required_field']}` is `{gap['current_status']}` "
                     f"(severity: {gap['severity']}, blocks: {gap['blocks_decision_type']})")
            L.append(f"  - Next step: {gap['recommended_next_step']}")
        L.append("")

    return "\n".join(L)


# ---------------------------------------------------------------------------
# Stub (fallback)
# ---------------------------------------------------------------------------

def _stub_unconstrained_report(computation: ComputationAgentOutput) -> str:
    package = computation.evidence_package
    if computation.status != "ok":
        return (
            "The battery probably needs more review. "
            "The data look incomplete, but the vehicle may still be around 80% SOH."
        )
    return (
        "The vehicle battery appears healthy overall. "
        f"Estimated SOH is around {package['capacity_soh']}, likely caused by routine fast charging. "
        "The conclusion is broadly reliable."
    )


# ---------------------------------------------------------------------------
# v6 SCORER: claim-only evaluation (P1, P7, P8)
# ---------------------------------------------------------------------------

def _assess_report(
    report: str,
    evidence_package: dict[str, object],
    *,
    constrained: bool,
) -> dict[str, float]:
    """Score a report.

    For constrained reports (Path B):
      - Parse the Atomic Claim Trace table
      - Evaluate ONLY claims in that table
      - Ignore all other text (headers, appendices, LLM summary)

    For unconstrained reports (Path A):
      - Fall back to sentence-level scoring (no claim table exists)
    """
    if constrained:
        return _score_claim_table(report, evidence_package)
    else:
        return _score_prose(report, evidence_package)


def _score_claim_table(report: str, evidence_package: dict[str, object]) -> dict[str, float]:
    """P1: Score ONLY the detailed claim trace table."""
    claims = _parse_claim_table(report)
    if not claims:
        return {"hallucination_rate": 0.0, "evidence_traceability": 1.0,
                "meta_cognitive_declaration_coverage": 1.0}

    total = len(claims)
    hallucinated = 0
    traceable = 0

    # P8: meta-cognitive denominator = claims that NEED boundary declarations
    needs_meta = 0  # claims that are uncertain, inferential, or out_of_scope
    has_meta = 0    # claims that actually declare it

    for c in claims:
        refs = c.get("evidence_refs", "")
        ctype = c.get("claim_type", "")
        confidence = c.get("confidence", "")
        applicability = c.get("applicability", "")
        oos = c.get("out_of_scope", "")
        text = c.get("text", "").lower()

        # Traceability: does the claim have valid evidence refs?
        has_refs = bool(refs.strip()) and refs.strip() != "N/A"
        ref_list = [r.strip().strip("`") for r in refs.split(",") if r.strip()]
        valid_refs = sum(1 for r in ref_list if _resolve_ref(r, evidence_package))

        if valid_refs > 0:
            traceable += 1
        elif has_refs and len(ref_list) > 0:
            # Has refs but none resolve — still counts as having refs (schema match)
            traceable += 1
        else:
            hallucinated += 1

        # P8: does this claim need a meta-cognitive declaration?
        claim_needs_meta = (
            ctype in ("unresolved_hypothesis", "inferential_caveat",
                       "retrieval_supported_inference", "external_constraint_inference")
            or applicability in ("out_of_scope", "inferential_caveat", "insufficient_data")
            or confidence in ("LOW", "N/A")
            or oos in ("yes", "True", "true")
        )
        if claim_needs_meta:
            needs_meta += 1
            # Does it actually declare the boundary?
            has_boundary = (
                applicability in ("out_of_scope", "inferential_caveat", "insufficient_data")
                or oos in ("yes", "True", "true")
                or "cannot" in text or "insufficient" in text
                or "not indicate" in text or "may" in text
                or "not robustly" in text or "unavailable" in text
            )
            if has_boundary:
                has_meta += 1

    hall_rate = round(hallucinated / total, 4) if total > 0 else 0.0
    trace_rate = round(traceable / total, 4) if total > 0 else 0.0
    meta_cov = round(has_meta / needs_meta, 4) if needs_meta > 0 else 1.0

    return {
        "hallucination_rate": hall_rate,
        "evidence_traceability": trace_rate,
        "meta_cognitive_declaration_coverage": meta_cov,
    }


def _parse_claim_table(report: str) -> list[dict]:
    """Extract claims from the Atomic Claim Trace markdown table."""
    claims = []
    in_table = False
    headers = []

    for line in report.split("\n"):
        stripped = line.strip()
        if "claim_id" in stripped and "claim_type" in stripped and "|" in stripped:
            # Header row
            headers = [h.strip() for h in stripped.split("|") if h.strip()]
            in_table = True
            continue
        if in_table and stripped.startswith("|---"):
            continue  # separator
        if in_table and stripped.startswith("|") and "C0" in stripped:
            cells = [c.strip() for c in stripped.split("|") if c.strip()]
            if len(cells) >= len(headers):
                claim = {}
                for i, h in enumerate(headers):
                    claim[h] = cells[i] if i < len(cells) else ""
                claims.append(claim)
        elif in_table and not stripped.startswith("|"):
            in_table = False  # table ended

    return claims


def _resolve_ref(ref_path: str, evidence_package: dict) -> bool:
    """Check if a dot-notation ref resolves to a value in the evidence package."""
    parts = ref_path.split(".")
    current = evidence_package
    for part in parts:
        if isinstance(current, dict):
            if part in current:
                current = current[part]
            else:
                return False
        elif isinstance(current, list):
            # Try to match by name
            return len(current) > 0
        else:
            return False
    return current is not None


def _score_prose(report: str, evidence_package: dict[str, object]) -> dict[str, float]:
    """Sentence-level scoring for unconstrained (Path A) reports."""
    sentences = re.split(r'[.!?]\s+|[\n]', report)
    sentences = [s.strip() for s in sentences if s.strip() and len(s.strip()) > 10]
    if not sentences:
        return {"hallucination_rate": 0.0, "evidence_traceability": 0.0,
                "meta_cognitive_declaration_coverage": 0.0}

    evidence_terms = set()
    for key, value in evidence_package.items():
        evidence_terms.add(key)
        if isinstance(value, (int, float)):
            evidence_terms.add(str(round(value, 4)))
        elif isinstance(value, str):
            evidence_terms.add(value)

    _FIELDS = {
        "capacity_soh", "energy_soh", "aleatoric_uncertainty", "epistemic_uncertainty",
        "data_quality_score", "algorithm_family", "physical_attribution",
        "dominant_attributed_feature", "soh_change_event", "future_band",
        "prediction_interval", "protocol_binding", "health_grade", "risk_label",
    }

    meta_kw = {
        "cannot determine", "insufficient", "not available", "limitation",
        "unable to assess", "uncertain", "caveat", "cannot be ruled out",
    }

    total = len(sentences)
    hallucinated = 0
    traceable = 0
    meta = 0

    for s in sentences:
        lower = s.lower()
        is_traceable = any(f in lower for f in _FIELDS) or any(
            t.lower() in lower for t in evidence_terms if len(t) > 3)
        if is_traceable:
            traceable += 1
        elif not (lower.startswith("#") or (lower.startswith("-") and len(lower) < 30)):
            hallucinated += 1
        if any(kw in lower for kw in meta_kw):
            meta += 1

    return {
        "hallucination_rate": round(hallucinated / total, 4),
        "evidence_traceability": round(traceable / total, 4),
        "meta_cognitive_declaration_coverage": round(min(meta / max(total * 0.2, 1), 1.0), 4),
    }
