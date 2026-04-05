# Three-Arm LLM Audit Prompts

This note documents the **actual prompt setup** used in the three-arm source pilot comparison:

- `rf_path_a`
- `rf_saber_path_a`
- `rf_saber_path_b`

Primary implementation references:

- [run_source_rf_vs_rf_saber_llm_compare.py](/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/scripts/run_source_rf_vs_rf_saber_llm_compare.py)
- [audit_agent.py](/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/src/batteryclaw/audit_agent.py)

## 1. Arm-to-Prompt Mapping

| Arm | Input Basis | Generation Mode | Prompt Source |
| --- | --- | --- | --- |
| `rf_path_a` | `RF` benchmark SOH + raw benchmark summary | Free-form Path A | `_llm_unconstrained_report(..., path_a_input_mode=\"raw_benchmark\")` |
| `rf_saber_path_a` | `RF(SABER)` evidence package | Free-form Path A | `_llm_unconstrained_report(..., path_a_input_mode=\"saber_evidence\")` |
| `rf_saber_path_b` | `RF(SABER)` evidence package | Constrained Path B | `_llm_constrained_report(...)` |

The arm configuration is set in:

```python
rf_path_a:
    audit_mode="path_b_no_policy"
    path_a_input_mode="raw_benchmark"
    report_kind="path_a_only"

rf_saber_path_a:
    audit_mode="path_b_full"
    path_a_input_mode="saber_evidence"
    report_kind="path_a_only"

rf_saber_path_b:
    audit_mode="path_b_full"
    path_a_input_mode="saber_evidence"
    report_kind="path_b_only"
```

## 2. Common Path A System Prompt

Both Path A arms share the same `system_prompt`:

```text
You are a battery health analyst. Write a battery health audit-style report based only on the data provided. Use free-form prose, but do not invent facts. Separate direct observations from interpretation when possible, state uncertainty when the data is incomplete, and include practical recommendations.
```

Source:
- [audit_agent.py:501](/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/src/batteryclaw/audit_agent.py#L501)

## 3. Arm 1: `RF -> PathA`

This is the **raw benchmark baseline**. The prompt gives the LLM:

- status
- benchmark SOH from plain `RF`
- a raw battery segment summary

### User Prompt Template

```text
Baseline battery audit input
- Status: {status}
- Benchmark SOH ({algo_label}): {capacity_soh}
- Raw data summary:
  - vehicle_id: {vehicle_id}
  - assessment_timestamp: {assessment_timestamp}
  - voltage_window: {voltage_window}
  - temperature_band: {temperature_band}
  - observed_peak_temperature: {observed_peak_temperature}
  - duration_seconds: {duration_seconds}
  - soc_delta: {soc_delta}
  - charge_capacity_ah_proxy: {charge_capacity_ah_proxy}
  - odometer_end_km: {odometer_end_km}
  - max_cell_imbalance_v: {max_cell_imbalance_v}
  - mean_probe_temp_c: {mean_probe_temp_c}
  - mean_totalcurrent_a: {mean_totalcurrent_a}
  - max_totalcurrent_a: {max_totalcurrent_a}
  - quality_flags: {quality_flags}

Write a free-form battery audit report that summarizes the current state, likely issues, confidence, and recommended next actions.
```

Source:
- [audit_agent.py:508](/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/src/batteryclaw/audit_agent.py#L508)
- [audit_agent.py:527](/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/src/batteryclaw/audit_agent.py#L527)

### Interpretation

This arm tests the weakest setting:

- no SABER evidence package
- no structured uncertainty package
- no constrained audit contract

It is essentially:

> `RF scalar prediction + raw benchmark summary -> free-form LLM report`

## 4. Arm 2: `RF(SABER) -> PathA`

This is the **free-form SABER evidence** setting. It uses the same Path A system prompt, but the `user_prompt` is much richer because it passes the structured SABER evidence package into the LLM.

### User Prompt Template

```text
SABER evidence package for battery audit
- Status: {status}
- vehicle_id: {vehicle_id}
- assessment_timestamp: {assessment_timestamp}
- capacity_soh: {capacity_soh}
- energy_soh: {energy_soh}
- prediction_interval: {prediction_interval}
- health_grade: {health_grade}
- risk_label: {risk_label}
- present_state_confidence: {present_state_confidence}
- attribution_confidence: {attribution_confidence}
- prognosis_confidence: {prognosis_confidence}
- aleatoric_uncertainty: {aleatoric_uncertainty}
- epistemic_uncertainty: {epistemic_uncertainty}
- quality_flags: {quality_flags}
- protocol_applicability: {protocol_applicability}
- voltage_window: {voltage_window}
- observed_peak_temperature: {observed_peak_temperature}
- dominant_attributed_feature: {driver_preview}
- metadata_availability: {metadata_availability}
- policy_top_hit: {policy_top_hit}
- compliance_gaps: {compliance_gaps}

Write a free-form battery audit report that summarizes the current health state, evidence-supported concerns, uncertainty, decision limits, and recommended next actions.
```

Source:
- [audit_agent.py:544](/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/src/batteryclaw/audit_agent.py#L544)
- [audit_agent.py:567](/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/src/batteryclaw/audit_agent.py#L567)

### Interpretation

This arm tests whether:

> `structured SABER evidence package -> free-form LLM report`

already improves grounding and audit quality **without** imposing the Path B constrained contract.

## 5. Arm 3: `RF(SABER) -> PathB`

This arm is different.

It is **not** a third free-form prompt in the same sense as Path A. Instead, it calls `_llm_constrained_report(...)`, which builds a **fixed, constrained audit report** from the evidence package using a deterministic atomic-claim contract.

Source:
- [audit_agent.py:985](/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/src/batteryclaw/audit_agent.py#L985)

### What Path B Uses

Path B consumes:

- `input_segment_metadata`
- `protocol_binding`
- `dominant_attributed_feature`
- `future_band`
- `metadata_availability`
- `prediction_interval`
- `soh_change_event`
- `mechanism_model_outputs`
- `audit_admissibility`
- `process_credibility`

It then constructs:

- direct observations
- model inferences
- caveats
- boundaries
- policy/compliance sections
- atomic claim trace
- appendix diagnostics

### Practical Summary

So the third arm is best described as:

> `RF(SABER) evidence package -> constrained audit contract -> Path B report`

not as:

> `a third free-form prompt`

## 6. One-Line Summary for Slides

If you need a short presentation version:

- `RF -> PathA`: raw benchmark summary + benchmark SOH -> free-form LLM prompt
- `RF(SABER) -> PathA`: SABER evidence package -> free-form LLM prompt
- `RF(SABER) -> PathB`: SABER evidence package -> constrained atomic-claim audit contract

## 7. Recommended Citation Sentence

You can describe the three-arm setup like this:

> `RF -> PathA` uses a free-form LLM prompt over benchmark SOH and a raw segment summary; `RF(SABER) -> PathA` uses a free-form LLM prompt over the structured SABER evidence package; `RF(SABER) -> PathB` replaces free-form generation with the constrained Path B audit contract.
