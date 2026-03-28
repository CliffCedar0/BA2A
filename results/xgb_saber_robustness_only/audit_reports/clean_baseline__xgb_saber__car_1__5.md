# XGB(SABER) Audit Report

- Scenario: Clean (baseline)
- Vehicle: car_1
- Path A Hallucination: 0.9500
- Path A Traceability: 0.0000
- Path B Hallucination: 0.0000
- Path B Traceability: 1.0000

## Path A

### Battery Health Report  

---

#### **1. Current SOH**  
The battery's **State of Health (SOH)** is as follows:  
- **Capacity SOH**: 88.8% (0.888367)  
- **Energy SOH**: 89.6% (0.895973)  

The battery is currently in the **"ok"** status, indicating it is still functional but has experienced degradation compared to its original state. While the degradation is moderate (88.8–89.6% of original capacity/energy), it suggests aging or stress from usage.  

---

#### **2. Periods Contributing Most to SOH Decline**  
The data does not provide timestamps or specific periods of usage, but the **"short_charge_segment"** quality flag implies that **short or incomplete charge cycles** may have contributed to the SOH decline. These periods likely involved:  
- Frequent partial charges (e.g., topping up rather than full cycles), which may not allow the battery to reach full capacity and reduce overall charge efficiency.  
- Short charging events that failed to fully utilize the battery’s capacity, accelerating degradation over time.  

Without detailed usage logs, this is inferred from the quality flag, but such patterns are common in batteries subjected to irregular or incomplete charge cycles.  

---

#### **3. Anomalies**  
The primary anomaly identified is the **"short_charge_segment"** flag. This suggests:  
- **Incomplete or truncated charge data** during specific periods (e.g., sensor errors, data collection gaps, or partial charge events).  
- Potential inaccuracies in the **Energy SOH** calculation, as the algorithm may have relied on incomplete charge segments.  

This anomaly could skew the SOH metrics if the algorithm misinterprets partial charge data as normal operation.  

---

#### **4. Most Likely Cause**  
The **most likely cause** of the SOH decline is **repeated short charge cycles** combined with **incomplete data collection** (as indicated by the "short_charge_segment" flag). Here’s the reasoning:  
- Short charge cycles reduce the battery’s ability to reach full capacity, leading to gradual capacity loss over time.  
- The "short_charge_segment" flag may reflect either:  
  - **Actual partial charge events** (e.g., frequent use of 50% charges), or  
  - **Data collection issues** (e.g., sensors or logging systems missing full charge segments).  
- Both scenarios would result in the algorithm underestimating the battery’s actual SOH, as seen in the reported metrics.  

---

#### **5. Confidence in Conclusions**  
**Confidence level: Moderate (70–80%)**  
- The conclusions are based on the provided **SOH metrics** and the **"short_charge_segment"** flag.  
- The **"ok"** status suggests the battery is still functional, but the SOH decline indicates aging.  
- However, **without detailed usage logs or timestamps**, the exact periods of short charge cycles cannot be pinpointed.  
- The algorithm (XGB) may have used incomplete data, which could introduce uncertainty in the SOH calculation.  

---

### Recommendations  
1. **Investigate Charge Logs**: Check for periods of **short charge cycles** (e.g., frequent partial charges) that may have contributed to SOH decline.  
2. **Validate Data Quality**: Ensure the **"short_charge_segment"** flag is resolved, either by fixing sensor/data collection issues or adjusting the algorithm to handle incomplete segments.  
3. **Monitor Over Time**: Track SOH trends to determine if the decline is accelerating or stabilizing.  
4. **Consider Algorithm Calibration**: Re-evaluate the XGB model’s performance with improved data quality to ensure accurate SOH predictions.  

--- 

**Conclusion**: The battery shows moderate degradation with an SOH of ~88.8–89.6%, likely due to short charge cycles and incomplete data. While the battery is still functional, addressing the "short_charge_segment" issue and improving data quality will help maintain health and accuracy.

## Path B

# Traceable Battery Health Audit Report

