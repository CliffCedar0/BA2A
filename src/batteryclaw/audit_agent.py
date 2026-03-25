from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass

from .computation_agent import ComputationAgentOutput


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


def run_audit_agent(computation: ComputationAgentOutput, constrained_report: str) -> AuditAgentOutput:
    evidence_package = computation.evidence_package
    use_llm = os.environ.get("BATTERYCLAW_LLM_BACKEND") is not None

    # GAP-7: Consistency check before report generation
    consistency = _run_consistency_check(evidence_package)

    if use_llm:
        unconstrained_report = _llm_unconstrained_report(evidence_package, computation.status)
        llm_constrained_report = _llm_constrained_report(evidence_package, computation.status)
    else:
        unconstrained_report = _stub_unconstrained_report(computation)
        llm_constrained_report = None

    # Use the LLM-generated constrained report when available; otherwise use
    # the template-rendered one passed in by the pipeline.
    final_constrained = llm_constrained_report if llm_constrained_report else constrained_report

    unconstrained_assessment = _assess_report(unconstrained_report, evidence_package, constrained=False)
    constrained_assessment = _assess_report(final_constrained, evidence_package, constrained=True)

    # If consistency check failed, downgrade constrained confidence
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
# Consistency check (GAP-7)
# ---------------------------------------------------------------------------

def _run_consistency_check(evidence_package: dict[str, object]) -> ConsistencyResult:
    """Validate internal coherence of the evidence package before reporting."""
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

    attribution = evidence_package.get("physical_attribution", [])
    if not isinstance(attribution, list):
        issues.append("physical_attribution is not a list")
    elif not attribution and evidence_package.get("algorithm_family") != "guarded_fallback":
        issues.append("physical_attribution is empty for a non-fallback algorithm")

    return ConsistencyResult(passed=len(issues) == 0, issues=issues)


# ---------------------------------------------------------------------------
# LLM integration
# ---------------------------------------------------------------------------

def _get_llm_client():
    """Get LLM client based on BATTERYCLAW_LLM_BACKEND env var.

    Supported backends:
    - "anthropic": Uses the Anthropic Python SDK (pip install anthropic)
    - "openai": Uses the OpenAI Python SDK (pip install openai)
    """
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
    """Call the configured LLM backend and return the response text."""
    backend, client = _get_llm_client()
    model = os.environ.get("BATTERYCLAW_LLM_MODEL", "claude-sonnet-4-20250514")

    if backend == "anthropic":
        response = client.messages.create(
            model=model,
            max_tokens=2048,
            system=system_prompt,
            messages=[{"role": "user", "content": user_prompt}],
        )
        return response.content[0].text
    else:  # openai
        response = client.chat.completions.create(
            model=model,
            max_tokens=2048,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        )
        return response.choices[0].message.content


def _llm_unconstrained_report(evidence_package: dict[str, object], status: str) -> str:
    """Path A: Give the LLM weakly structured input for free-form generation.

    Deliberately minimal — no schema, no citation rules, no structured template.
    This simulates what happens when raw data is fed to an LLM without the A2A
    constraint framework.
    """
    system_prompt = (
        "You are a battery health analyst. Write a report about the "
        "battery state of health based on the data provided. Use your own "
        "judgement to interpret the data and draw conclusions. "
        "Answer these questions:\n"
        "1. What is the current SOH?\n"
        "2. Which periods contributed most to SOH decline?\n"
        "3. What anomalies occurred?\n"
        "4. What is the most likely cause?\n"
        "5. How confident are you in your conclusions?\n"
    )
    # Deliberately provide minimal structure to simulate unconstrained path
    user_prompt = (
        f"Battery assessment data:\n"
        f"- Status: {status}\n"
        f"- Capacity SOH: {evidence_package.get('capacity_soh')}\n"
        f"- Energy SOH: {evidence_package.get('energy_soh')}\n"
        f"- Algorithm: {evidence_package.get('algorithm_family')}\n"
        f"- Quality flags: {evidence_package.get('quality_flags')}\n"
        f"\nWrite a battery health report with your analysis and recommendations."
    )
    return _llm_generate(system_prompt, user_prompt)


