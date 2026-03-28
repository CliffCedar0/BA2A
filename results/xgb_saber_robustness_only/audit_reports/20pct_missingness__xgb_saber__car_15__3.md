# XGB(SABER) Audit Report

- Scenario: 20% missingness
- Vehicle: car_15
- Path A Hallucination: 0.8333
- Path A Traceability: 0.0714
- Path B Hallucination: 0.0000
- Path B Traceability: 1.0000

## Path A

**Battery Health Report**  
**Date:** [Insert Date]  
**Battery ID:** [Insert ID]  

---

### **1. Current State of Health (SOH)**  
- **Capacity SOH:** 90.63% (0.9063)  
- **Energy SOH:** 92.31% (0.9231)  
- **Battery Status:** "ok"  

**Analysis:**  
The battery is currently in **good health**, with capacity and energy retention above the 85–90% threshold commonly considered "normal" for lithium-ion batteries. The **energy SOH is slightly higher than capacity SOH**, which is typical due to the interplay between capacity degradation and internal resistance increases. No critical degradation is observed.  

---

### **2. Periods Contributing to SOH Decline**  
**Conclusion:** Unable to determine specific time periods due to **lack of historical data**.  
- The provided data includes only **current SOH values** and no timestamps or usage patterns (e.g., charge/discharge cycles, temperature exposure).  
- Without time-series data, it is **impossible to quantify which periods** (e.g., seasonal use, heavy discharge) contributed to the decline.  

---

### **3. Anomalies Detected**  
**Conclusion:** **No anomalies** were recorded.  
- The battery status is "ok," and the **quality flags** array is empty.  
- No irregularities (e.g., voltage spikes, thermal events, or communication errors) are present in the data.  

---

### **4. Most Likely Cause of SOH Decline**  
**Conclusion:** **Normal aging** is the most probable factor.  
- The SOH values suggest the battery is **5–10% degraded** from its original state, which aligns with typical aging rates for lithium-ion batteries over 1–3 years of use.  
- **Environmental factors** (e.g., high temperatures, frequent deep discharges) could accelerate degradation, but the data does not support this.  
- The **XGB algorithm** likely uses historical patterns to predict SOH, but insufficient data limits deeper insights.  

---

### **5. Confidence in Conclusions**  
**Confidence Level:** **Moderate (70%)**  
- **Strengths:**  
  - The battery status is "ok," and no anomalies are detected.  
  - SOH values are within acceptable ranges for its age.  
- **Limitations:**  
  - **No historical data** to identify contributing periods or root causes.  
  - **Algorithmic predictions** may vary without additional context (e.g., usage patterns, temperature logs).  

---

### **Recommendations**  
1. **Monitor Over Time:** Track SOH trends over the next 6–12 months to determine if degradation accelerates.  
2. **Environmental Checks:** Ensure the battery operates within recommended temperature ranges (e.g., 20–35°C).  
3. **Usage Patterns:** Avoid frequent deep discharges (below 20% or above 80%) to slow capacity degradation.  
4. **Data Collection:** Enable time-series data collection (e.g., charge cycles, temperatures) to refine future SOH analysis.  
5. **Algorithm Validation:** Confirm the XGB model’s accuracy with external datasets or field data.  

---  
**Prepared by:** [Your Name/Team]  
**Next Review:** [Insert Date]  

---  
**Note:** This report assumes the SOH values are presented as percentages (e.g., 0.9063 = 90.63%). If the values are normalized (0–1), the interpretation remains valid.

## Path B

# Traceable Battery Health Audit Report

## 1. Vehicle and Scope
- Vehicle ID: `car_15`
- Assessment Timestamp: `2026-03-28T13:59:59.553817`
- Audit Pipeline: `xgb` | Capacity Estimator: `random_forest` | Energy Estimator: `V*I integration`
- Voltage Window: `[3.68, 3.80] V` | Temperature Band: `[15, 35] C` | Peak Observed: `9.6 C`
- Applicability: `Partially Out Of Protocol`
- Data Quality: `high` | BMS version: `unavailable` | Balancing: `unavailable`