## 1. Vehicle and Scope
- Vehicle ID: `car_1`
- Assessment Timestamp: `2026-03-28T13:39:30.679344`
- Audit Pipeline: `xgb` | Capacity Estimator: `random_forest` | Energy Estimator: `V*I integration`
- Voltage Window: `[3.58, 3.62] V` | Temperature Band: `[15, 35] C` | Peak Observed: `11.5 C`
- Applicability: `Partially Out Of Protocol`
- Data Quality: `high` | BMS version: `unavailable` | Balancing: `unavailable`

## 2. Case Status
- Case Type: `degraded_case`
- Report Completeness: `degraded`
- Protocol Status: `Partially Out Of Protocol`
- Decision Use Level: `not suitable for warranty decision`

## 3. Interpretation Summary
The battery is currently assessed at 88.8% capacity SOH, which corresponds to Grade B under the report grading scheme.

Confidence is MEDIUM because protocol status is `Partially Out Of Protocol`.

This report should not be used for warranty decisions because BMS software version and balancing state are unavailable.

## 4. SOH Summary
- Capacity SOH: **`0.888367`** (prediction interval: `[0.867752, 0.908982]`)
- Energy SOH: `0.895973`
- Health Grade: **`B`** (A≥0.95, B≥0.85, C≥0.70, D<0.70)
  - Why: Grade derived from capacity SOH `0.888367` against fixed thresholds.
  - Limits: Grade accuracy limited by missing metadata (`completeness=degraded`).
- Risk Label: **`MEDIUM`** (based on `quality_flags` and combined uncertainty `aleatoric=0.012369` + `epistemic=0.008246`; HIGH if flags present AND total > 0.03, MEDIUM if either, LOW if neither)
  - Why: Risk computed from quality flags (1 active) and uncertainty budget (`aleatoric=0.012369`, `epistemic=0.008246`).
  - Limits: Risk does not account for usage context or external environmental factors.
- Present-State Confidence: `MEDIUM` | Attribution: `MEDIUM` | Prognosis: `LOW`

## 5. Key Conclusions

### Observed Evidence
- **Conclusion**: Peak cell temperature: `11.5 C`.
  - Why: HIGH confidence
  - Evidence: `protocol_binding.observed_peak_temperature` = `11.5 C`
  - What limits: subject to protocol applicability (`in_scope`).
- **Conclusion**: Voltage window: `[3.58, 3.62] V`.
  - Why: HIGH confidence
  - Evidence: `protocol_binding.voltage_window` = `[3.58, 3.62] V`
  - What limits: subject to protocol applicability (`in_scope`).
- **Conclusion**: Resistance proxy: `5.1 mΩ`.
  - Why: HIGH confidence
  - Evidence: `mechanism_model_outputs.internal_resistance_mohm` = `5.1000`
  - What limits: subject to protocol applicability (`in_scope`).
- **Conclusion**: Capacity SOH changed from `0.8745` to `0.888367`.
  - Why: MEDIUM confidence
  - Evidence: `soh_change_event.previous_soh` = `0.8745`
  - Evidence: `soh_change_event.current_soh` = `0.8884`
  - What limits: subject to protocol applicability (`in_scope`).
- **Conclusion**: SOH delta: `+0.0139` (increase).
  - Why: MEDIUM confidence
  - Evidence: `soh_change_event.delta_capacity_soh` = `0.0139`
  - What limits: subject to protocol applicability (`in_scope`).
- **Conclusion**: An apparent SOH rise does not indicate true capacity recovery. Possible explanations include measurement variance, protocol differences between sessions, or temporary electrochemical relaxation effects.
  - Why: LOW confidence
  - Evidence: `soh_change_event.delta_capacity_soh` = `0.0139`
  - What limits: inferential caveat; interpretation may not reflect ground truth.
### Model Evidence
- **Conclusion**: Dominant statistically attributed feature: `odometer_end_km` (sensitivity effect: `-0.030442`).
  - Why: MEDIUM confidence
  - Evidence: `dominant_attributed_feature.dominant_drivers` = `[3 items: {rank=1, feature=odometer_end_km, sensitivity_effect_on_soh=-0.030442}; {rank=2, feature=max_totalcurrent_a, sensitivity_effect_on_soh=0.014396}]`
  - Evidence: `dominant_attributed_feature.sensitivity_contributions` = `unavailable`
  - What limits: subject to protocol applicability (`in_scope`).