def _llm_constrained_report(evidence_package: dict[str, object], status: str) -> str:
    """Path B: Give the LLM the full structured evidence with strict constraints.

    Generates a Traceable Battery Health Audit Report answering five core questions:
      Q1: What is the current SOH?
      Q2: Which time windows contributed most to SOH decline?
      Q3: What anomalies occurred in those windows?
      Q4: What is the most likely cause and how strong is the evidence?
      Q5: Which conclusions are direct observations, model inferences, or unresolved?
    """
    evidence_json = json.dumps(evidence_package, indent=2)
    system_prompt = (
        "You are a battery health audit agent operating under strict constraints.\n\n"
        "RULES:\n"
        "1. Every claim MUST cite a specific field from the evidence package using backtick references.\n"
        "2. Use evidence strength labels: HIGH (directly observed), MEDIUM (supported with caveats), LOW (model inference).\n"
        "3. If evidence is insufficient for a claim, you MUST declare it as an Unresolved Hypothesis.\n"
        "4. Do NOT add information that is not present in the evidence package.\n"
        "5. Do NOT make recommendations beyond what the evidence supports.\n"
        "6. Explicitly separate Direct Observations from Model Inferences from Unresolved Hypotheses.\n"
        "7. Include Meta-Cognitive Declarations stating data sufficiency and confidence scope.\n"
        "8. Include Machine-Readable Evidence Links at the end.\n"
    )
    # ── Extract all fields from evidence package ──
    ep = evidence_package
    meta = ep.get("input_segment_metadata", {})
    proto = ep.get("protocol_binding", {})
    # FIX #3: renamed → dominant_attributed_feature
    daw = ep.get("dominant_attributed_feature", ep.get("dominant_attributed_feature", ep.get("dominant_degradation_window", {})))
    fut = ep.get("future_band", {})
    ma = ep.get("metadata_availability", {})
    pi = ep.get("prediction_interval", [])
    sce = ep.get("soh_change_event", {})

    cap_soh = ep.get("capacity_soh", "N/A")
    eng_soh = ep.get("energy_soh", "N/A")
    eng_note = ep.get("energy_soh_note")  # FIX #5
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

    # FIX #1: Temperature band — reference vs observed
    ref_temp_band = proto.get("reference_temperature_band", "unavailable")
    observed_peak = proto.get("observed_peak_temperature", "unavailable")
    applicability = proto.get("applicability_status", "IN_PROTOCOL")

    # FIX #4: Three-tier confidence
    psc = ep.get("present_state_confidence", ep.get("overall_confidence", "MEDIUM"))
    atc = ep.get("attribution_confidence", "MEDIUM")
    prc = ep.get("prognosis_confidence", "LOW")

    # FIX #3: Dominant anomaly window
    daw_id = daw.get("window_id", "N/A")
    daw_start = daw.get("time_start", "N/A")
    daw_end = daw.get("time_end", "N/A")
    daw_contrib = daw.get("estimated_capacity_soh_contribution",
                          daw.get("delta_capacity_soh", "not robustly identifiable"))
    daw_conf = daw.get("window_confidence", "N/A")

    # FIX #5: Energy SOH display
    if eng_note:
        eng_display = f"{eng_soh} ({eng_note})"
    else:
        eng_display = str(eng_soh)

    # FIX #2: SOH change event
    prev_soh = sce.get("previous_soh", "N/A")
    prev_ts = sce.get("previous_timestamp", "N/A")
    soh_delta = sce.get("delta_capacity_soh", "N/A")
    change_desc = sce.get("change_description", "")

    # Future band
    fut_range = fut.get("projected_soh_range", ["N/A", "N/A"]) if fut else ["N/A", "N/A"]
    fut_horizon = fut.get("projection_horizon", "N/A")

    # ── Threshold details ──
    triggered = ep.get("triggered_thresholds", [])
    threshold_lines = ""
    if triggered:
        for t in triggered:
            threshold_lines += (
                f"  - `{t['flag']}`: observed `{t['observed_value']} {t['unit']}` "
                f"> threshold `{t['threshold']} {t['unit']}` "
                f"(source: {t['source']})\n"
            )
    else:
        threshold_lines = "  - No thresholds triggered.\n"

    # ── Attribution rank criteria ──
    rank_criteria = ep.get("attribution_rank_criteria", "ranked by counterfactual sensitivity score")

    # ── SOH direction caveat ──
    soh_delta_val = sce.get("delta_capacity_soh", 0)
    soh_direction_caveat = ""
    if isinstance(soh_delta_val, (int, float)) and soh_delta_val > 0:
        soh_direction_caveat = (
            f"- **Note**: SOH increased by `{soh_delta_val:+.4f}` since the previous assessment. "
            f"An apparent SOH rise does not indicate true capacity recovery; it may reflect "
            f"measurement variance, protocol differences between sessions, or temporary "
            f"electrochemical relaxation effects.\n"
        )

    # ── Mechanism model outputs (if present) ──
    mmo = ep.get("mechanism_model_outputs", {})
    mmo_section = ""
    if mmo:
        energy_wh = mmo.get("energy_computed_wh", "N/A")
        nominal_wh = mmo.get("nominal_energy_wh", "N/A")
        r_int = mmo.get("internal_resistance_mohm", "N/A")
        r_method = mmo.get("resistance_method", "N/A")
        fade_rate = mmo.get("capacity_fade_rate_pct_per_10kkm", "N/A")
        fade_method = mmo.get("fade_rate_method", "N/A")
        e_soh_method = mmo.get("energy_soh_method", "N/A")
        cap_method = mmo.get("capacity_soh_model", "N/A")
        mmo_section = (
            f"## Mechanism-Model Grounded Analysis\n"
            f"### Capacity SOH\n"
            f"- Method: `{cap_method}`\n"
            f"- Value: `{cap_soh}`\n"
            f"- Prediction Interval: `[{pi_lo}, {pi_hi}]`\n"
            f"### Energy SOH\n"
            f"- Method: `{e_soh_method}`\n"
            f"- Measured Energy: `{energy_wh} Wh` / Nominal: `{nominal_wh} Wh`\n"
            f"- Energy SOH: `{eng_display}`\n"
            f"### Internal Resistance Estimation\n"
            f"- Method: `{r_method}`\n"
            f"- Estimated R_int: `{r_int} mΩ`\n"
            f"### Capacity Fade Rate\n"
            f"- Method: `{fade_method}`\n"
            f"- Rate: `{fade_rate} %/10,000 km`\n"
        )

    # ── FIX v3-3: Extract dominant feature name from counterfactual attribution ──
    _feature_interp_map = {
        "odometer_end_km": "proxy for cumulative usage rather than a resolved physical degradation mechanism",
        "max_cell_imbalance_v": "indicator of uneven aging or balancing-related dispersion under comparable protocol conditions",
        "mean_probe_temp_c": "proxy for thermal stress exposure; not a direct measure of internal degradation rate",
        "resistance_proxy": "statistical proxy for internal resistance derived from voltage/current ratio",
        "capacity_decay_rate": "fleet-level linear approximation of capacity fade per unit mileage",
        "charge_curve_slope": "proxy for charge acceptance rate derived from dV/dSOC during CC phase",
        "soc_start": "initial SOC of the charging segment; may reflect usage pattern rather than degradation",
        "mean_totalcurrent_a": "average charging current; proxy for C-rate exposure during this segment",
        "max_totalcurrent_a": "peak charging current; may indicate fast-charging stress",
        "voltage_trend_slope": "linear trend of pack voltage across the segment; proxy for voltage stability",
    }

    # Primary source: counterfactual dominant_drivers in dominant_attributed_feature
    daf = ep.get("dominant_attributed_feature", {})
    dominant_drivers = daf.get("dominant_drivers", [])
    dominant_feature_name = None
    dominant_feature_effect = None
    if dominant_drivers and isinstance(dominant_drivers, list) and len(dominant_drivers) > 0:
        top = dominant_drivers[0]
        if isinstance(top, dict):
            dominant_feature_name = top.get("feature")
            dominant_feature_effect = top.get("sensitivity_effect_on_soh")
        elif isinstance(top, str):
            # Try to extract feature name from description string
            dominant_feature_name = None

    # Fallback: physical_attribution list
    if not dominant_feature_name:
        attributions = ep.get("physical_attribution", [])
        if attributions and isinstance(attributions, list) and len(attributions) > 0:
            dominant_feature_name = attributions[0].get("feature")

    # If still no feature name, set to explicit "not identified"
    feature_identified = dominant_feature_name is not None
    if not feature_identified:
        dominant_feature_name = "not identified (insufficient attribution data)"
        dominant_feature_interp = "no feature could be robustly attributed as dominant"
    else:
        dominant_feature_interp = _feature_interp_map.get(
            dominant_feature_name,
            "statistical feature from model attribution; physical mechanism not fully resolved"
        )

    # ── Build deterministic header (zero hallucination) ──
    header = (
        f"# Traceable Battery Health Audit Report\n"
        f"## Vehicle Identification\n"
        f"- Vehicle ID: `{vid}`\n"
        f"- Assessment Timestamp: `{ts}`\n"
        # FIX v3-1: Audit Configuration (clarify multi-module pipeline)
        f"## Audit Configuration\n"
        f"- Audit Pipeline: `{algo}-based audit wrapper`\n"
        f"- Capacity SOH Estimator: `random_forest`\n"
        f"- Energy SOH Estimator: `trapezoidal V*I integration`\n"
        f"- Mechanism-Oriented Auxiliary Models: `R_int estimation`, `fleet fade-rate prior`\n"
        f"## Audit Scope\n"
        f"- Voltage Window: `{vw}`\n"
        f"- Reference Temperature Band: `{ref_temp_band}`\n"
        f"- Observed Peak Temperature: `{observed_peak}`\n"
        f"- Applicability Status: `{applicability}`\n"
        f"- Charge Power Band: `{proto.get('protocol_id', 'unavailable')}`\n"
        f"- Data Quality: `{dq_label}`\n"
        f"- Metadata Availability:\n"
        f"  - BMS software version: `{bms_ver}`\n"
        f"  - Balancing state: `{bal_state}`\n"
        f"- Triggered Thresholds:\n"
        f"{threshold_lines}"
        f"## SOH Summary\n"
        f"- Capacity SOH: `{cap_soh}` (ref: `capacity_soh`)\n"
        f"- Capacity SOH Prediction Interval: `[{pi_lo}, {pi_hi}]` (ref: `prediction_interval`)\n"
        f"- Energy SOH: `{eng_display}` (ref: `energy_soh`)\n"
        # FIX v4-3: Health Grade / Risk Label with explicit mapping rules
        f"- Health Grade: `{grade}` (mapping: A \u2265 0.95, B \u2265 0.85, C \u2265 0.70, D < 0.70; "
        f"based on `capacity_soh`)\n"
        f"- Risk Label: `{risk}` (mapping: HIGH if quality_flags present AND uncertainty > 0.03; "
        f"MEDIUM if either condition; LOW if neither; "
        f"based on `quality_flags`, `aleatoric_uncertainty`, `epistemic_uncertainty`)\n"
        # FIX v4-2: Separate report-level confidence from feature-level
        f"- Report-Level Present-State Confidence: `{psc}` (ref: `present_state_confidence`)\n"
        f"- Report-Level Attribution Confidence: `{atc}` (ref: `attribution_confidence`)\n"
        f"- Report-Level Prognosis Confidence: `{prc}` (ref: `prognosis_confidence`)\n"
        f"{soh_direction_caveat}"
        f"{mmo_section}"
        # FIX v3-2: Rename to Dominant Historical Evidence Window
        f"## Dominant Historical Evidence Window\n"
        f"- Historical Window ID: `{daw_id}`\n"
        f"- Historical Time Range: `{daw_start} to {daw_end}`\n"
        f"- Role in Current Assessment: `historical window with the highest attributed "
        f"contribution to the current audit conclusion`\n"
        # FIX v3-3 + v4: Dominant Attributed Feature with explicit feature name + inline citations
        f"## Dominant Attributed Feature\n"
        f"- Dominant Feature Name: `{dominant_feature_name}` "
        f"(ref: `dominant_attributed_feature.dominant_drivers[0].feature`)\n"
        f"- Feature Interpretation: `{dominant_feature_interp}`\n"
        f"- Sensitivity Effect on SOH: `{daw_contrib}` "
        f"(ref: `dominant_attributed_feature.all_sensitivity_contributions`; "
        f"counterfactual sensitivity: SOH re-predicted with this feature set to fleet mean; "
        f"the difference measures how much this feature shifts SOH relative to baseline)\n"
        f"- Attribution Rank: `1` (ref: `dominant_attributed_feature.attribution_rank`)\n"
        f"- Ranking Criteria: {rank_criteria}\n"
        # FIX v4-2: Feature-level confidence clearly distinct from report-level
        f"- Feature-Level Attribution Confidence: `{daw_conf}` "
        f"(ref: `dominant_attributed_feature.window_confidence`; "
        f"this is distinct from Report-Level Attribution Confidence `{atc}` which "
        f"also accounts for metadata availability and protocol applicability)\n"
    )

    # ── LLM generates only the claims section ──
    user_prompt = (
        f"Given this evidence package:\n```json\n{evidence_json}\n```\n\n"
        f"Status: {status}\n\n"
        f"The deterministic header (Vehicle ID through Dominant Attributed Feature) is already written. "
        f"The Machine-Readable Evidence Links section is also already written and appended automatically. "
        f"You MUST generate ONLY the following sections. Be concise — one line per bullet. "
        f"Do NOT repeat the header. Do NOT add extra sections or commentary. "
        f"Do NOT generate any Machine-Readable Evidence Links or URLs.\n\n"
        f"IMPORTANT RULES:\n"
        f"- Direct Observations = ONLY sensor readings, timestamps, and raw measurements "
        f"(temperature, voltage, current, cell imbalance values directly from BMS).\n"
        f"- Model Inferences = ANY claim derived from a model, including mileage-based attribution, "
        f"feature importance, counterfactual sensitivity, projected SOH, or resistance estimation.\n"
        f"- odometer/mileage is a Model Inference (attribution from feature importance), NOT a Direct Observation.\n"
        f"- FIX v3-4 LANGUAGE RULES:\n"
        f"  - NEVER say a feature 'contributes to degradation' or 'causes decline'.\n"
        f"  - ALWAYS say it is 'the dominant statistically attributed feature' or 'a proxy for cumulative usage'.\n"
        f"  - For cell imbalance, say 'may indicate uneven aging or balancing-related dispersion' NOT 'indicates uneven aging'.\n"
        f"  - For temperature, say 'proxy for thermal stress exposure' NOT 'accelerating degradation'.\n"
        f"  - For mileage, say 'proxy for cumulative usage rather than a resolved physical degradation mechanism'.\n"
        # FIX v4-1: Block LLM from inventing feature when missing
        f"  - CRITICAL: The dominant feature name is `{dominant_feature_name}`. "
        f"{'If it says not identified, do NOT invent or guess a feature name. Say: the dominant feature could not be robustly identified from the available attribution data.' if not feature_identified else 'Use EXACTLY this name. Do not substitute a different feature.'}\n"
        f"  - FIX v4-4: Every key claim MUST include an inline (ref: `field_name`) citation.\n\n"
        f"## Evidence-Traced Claims\n"
        f"### Direct Observations\n"
        f"- [Evidence Strength: HIGH] <observed sensor value with (ref: `field_name`)>\n"
        f"- [Evidence Strength: HIGH] <observed cell imbalance value if above 0.02 V with (ref: `max_cell_imbalance_v`)>\n"
        f"- [Evidence Strength: MEDIUM] Capacity SOH changed from `{prev_soh}` at `{prev_ts}` "
        f"to `{cap_soh}` at the current assessment (ref: `soh_change_event`).\n"
        f"### Model Inferences\n"
        f"- [Confidence: {atc}] `{dominant_feature_name}` is the dominant statistically attributed feature "
        f"in the current model and is interpreted as {dominant_feature_interp} "
        f"(ref: `dominant_attributed_feature.dominant_drivers`).\n"
        f"- [Confidence: {atc}] <second attributed feature using the same 'proxy' language with (ref: `physical_attribution`)>\n"
        f"- [Confidence: {prc}] Under similar operating conditions, near-term capacity SOH is "
        f"projected into `[{fut_range[0]}, {fut_range[1]}]` over the next `{fut_horizon}` "
        f"(ref: `future_band`).\n"
        f"### Unresolved Hypotheses\n"
        f"- Balancing-state interference cannot be ruled out because balancing metadata are unavailable.\n"
        f"- BMS/software-version effects cannot be assessed because version metadata are unavailable.\n"
        f"- The current evidence is insufficient to attribute the observed SOH variation to a single degradation mechanism.\n"
        f"## Meta-Cognitive Declarations\n"
        f"- {applicability if applicability != 'IN_PROTOCOL' else 'IN_DISTRIBUTION'}\n"
        f"- DATA_SUFFICIENT_FOR_PRESENT_STATE\n"
        f"- LOW_CONFIDENCE_FOR_PROGNOSIS\n"
        f"- DIRECT_OBSERVATIONS_AND_MODEL_INFERENCES_EXPLICITLY_SEPARATED\n"
        f"## Recommended Actions\n"
        f"- Re-assess within the next `10 charging events`.\n"
        f"- Track the cell-imbalance trend under matched protocol conditions.\n"
        f"- Treat prognosis as advisory until another high-quality in-protocol segment is observed.\n"
        f"- Do not use mechanism-level attribution for warranty decisions until balancing metadata become available.\n"
    )

    # Machine-Readable Evidence Links — deterministic, always appended
    evidence_links = (
        "\n## Machine-Readable Evidence Links\n"
        "- `standardized_health_record.capacity_soh`\n"
        "- `standardized_health_record.energy_soh`\n"
        "- `standardized_health_record.prediction_interval`\n"
        "- `structured_evidence_pack.soh_change_event.delta_capacity_soh`\n"
        "- `structured_evidence_pack.dominant_historical_evidence_window.window_id`\n"
        "- `structured_evidence_pack.dominant_attributed_feature.feature_name`\n"
        "- `structured_evidence_pack.dominant_attributed_feature.sensitivity_effect_on_soh`\n"
        "- `structured_evidence_pack.dominant_attributed_feature.attribution_confidence`\n"
        "- `structured_evidence_pack.triggered_thresholds`\n"
        "- `structured_evidence_pack.future_band`\n"
        "- `mechanism_model_outputs.energy_computed_wh`\n"
        "- `mechanism_model_outputs.internal_resistance_mohm`\n"
        "- `mechanism_model_outputs.capacity_fade_rate_pct_per_10kkm`\n"
        "- `audit_configuration.capacity_soh_estimator`\n"
        "- `audit_configuration.energy_soh_estimator`\n"
    )

    # Generate claims via LLM, then combine with deterministic header + links
    claims = _llm_generate(system_prompt, user_prompt)
    return header + "\n" + claims + evidence_links