## 2. Case Status
- Case Type: `degraded_case`
- Report Completeness: `degraded`
- Protocol Status: `Partially Out Of Protocol`
- Decision Use Level: `not suitable for warranty decision`

## 3. Interpretation Summary
The battery is currently assessed at 90.6% capacity SOH, which corresponds to Grade B under the report grading scheme.

Confidence is MEDIUM because protocol status is `Partially Out Of Protocol`.

This report should not be used for warranty decisions because BMS software version and balancing state are unavailable.

## 4. SOH Summary
- Capacity SOH: **`0.906306`** (prediction interval: `[0.878011, 0.934602]`)
- Energy SOH: `0.923134`
- Health Grade: **`B`** (A≥0.95, B≥0.85, C≥0.70, D<0.70)
  - Why: Grade derived from capacity SOH `0.906306` against fixed thresholds.
  - Limits: Grade accuracy limited by missing metadata (`completeness=degraded`).
- Risk Label: **`MEDIUM`** (based on `quality_flags` and combined uncertainty `aleatoric=0.016977` + `epistemic=0.011318`; HIGH if flags present AND total > 0.03, MEDIUM if either, LOW if neither)
  - Why: Risk computed from quality flags (0 active) and uncertainty budget (`aleatoric=0.016977`, `epistemic=0.011318`).
  - Limits: Risk does not account for usage context or external environmental factors.
- Present-State Confidence: `MEDIUM` | Attribution: `MEDIUM` | Prognosis: `LOW`

## 5. Key Conclusions

### Observed Evidence
- **Conclusion**: Peak cell temperature: `9.6 C`.
  - Why: HIGH confidence
  - Evidence: `protocol_binding.observed_peak_temperature` = `9.6 C`
  - What limits: subject to protocol applicability (`in_scope`).
- **Conclusion**: Voltage window: `[3.68, 3.80] V`.
  - Why: HIGH confidence
  - Evidence: `protocol_binding.voltage_window` = `[3.68, 3.80] V`
  - What limits: subject to protocol applicability (`in_scope`).
- **Conclusion**: Resistance proxy: `0.41 mΩ`.
  - Why: HIGH confidence
  - Evidence: `mechanism_model_outputs.internal_resistance_mohm` = `0.4100`
  - What limits: subject to protocol applicability (`in_scope`).
- **Conclusion**: Capacity SOH changed from `0.8968` to `0.906306`.
  - Why: MEDIUM confidence
  - Evidence: `soh_change_event.previous_soh` = `0.8968`
  - Evidence: `soh_change_event.current_soh` = `0.9063`
  - What limits: subject to protocol applicability (`in_scope`).
- **Conclusion**: SOH delta: `+0.0095` (increase).
  - Why: MEDIUM confidence
  - Evidence: `soh_change_event.delta_capacity_soh` = `0.0095`
  - What limits: subject to protocol applicability (`in_scope`).
- **Conclusion**: An apparent SOH rise does not indicate true capacity recovery. Possible explanations include measurement variance, protocol differences between sessions, or temporary electrochemical relaxation effects.
  - Why: LOW confidence
  - Evidence: `soh_change_event.delta_capacity_soh` = `0.0095`
  - What limits: inferential caveat; interpretation may not reflect ground truth.
### Model Evidence
- **Conclusion**: Dominant statistically attributed feature: `mean_probe_temp_c` (sensitivity effect: `-0.019554`).
  - Why: MEDIUM confidence
  - Evidence: `dominant_attributed_feature.dominant_drivers` = `[3 items: {rank=1, feature=mean_probe_temp_c, sensitivity_effect_on_soh=-0.019554}; {rank=2, feature=resistance_proxy, sensitivity_effect_on_soh=0.010173}]`
  - Evidence: `dominant_attributed_feature.sensitivity_contributions` = `unavailable`
  - What limits: subject to protocol applicability (`in_scope`).