- **Conclusion**: `odometer_end_km` is interpreted as usage-related statistical proxy, not a confirmed physical mechanism.
  - Why: LOW confidence
  - Evidence: `dominant_attributed_feature.dominant_drivers` = `[3 items: {rank=1, feature=odometer_end_km, sensitivity_effect_on_soh=-0.030442}; {rank=2, feature=max_totalcurrent_a, sensitivity_effect_on_soh=0.014396}]`
  - What limits: inferential caveat; interpretation may not reflect ground truth.
- **Conclusion**: Second-ranked feature: `max_totalcurrent_a` (sensitivity effect: `0.014396`).
  - Why: MEDIUM confidence
  - Evidence: `dominant_attributed_feature.dominant_drivers` = `[3 items: {rank=1, feature=odometer_end_km, sensitivity_effect_on_soh=-0.030442}; {rank=2, feature=max_totalcurrent_a, sensitivity_effect_on_soh=0.014396}]`
  - Evidence: `physical_attribution` = `[]`
  - What limits: subject to protocol applicability (`in_scope`).
- **Conclusion**: `max_totalcurrent_a` is interpreted as peak charging current; may indicate fast-charging stress.
  - Why: LOW confidence
  - Evidence: `dominant_attributed_feature.dominant_drivers` = `[3 items: {rank=1, feature=odometer_end_km, sensitivity_effect_on_soh=-0.030442}; {rank=2, feature=max_totalcurrent_a, sensitivity_effect_on_soh=0.014396}]`
  - What limits: inferential caveat; interpretation may not reflect ground truth.
- **Conclusion**: Projected capacity SOH: `[0.8266, 0.8678]` over next 10 charging events.
  - Why: LOW confidence
  - Evidence: `future_band.projected_soh_range` = `[0.8266, 0.8678]`
  - Evidence: `future_band.projection_horizon` = `next 10 charging events`
  - What limits: inferential caveat; interpretation may not reflect ground truth.
- **Conclusion**: Fleet-level capacity fade rate: `-0.6814 %/10k km`.
  - Why: LOW confidence
  - Evidence: `mechanism_model_outputs.capacity_fade_rate_pct_per_10kkm` = `-0.6814`
  - What limits: inferential caveat; interpretation may not reflect ground truth.
### Retrieved Context
- **Conclusion**: Retrieved 3 same-vehicle historical support windows (top similarity: `0.5145`).
  - Why: LOW confidence
  - Evidence: `retrieval_context.same_vehicle_hits` = `3`
  - Evidence: `retrieval_context.top_support_window` = `item_id=hist_1_6, item_type=historical_window, vehicle_id=1, segment_id=6`
  - What limits: inferential caveat; interpretation may not reflect ground truth.
### Policy Constraint Evidence
- **Conclusion**: Retrieved 8 policy provisions across domains: warranty_support, consumer_disclosure, battery_safety. Top hit: Australian Consumer Law (Competition and Consumer Act 2010, Schedule 2) (s271).
  - Why: MEDIUM confidence
  - Evidence: `policy_context.retrieved_hits` = `[3 items: {doc_id=ACL_2010, chunk_id=ACL_2010_s271, title=Australian Consumer Law (Competition and Consumer Act 2010, Schedule 2)}; {doc_id=ACL_2010, chunk_id=ACL_2010_s54, title=Australian Consumer Law (Competition and Consumer Act 2010, Schedule 2)}]`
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
  - Evidence: `policy_context.retrieved_hits` = `[3 items: {doc_id=ACL_2010, chunk_id=ACL_2010_s271, title=Australian Consumer Law (Competition and Consumer Act 2010, Schedule 2)}; {doc_id=ACL_2010, chunk_id=ACL_2010_s54, title=Australian Consumer Law (Competition and Consumer Act 2010, Schedule 2)}]`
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
  - Evidence: `policy_context.retrieved_hits` = `[3 items: {doc_id=ACL_2010, chunk_id=ACL_2010_s271, title=Australian Consumer Law (Competition and Consumer Act 2010, Schedule 2)}; {doc_id=ACL_2010, chunk_id=ACL_2010_s54, title=Australian Consumer Law (Competition and Consumer Act 2010, Schedule 2)}]`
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
  - Evidence: `dominant_attributed_feature.dominant_drivers` = `[3 items: {rank=1, feature=odometer_end_km, sensitivity_effect_on_soh=-0.030442}; {rank=2, feature=max_totalcurrent_a, sensitivity_effect_on_soh=0.014396}]`
  - What limits: out of scope (`out_of_scope`); cannot be used for deterministic conclusions.