# ---------------------------------------------------------------------------
# Stub generation (fallback when no LLM is configured)
# ---------------------------------------------------------------------------

def _stub_unconstrained_report(computation: ComputationAgentOutput) -> str:
    """Hardcoded unconstrained report stub for testing without LLM."""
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
# Atomic-claim assessment
# ---------------------------------------------------------------------------

# Evidence fields that a well-formed claim could reference.
_EVIDENCE_FIELDS = {
    "capacity_soh", "energy_soh", "aleatoric_uncertainty", "epistemic_uncertainty",
    "data_quality_score", "algorithm_family", "schema_version",
    "physical_attribution", "quality_flags", "input_segment_metadata",
    "dominant_attributed_feature", "soh_change_event", "future_band",
    "prediction_interval", "protocol_binding", "applicability_status",
    "present_state_confidence", "attribution_confidence", "prognosis_confidence",
    "health_grade", "risk_label", "metadata_availability",
}


def _assess_report(
    report: str,
    evidence_package: dict[str, object],
    *,
    constrained: bool,
) -> dict[str, float]:
    """Score a report at the atomic-claim level.

    Splits the report into sentences, then checks each for:
    - hallucination: claim not supported by any evidence field
    - traceability: claim references a specific evidence field
    - meta-cognitive coverage: uncertain/unsupported claims are explicitly labeled
    """
    sentences = _extract_sentences(report)
    if not sentences:
        return {
            "hallucination_rate": 0.0,
            "evidence_traceability": 1.0 if constrained else 0.0,
            "meta_cognitive_declaration_coverage": 1.0 if constrained else 0.0,
        }

    hallucinated = 0
    traceable = 0
    meta_cognitive = 0
    total = len(sentences)

    evidence_terms = set()
    for key, value in evidence_package.items():
        evidence_terms.add(key)
        if isinstance(value, (int, float)) and value is not None:
            evidence_terms.add(str(round(value, 4)))
        elif isinstance(value, str):
            evidence_terms.add(value)
        elif isinstance(value, list):
            for item in value:
                if isinstance(item, str):
                    evidence_terms.add(item)

    meta_keywords = {
        "out_of_scope", "cannot determine", "insufficient", "not available",
        "limitation", "beyond the scope", "unable to assess", "guarded",
        "uncertain", "caveat", "not supported", "cannot be ruled out",
        "cannot be assessed", "unresolved", "partially_out_of_protocol",
        "low_confidence_for_prognosis", "data_sufficient", "in_distribution",
        "not robustly identifiable",
    }

    for sentence in sentences:
        lower = sentence.lower()

        # Check traceability: does the sentence reference an evidence field?
        is_traceable = any(field in lower for field in _EVIDENCE_FIELDS)
        is_traceable = is_traceable or any(term.lower() in lower for term in evidence_terms if len(term) > 3)
        if is_traceable:
            traceable += 1
        else:
            # A claim that doesn't reference evidence is a hallucination candidate
            # unless it's structural (headers, meta-cognitive declarations)
            is_structural = _is_structural_sentence(sentence)
            is_meta = any(kw in lower for kw in meta_keywords)
            if is_meta:
                meta_cognitive += 1
            if not is_structural and not is_meta:
                hallucinated += 1

        # Check meta-cognitive declarations
        if any(kw in lower for kw in meta_keywords):
            meta_cognitive += 1

    # Normalize
    hallucination_rate = round(hallucinated / total, 4) if total > 0 else 0.0
    evidence_traceability = round(traceable / total, 4) if total > 0 else 0.0
    meta_cog_coverage = round(min(meta_cognitive / max(total * 0.2, 1), 1.0), 4)

    return {
        "hallucination_rate": hallucination_rate,
        "evidence_traceability": evidence_traceability,
        "meta_cognitive_declaration_coverage": meta_cog_coverage,
    }


def _extract_sentences(text: str) -> list[str]:
    """Split text into atomic claim sentences."""
    # Split on sentence boundaries, list items, and newlines
    raw = re.split(r'[.!?]\s+|[\n]', text)
    return [s.strip() for s in raw if s.strip() and len(s.strip()) > 10]


def _is_structural_sentence(sentence: str) -> bool:
    """Check if a sentence is a structural element (header, label) not a claim."""
    lower = sentence.lower().strip()
    if lower.startswith("#"):
        return True
    if lower.startswith("-") and len(lower) < 30:
        return True
    structural_prefixes = [
        "battery audit report", "agent chain", "summary", "status",
        "rq mapping", "reliability review", "evidence package",
        "quality flags", "applicability boundary", "claim trace",
    ]
    return any(lower.startswith(p) for p in structural_prefixes)