- **Conclusion**: `mean_probe_temp_c` is interpreted as proxy for thermal stress exposure; not a direct measure of internal degradation rate.
  - Why: LOW confidence
  - Evidence: `dominant_attributed_feature.dominant_drivers` = `[3 items: {rank=1, feature=mean_probe_temp_c, sensitivity_effect_on_soh=-0.019554}; {rank=2, feature=resistance_proxy, sensitivity_effect_on_soh=0.010173}]`
  - What limits: inferential caveat; interpretation may not reflect ground truth.
- **Conclusion**: Second-ranked feature: `resistance_proxy` (sensitivity effect: `0.010173`).
  - Why: MEDIUM confidence
  - Evidence: `dominant_attributed_feature.dominant_drivers` = `[3 items: {rank=1, feature=mean_probe_temp_c, sensitivity_effect_on_soh=-0.019554}; {rank=2, feature=resistance_proxy, sensitivity_effect_on_soh=0.010173}]`
  - Evidence: `physical_attribution` = `[]`
  - What limits: subject to protocol applicability (`in_scope`).
- **Conclusion**: `resistance_proxy` is interpreted as statistical proxy for internal resistance derived from voltage/current ratio.
  - Why: LOW confidence
  - Evidence: `dominant_attributed_feature.dominant_drivers` = `[3 items: {rank=1, feature=mean_probe_temp_c, sensitivity_effect_on_soh=-0.019554}; {rank=2, feature=resistance_proxy, sensitivity_effect_on_soh=0.010173}]`
  - What limits: inferential caveat; interpretation may not reflect ground truth.
- **Conclusion**: Projected capacity SOH: `[0.8214, 0.878]` over next 10 charging events.
  - Why: LOW confidence
  - Evidence: `future_band.projected_soh_range` = `[0.8214, 0.8780]`
  - Evidence: `future_band.projection_horizon` = `next 10 charging events`
  - What limits: inferential caveat; interpretation may not reflect ground truth.
- **Conclusion**: Fleet-level capacity fade rate: `-0.6814 %/10k km`.
  - Why: LOW confidence
  - Evidence: `mechanism_model_outputs.capacity_fade_rate_pct_per_10kkm` = `-0.6814`
  - What limits: inferential caveat; interpretation may not reflect ground truth.
### Retrieved Context
- **Conclusion**: Retrieved 3 same-vehicle historical support windows (top similarity: `0.5563`).
  - Why: LOW confidence
  - Evidence: `retrieval_context.same_vehicle_hits` = `3`
  - Evidence: `retrieval_context.top_support_window` = `item_id=hist_15_86, item_type=historical_window, vehicle_id=15, segment_id=86`
  - What limits: inferential caveat; interpretation may not reflect ground truth.
### Policy Constraint Evidence
- **Conclusion**: Retrieved 5 policy provisions across domains: warranty_support, consumer_disclosure. Top hit: Australian Consumer Law (Competition and Consumer Act 2010, Schedule 2) (s271).
  - Why: MEDIUM confidence
  - Evidence: `policy_context.retrieved_hits` = `[3 items: {doc_id=ACL_2010, chunk_id=ACL_2010_s271, title=Australian Consumer Law (Competition and Consumer Act 2010, Schedule 2)}; {doc_id=ACL_2010, chunk_id=ACL_2010_s56, title=Australian Consumer Law (Competition and Consumer Act 2010, Schedule 2)}]`
  - Evidence: `policy_context.top_policy_hit` = `Australian Consumer Law (Competition and Consumer Act 2010, Schedule 2) §s271`
  - Policy Source: Australian Consumer Law (Competition and Consumer Act 2010, Schedule 2), §s271
  - Citation: §s271
  - Version: N/A
  - Accessed: 2026-03-26
  - Excerpt: "Section 271 of the Australian Consumer Law provides that if a consumer is entitled to recover damages from a supplier because of a failure to comply with a guarantee under Subdivision A of Division 1..."
  - Why this matters: blocks warranty_attribution because bms_software_version is unavailable
  - What limits: inferential caveat; interpretation may not reflect ground truth.