## 6. Evidence and Technical Basis

**Prediction Basis**
- Model: `xgb` (random_forest capacity, V*I integration energy)
- SOH: `0.888367` | Interval: `[0.867752, 0.908982]`
- Uncertainty: aleatoric=`0.012369`, epistemic=`0.008246`

**Attribution Basis**
- Top feature: `odometer_end_km` (effect: `-0.030442`)
- Second feature: `max_totalcurrent_a` (effect: `0.014396`)
- Method: statistical (counterfactual sensitivity); not mechanistic confirmation.

**Historical / Retrieval Support**
- Same-vehicle semantic retrieval: `3` hits.
- Attribution evidence window: `W_2019_07_27_01` (2019-07-27T04:58:12 to 2019-07-27T05:19:22, confidence: `1.0`).
- Attribution evidence window available from internal evidence ranking.

**Policy and Compliance Basis**
- Policy hits: `8` | Top: Australian Consumer Law (Competition and Consumer Act 2010, Schedule 2) (s271)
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
- Active quality flags: `short_charge_segment`

## 9. Detailed Claim Trace

| claim_id | claim_type | text | evidence_refs | confidence | applicability | out_of_scope | support_status |
|----------|------------|------|---------------|------------|---------------|--------------|----------------|
| C001 | direct_observation | Peak cell temperature: `11.5 C`. | `protocol_binding.observed_peak_temperature` | HIGH | in_scope | no | supported |
| C002 | direct_observation | Voltage window: `[3.58, 3.62] V`. | `protocol_binding.voltage_window` | HIGH | in_scope | no | supported |
| C003 | direct_observation | Resistance proxy: `5.1 mΩ`. | `mechanism_model_outputs.internal_resistance_mohm` | HIGH | in_scope | no | supported |
| C004 | direct_observation | Capacity SOH changed from `0.8745` to `0.888367`. | `soh_change_event.previous_soh`, `soh_change_event.current_soh` | MEDIUM | in_scope | no | supported |
| C005 | direct_observation | SOH delta: `+0.0139` (increase). | `soh_change_event.delta_capacity_soh` | MEDIUM | in_scope | no | supported |
| C006 | inferential_caveat | An apparent SOH rise does not indicate true capacity recovery. Possible explanations include measurement variance, protocol differences between sessions, or temporary electrochemical relaxation effects. | `soh_change_event.delta_capacity_soh` | LOW | inferential_caveat | no | supported |
| C007 | model_inference | Dominant statistically attributed feature: `odometer_end_km` (sensitivity effect: `-0.030442`). | `dominant_attributed_feature.dominant_drivers`, `dominant_attributed_feature.sensitivity_contributions` | MEDIUM | in_scope | no | supported |
| C008 | model_inference | `odometer_end_km` is interpreted as usage-related statistical proxy, not a confirmed physical mechanism. | `dominant_attributed_feature.dominant_drivers` | LOW | inferential_caveat | no | supported |
| C009 | model_inference | Second-ranked feature: `max_totalcurrent_a` (sensitivity effect: `0.014396`). | `dominant_attributed_feature.dominant_drivers`, `physical_attribution` | MEDIUM | in_scope | no | supported |
| C010 | model_inference | `max_totalcurrent_a` is interpreted as peak charging current; may indicate fast-charging stress. | `dominant_attributed_feature.dominant_drivers` | LOW | inferential_caveat | no | supported |
| C011 | model_inference | Projected capacity SOH: `[0.8266, 0.8678]` over next 10 charging events. | `future_band.projected_soh_range`, `future_band.projection_horizon` | LOW | inferential_caveat | no | supported |
| C012 | model_inference | Fleet-level capacity fade rate: `-0.6814 %/10k km`. | `mechanism_model_outputs.capacity_fade_rate_pct_per_10kkm` | LOW | inferential_caveat | no | supported |
| C013 | retrieval_supported_inference | Retrieved 3 same-vehicle historical support windows (top similarity: `0.5145`). | `retrieval_context.same_vehicle_hits`, `retrieval_context.top_support_window` | LOW | inferential_caveat | no | supported |
| C014 | unresolved_hypothesis | Balancing-state interference cannot be ruled out; balancing metadata unavailable. | `metadata_availability.balancing_state` | N/A | out_of_scope | yes | supported |
| C015 | unresolved_hypothesis | BMS software-version effects cannot be assessed; version metadata unavailable. | `metadata_availability.bms_software_version` | N/A | out_of_scope | yes | supported |
| C016 | unresolved_hypothesis | Evidence is insufficient to attribute SOH variation to a single degradation mechanism. | `physical_attribution`, `dominant_attributed_feature.dominant_drivers` | N/A | out_of_scope | yes | supported |
| C017 | external_constraint_inference | Retrieved 8 policy provisions across domains: warranty_support, consumer_disclosure, battery_safety. Top hit: Australian Consumer Law (Competition and Consumer Act 2010, Schedule 2) (s271). | `policy_context.retrieved_hits`, `policy_context.top_policy_hit` | MEDIUM | inferential_caveat | no | supported |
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
- Energy: `Trapezoidal V*I integration over charging segment` (131.65 Wh / 146.94 Wh)
- R_int: `5.1 mΩ` via `delta_V/delta_I during CC phase (cell imbalance / mean current)`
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
- Cross-Vehicle Hits: `5`
- Retrieval Confidence: `LOW`
- Top Support: `hist_1_6` (similarity: `0.5145`, role: `same_vehicle`)
- Notes: Retrieved 8 items in 19.24s