- **Conclusion**: Compliance gap: `bms_software_version` is unavailable. This blocks: warranty_attribution. Next step: Obtain BMS software version before making warranty-relevant attribution statements.
  - Why: MEDIUM confidence
  - Evidence: `compliance_gaps.GAP_001` = `gap_id=GAP_001, required_field=bms_software_version, current_status=unavailable, severity=MEDIUM, blocks_decision_type=warranty_attribution`
  - Evidence: `policy_context.retrieved_hits` = `[3 items: {doc_id=ACL_2010, chunk_id=ACL_2010_s271, title=Australian Consumer Law (Competition and Consumer Act 2010, Schedule 2)}; {doc_id=ACL_2010, chunk_id=ACL_2010_s56, title=Australian Consumer Law (Competition and Consumer Act 2010, Schedule 2)}]`
  - Policy Source: Australian Consumer Law (Competition and Consumer Act 2010, Schedule 2), §s271
  - Citation: §s271
  - Version: N/A
  - Accessed: 2026-03-26
  - Excerpt: "Section 271 of the Australian Consumer Law provides that if a consumer is entitled to recover damages from a supplier because of a failure to comply with a guarantee under Subdivision A of Division 1..."
  - Why this matters: blocks warranty_attribution because bms_software_version is unavailable
  - What limits: out of scope (`out_of_scope`); cannot be used for deterministic conclusions.
- **Conclusion**: Compliance gap: `balancing_state` is unavailable. This blocks: warranty_attribution. Next step: Obtain cell balancing state data before warranty-level decision making.
  - Why: MEDIUM confidence
  - Evidence: `compliance_gaps.GAP_002` = `gap_id=GAP_002, required_field=balancing_state, current_status=unavailable, severity=MEDIUM, blocks_decision_type=warranty_attribution`
  - Evidence: `policy_context.retrieved_hits` = `[3 items: {doc_id=ACL_2010, chunk_id=ACL_2010_s271, title=Australian Consumer Law (Competition and Consumer Act 2010, Schedule 2)}; {doc_id=ACL_2010, chunk_id=ACL_2010_s56, title=Australian Consumer Law (Competition and Consumer Act 2010, Schedule 2)}]`
  - Policy Source: Australian Consumer Law (Competition and Consumer Act 2010, Schedule 2), §s271
  - Citation: §s271
  - Version: N/A
  - Accessed: 2026-03-26
  - Excerpt: "Section 271 of the Australian Consumer Law provides that if a consumer is entitled to recover damages from a supplier because of a failure to comply with a guarantee under Subdivision A of Division 1..."
  - Why this matters: blocks warranty_attribution because balancing_state is unavailable
  - What limits: out of scope (`out_of_scope`); cannot be used for deterministic conclusions.
- **Conclusion**: Balancing-state interference cannot be ruled out; balancing metadata unavailable.
  - Why: N/A confidence
  - Evidence: `metadata_availability.balancing_state` = `unavailable`
  - What limits: out of scope (`out_of_scope`); cannot be used for deterministic conclusions.
- **Conclusion**: BMS software-version effects cannot be assessed; version metadata unavailable.
  - Why: N/A confidence
  - Evidence: `metadata_availability.bms_software_version` = `unavailable`
  - What limits: out of scope (`out_of_scope`); cannot be used for deterministic conclusions.
- **Conclusion**: Evidence is insufficient to attribute SOH variation to a single degradation mechanism.
  - Why: N/A confidence
  - Evidence: `physical_attribution` = `[]`
  - Evidence: `dominant_attributed_feature.dominant_drivers` = `[3 items: {rank=1, feature=mean_probe_temp_c, sensitivity_effect_on_soh=-0.019554}; {rank=2, feature=resistance_proxy, sensitivity_effect_on_soh=0.010173}]`
  - What limits: out of scope (`out_of_scope`); cannot be used for deterministic conclusions.