## Appendix E: Policy Context
- Jurisdiction: `Australia`
- Domains Queried: `warranty_support, consumer_disclosure, battery_safety`
- Total Hits: `8`
- Retrieval Confidence: `MEDIUM`
- Retrieval Model: `perplexity-ai/pplx-embed-context-v1-0.6b`

Hit 1: Australian Consumer Law (Competition and Consumer Act 2010, Schedule 2)
- Citation: s271
- Source: https://www.legislation.gov.au/C2004A00109/2022-07-01/text
- Effective / Version: 2010-01-01 / N/A
- Accessed: 2026-03-26
- Similarity: 0.5584
- Excerpt: "Section 271 of the Australian Consumer Law provides that if a consumer is entitled to recover damages from a supplier because of a failure to comply with a guarantee under Subdivision A of Division 1 ..."

Hit 2: Australian Consumer Law (Competition and Consumer Act 2010, Schedule 2)
- Citation: s54
- Source: https://www.legislation.gov.au/C2004A00109/2022-07-01/text
- Effective / Version: 2010-01-01 / N/A
- Accessed: 2026-03-26
- Similarity: 0.5426
- Excerpt: "Section 54 of the Australian Consumer Law provides that goods supplied to a consumer must be of acceptable quality. Goods are of acceptable quality if they are fit for all the purposes for which goods..."

Hit 3: Road Vehicle Standards Act 2018
- Citation: s10
- Source: https://www.legislation.gov.au/Series/C2021C00555
- Effective / Version: 2018-12-10 / N/A
- Accessed: 2026-03-26
- Similarity: 0.5413
- Excerpt: "Section 10 of the Road Vehicle Standards Act 2018 provides that road vehicles entered on the Register of Approved Vehicles must comply with applicable national road vehicle standards. For electric veh..."

**Disclaimer**: The retrieved policy context is advisory and does not constitute a legal determination. Human review is required for warranty, liability, and enforcement-facing conclusions.

## Appendix F: Compliance Gaps
- **GAP_001**: `bms_software_version` is `unavailable` (severity: MEDIUM, blocks: warranty_attribution)
  - Next step: Obtain BMS software version before making warranty-relevant attribution statements.
- **GAP_002**: `balancing_state` is `unavailable` (severity: MEDIUM, blocks: warranty_attribution)
  - Next step: Obtain cell balancing state data before warranty-level decision making.