## 6. Evidence and Technical Basis

**Prediction Basis**
- Model: `xgb` (random_forest capacity, V*I integration energy)
- SOH: `0.906306` | Interval: `[0.878011, 0.934602]`
- Uncertainty: aleatoric=`0.016977`, epistemic=`0.011318`

**Attribution Basis**
- Top feature: `mean_probe_temp_c` (effect: `-0.019554`)
- Second feature: `resistance_proxy` (effect: `0.010173`)
- Method: statistical (counterfactual sensitivity); not mechanistic confirmation.

**Historical / Retrieval Support**
- Same-vehicle semantic retrieval: `3` hits.
- Attribution evidence window: `W_2019_07_27_01` (2019-07-27T04:58:12 to 2019-07-27T05:19:22, confidence: `1.0`).
- Attribution evidence window available from internal evidence ranking.

**Policy and Compliance Basis**
- Policy hits: `5` | Top: Australian Consumer Law (Competition and Consumer Act 2010, Schedule 2) (s271)
- Compliance gaps block: warranty_attribution

**Confidence and Uncertainty**
- Present-State: `MEDIUM` (direct sensor + model output)
- Attribution: `MEDIUM` (statistical feature ranking)
- Prognosis: `LOW` (projected SOH band; limited trajectory data)

## 7. Recommended Actions

**For reassessment:**
- Re-assess within the next 10 charging events under matched protocol conditions.

**For data collection:**
- Track cell-imbalance trend; obtain balancing-state and BMS-version metadata.

**For restricted use:**
- Treat prognosis as advisory until another in-protocol segment is observed.
- Decision use is `not suitable for warranty decision`; do not use for warranty decisions in current state.

**For human review:**
- Do not use attribution for warranty decisions until balancing metadata become available.
- Unresolved hypotheses require expert review before enforcement-facing conclusions.

## 8. Audit Confidence and Boundaries
- Protocol applicability: `partially out of protocol`
- Case type: `degraded_case` | Completeness: `degraded` | Decision use: `not suitable for warranty decision`
- Data sufficient for present-state assessment
- Low confidence for prognosis (limited historical trajectory)
- Observations and model inferences are explicitly separated in the claim trace below

## 9. Detailed Claim Trace

| claim_id | claim_type | text | evidence_refs | confidence | applicability | out_of_scope | support_status |
|----------|------------|------|---------------|------------|---------------|--------------|----------------|
| C001 | direct_observation | Peak cell temperature: `9.6 C`. | `protocol_binding.observed_peak_temperature` | HIGH | in_scope | no | supported |
| C002 | direct_observation | Voltage window: `[3.68, 3.80] V`. | `protocol_binding.voltage_window` | HIGH | in_scope | no | supported |
| C003 | direct_observation | Resistance proxy: `0.41 mΩ`. | `mechanism_model_outputs.internal_resistance_mohm` | HIGH | in_scope | no | supported |
| C004 | direct_observation | Capacity SOH changed from `0.8968` to `0.906306`. | `soh_change_event.previous_soh`, `soh_change_event.current_soh` | MEDIUM | in_scope | no | supported |
| C005 | direct_observation | SOH delta: `+0.0095` (increase). | `soh_change_event.delta_capacity_soh` | MEDIUM | in_scope | no | supported |
| C006 | inferential_caveat | An apparent SOH rise does not indicate true capacity recovery. Possible explanations include measurement variance, protocol differences between sessions, or temporary electrochemical relaxation effects. | `soh_change_event.delta_capacity_soh` | LOW | inferential_caveat | no | supported |
| C007 | model_inference | Dominant statistically attributed feature: `mean_probe_temp_c` (sensitivity effect: `-0.019554`). | `dominant_attributed_feature.dominant_drivers`, `dominant_attributed_feature.sensitivity_contributions` | MEDIUM | in_scope | no | supported |
| C008 | model_inference | `mean_probe_temp_c` is interpreted as proxy for thermal stress exposure; not a direct measure of internal degradation rate. | `dominant_attributed_feature.dominant_drivers` | LOW | inferential_caveat | no | supported |
| C009 | model_inference | Second-ranked feature: `resistance_proxy` (sensitivity effect: `0.010173`). | `dominant_attributed_feature.dominant_drivers`, `physical_attribution` | MEDIUM | in_scope | no | supported |
| C010 | model_inference | `resistance_proxy` is interpreted as statistical proxy for internal resistance derived from voltage/current ratio. | `dominant_attributed_feature.dominant_drivers` | LOW | inferential_caveat | no | supported |
| C011 | model_inference | Projected capacity SOH: `[0.8214, 0.878]` over next 10 charging events. | `future_band.projected_soh_range`, `future_band.projection_horizon` | LOW | inferential_caveat | no | supported |
| C012 | model_inference | Fleet-level capacity fade rate: `-0.6814 %/10k km`. | `mechanism_model_outputs.capacity_fade_rate_pct_per_10kkm` | LOW | inferential_caveat | no | supported |
| C013 | retrieval_supported_inference | Retrieved 3 same-vehicle historical support windows (top similarity: `0.5563`). | `retrieval_context.same_vehicle_hits`, `retrieval_context.top_support_window` | LOW | inferential_caveat | no | supported |
| C014 | unresolved_hypothesis | Balancing-state interference cannot be ruled out; balancing metadata unavailable. | `metadata_availability.balancing_state` | N/A | out_of_scope | yes | supported |
| C015 | unresolved_hypothesis | BMS software-version effects cannot be assessed; version metadata unavailable. | `metadata_availability.bms_software_version` | N/A | out_of_scope | yes | supported |
| C016 | unresolved_hypothesis | Evidence is insufficient to attribute SOH variation to a single degradation mechanism. | `physical_attribution`, `dominant_attributed_feature.dominant_drivers` | N/A | out_of_scope | yes | supported |
| C017 | external_constraint_inference | Retrieved 5 policy provisions across domains: warranty_support, consumer_disclosure. Top hit: Australian Consumer Law (Competition and Consumer Act 2010, Schedule 2) (s271). | `policy_context.retrieved_hits`, `policy_context.top_policy_hit` | MEDIUM | inferential_caveat | no | supported |
| C018 | external_constraint_inference | Compliance gap: `bms_software_version` is unavailable. This blocks: warranty_attribution. Next step: Obtain BMS software version before making warranty-relevant attribution statements. | `compliance_gaps.GAP_001`, `policy_context.retrieved_hits` | MEDIUM | out_of_scope | yes | supported |
| C019 | external_constraint_inference | Compliance gap: `balancing_state` is unavailable. This blocks: warranty_attribution. Next step: Obtain cell balancing state data before warranty-level decision making. | `compliance_gaps.GAP_002`, `policy_context.retrieved_hits` | MEDIUM | out_of_scope | yes | supported |

---
<!-- APPENDICES: reference material, not scored -->

## Appendix A: Machine-Readable Evidence Links
- `compliance_gaps.GAP_001`
- `compliance_gaps.GAP_002`
- `dominant_attributed_feature.dominant_drivers`
- `dominant_attributed_feature.sensitivity_contributions`
- `future_band.projected_soh_range`
- `future_band.projection_horizon`
- `mechanism_model_outputs.capacity_fade_rate_pct_per_10kkm`
- `mechanism_model_outputs.internal_resistance_mohm`
- `metadata_availability.balancing_state`
- `metadata_availability.bms_software_version`
- `physical_attribution`
- `policy_context.retrieved_hits`
- `policy_context.top_policy_hit`
- `protocol_binding.observed_peak_temperature`
- `protocol_binding.voltage_window`
- `retrieval_context.same_vehicle_hits`
- `retrieval_context.top_support_window`
- `soh_change_event.current_soh`
- `soh_change_event.delta_capacity_soh`
- `soh_change_event.previous_soh`

## Appendix B: Mechanism-Model Details
- Capacity SOH: `Random Forest regression on compensated features`
- Energy: `Trapezoidal V*I integration over charging segment` (1153.39 Wh / 1249.43 Wh)
- R_int: `0.41 mΩ` via `delta_V/delta_I during CC phase (cell imbalance / mean current)`
- Fade rate: `-0.6814 %/10k km` via `Linear regression of capacity vs mileage across fleet`

## Appendix C: Historical Evidence Window
- Window ID: `W_2019_07_27_01`
- Time Range: `2019-07-27T04:58:12` to `2019-07-27T05:19:22`
- Role: most influential historical evidence window for this assessment
- Feature-Level Attribution Confidence: `1.0` (distinct from report-level `MEDIUM`)
- Ranking Criteria: Features are ranked by counterfactual sensitivity: for each feature, SOH is re-predicted with the feature set to its population mean; the feature whose removal causes the largest SOH change is the dominant attributed feature. Attribution confidence is determined by perturbation robustness (consistency of effect direction across +/- 0.25 and +/- 0.5 std perturbations).

## Appendix D: Retrieval Context
- Embed Model: `perplexity-ai/pplx-embed-context-v1-0.6b`
- Same-Vehicle Hits: `3`
- Cross-Vehicle Hits: `2`
- Retrieval Confidence: `LOW`
- Top Support: `hist_15_86` (similarity: `0.5563`, role: `same_vehicle`)
- Notes: Retrieved 5 items in 8.47s

## Appendix E: Policy Context
- Jurisdiction: `Australia`
- Domains Queried: `warranty_support, consumer_disclosure`
- Total Hits: `5`
- Retrieval Confidence: `MEDIUM`
- Retrieval Model: `perplexity-ai/pplx-embed-context-v1-0.6b`

Hit 1: Australian Consumer Law (Competition and Consumer Act 2010, Schedule 2)
- Citation: s271
- Source: https://www.legislation.gov.au/C2004A00109/2022-07-01/text
- Effective / Version: 2010-01-01 / N/A
- Accessed: 2026-03-26
- Similarity: 0.5475
- Excerpt: "Section 271 of the Australian Consumer Law provides that if a consumer is entitled to recover damages from a supplier because of a failure to comply with a guarantee under Subdivision A of Division 1 ..."

Hit 2: Australian Consumer Law (Competition and Consumer Act 2010, Schedule 2)
- Citation: s56
- Source: https://www.legislation.gov.au/C2004A00109/2022-07-01/text
- Effective / Version: 2010-01-01 / N/A
- Accessed: 2026-03-26
- Similarity: 0.5206
- Excerpt: "Section 56 of the Australian Consumer Law provides that if goods are supplied by description to a consumer, there is a guarantee that the goods correspond with the description. A supply of goods is no..."

Hit 3: Australian Consumer Law (Competition and Consumer Act 2010, Schedule 2)
- Citation: s54
- Source: https://www.legislation.gov.au/C2004A00109/2022-07-01/text
- Effective / Version: 2010-01-01 / N/A
- Accessed: 2026-03-26
- Similarity: 0.5166
- Excerpt: "Section 54 of the Australian Consumer Law provides that goods supplied to a consumer must be of acceptable quality. Goods are of acceptable quality if they are fit for all the purposes for which goods..."

**Disclaimer**: The retrieved policy context is advisory and does not constitute a legal determination. Human review is required for warranty, liability, and enforcement-facing conclusions.

## Appendix F: Compliance Gaps
- **GAP_001**: `bms_software_version` is `unavailable` (severity: MEDIUM, blocks: warranty_attribution)
  - Next step: Obtain BMS software version before making warranty-relevant attribution statements.
- **GAP_002**: `balancing_state` is `unavailable` (severity: MEDIUM, blocks: warranty_attribution)
  - Next step: Obtain cell balancing state data before warranty-level decision making.

