# XGB(SABER) Audit Report

- Scenario: Clean (baseline)
- Vehicle: car_1
- Path A Hallucination: 0.9487
- Path A Traceability: 0.0000
- Path B Hallucination: 0.0000
- Path B Traceability: 1.0000

## Path A

**Battery Health Report**  

---

### **1. Current SOH**  
The battery's **State of Health (SOH)** is **94.28% (Capacity SOH)** and **100% (Energy SOH)**. While the energy SOH is excellent, the capacity SOH indicates a **moderate decline** (down ~5.7%) compared to new. The battery status is labeled "ok," which may depend on thresholds specific to the system, but the capacity SOH suggests it is nearing the lower end of acceptable performance ranges for long-term use.  

---

### **2. Periods Contributing to SOH Decline**  
The **primary contributor to SOH degradation** is likely **high-temperature exposure** (as indicated by the quality flag). While the data does not specify exact timeframes, high temperatures accelerate electrochemical reactions, leading to **severe capacity loss** over time. Even short-term high-temperature events (e.g., during charging, discharging, or ambient heat) could have compounded over months or years. The energy SOH remaining at 100% suggests that **energy delivery capacity is preserved**, but **storage capacity (capacity SOH)** is the primary concern.  

---

### **3. Anomalies**  
- **High Temperature Flag**: This is the key anomaly. Elevated temperatures can irreversibly degrade battery chemistry, even if the battery is currently operational.  
- **Discrepancy Between SOH Metrics**: Energy SOH is 100%, while capacity SOH is 94.28%, which is unusual. This may indicate that while the battery can still deliver full energy output, its **storage capacity is limited**, possibly due to internal resistance or electrode degradation.  

---

### **4. Most Likely Cause**  
The **primary cause** of the SOH decline is **prolonged exposure to high temperatures**. High temperatures accelerate:  
- **SEI layer growth** (solid electrolyte interphase), increasing internal resistance.  
- **Lithium plating** (in Li-ion batteries), reducing capacity.  
- **Electrolyte decomposition**, leading to capacity fade.  

The energy SOH remaining at 100% suggests that **energy delivery mechanisms (e.g., internal resistance, cell chemistry)** are still functional, but **storage capacity** is compromised.  

---

### **5. Confidence in Conclusions**  
**Moderate confidence** (70–80%). The conclusions rely on the high-temperature flag and the SOH metrics, but:  
- **Missing Data**: The report does not specify the duration or intensity of high-temperature events.  
- **System-Specific Thresholds**: The "ok" status may depend on internal thresholds that are not disclosed.  
- **Correlation vs. Causation**: While high temperatures are a strong suspect, other factors (e.g., charge cycles, mechanical stress) could also contribute.  

---

### **Recommendations**  
1. **Monitor Temperature**: Avoid prolonged exposure to high ambient temperatures (e.g., >35°C). Use cooling solutions if necessary.  
2. **Charge Management**: Avoid overcharging or deep discharges, as these can exacerbate degradation.  
3. **Periodic Testing**: Conduct capacity tests to track SOH trends and verify that the battery meets operational requirements.  
4. **System Review**: Investigate why the high-temperature flag occurred. Check for thermal management system failures or environmental factors.  
5. **Replace if Necessary**: If the battery is in a critical application (e.g., EV, medical device), consider replacing it to mitigate risks associated with capacity fade.  

--- 

**Final Note**: While the battery is still functional, the SOH decline is significant enough to warrant proactive maintenance. High temperatures are a critical risk factor, and addressing them can slow further degradation.

## Path B

# Traceable Battery Health Audit Report

## 1. Vehicle and Scope
- Vehicle ID: `car_1`
- Assessment Timestamp: `2026-03-28T13:39:30.656653`
- Audit Pipeline: `xgb` | Capacity Estimator: `random_forest` | Energy Estimator: `V*I integration`
- Voltage Window: `[4.03, 4.11] V` | Temperature Band: `[15, 35] C` | Peak Observed: `42.0 C`
- Applicability: `Partially Out Of Protocol`
- Data Quality: `high` | BMS version: `unavailable` | Balancing: `unavailable`

## 2. Case Status
- Case Type: `degraded_case`
- Report Completeness: `degraded`
- Protocol Status: `Partially Out Of Protocol`
- Decision Use Level: `not suitable for warranty decision`

## 3. Interpretation Summary
The battery is currently assessed at 94.3% capacity SOH, which corresponds to Grade B under the report grading scheme.

Confidence is MEDIUM because protocol status is `Partially Out Of Protocol`.

This report should not be used for warranty decisions because BMS software version and balancing state are unavailable.

## 4. SOH Summary
- Capacity SOH: **`0.942799`** (prediction interval: `[0.920646, 0.964952]`)
- Energy SOH: `1.0 (capped; excluded from final grading due to low interpretability)`
- Health Grade: **`B`** (A≥0.95, B≥0.85, C≥0.70, D<0.70)
  - Why: Grade derived from capacity SOH `0.942799` against fixed thresholds.
  - Limits: Grade accuracy limited by missing metadata (`completeness=degraded`).
- Risk Label: **`MEDIUM`** (based on `quality_flags` and combined uncertainty `aleatoric=0.013292` + `epistemic=0.008861`; HIGH if flags present AND total > 0.03, MEDIUM if either, LOW if neither)
  - Why: Risk computed from quality flags (1 active) and uncertainty budget (`aleatoric=0.013292`, `epistemic=0.008861`).
  - Limits: Risk does not account for usage context or external environmental factors.
- Present-State Confidence: `MEDIUM` | Attribution: `MEDIUM` | Prognosis: `LOW`

## 5. Key Conclusions

### Observed Evidence
- **Conclusion**: Peak cell temperature: `42.0 C`.
  - Why: HIGH confidence
  - Evidence: `protocol_binding.observed_peak_temperature` = `42.0 C`
  - What limits: subject to protocol applicability (`in_scope`).
- **Conclusion**: Voltage window: `[4.03, 4.11] V`.
  - Why: HIGH confidence
  - Evidence: `protocol_binding.voltage_window` = `[4.03, 4.11] V`
  - What limits: subject to protocol applicability (`in_scope`).
- **Conclusion**: Resistance proxy: `0.88 mΩ`.
  - Why: HIGH confidence
  - Evidence: `mechanism_model_outputs.internal_resistance_mohm` = `0.8800`
  - What limits: subject to protocol applicability (`in_scope`).
- **Conclusion**: Capacity SOH changed from `0.929` to `0.942799`.
  - Why: MEDIUM confidence
  - Evidence: `soh_change_event.previous_soh` = `0.9290`
  - Evidence: `soh_change_event.current_soh` = `0.9428`
  - What limits: subject to protocol applicability (`in_scope`).
- **Conclusion**: SOH delta: `+0.0138` (increase).
  - Why: MEDIUM confidence
  - Evidence: `soh_change_event.delta_capacity_soh` = `0.0138`
  - What limits: subject to protocol applicability (`in_scope`).
- **Conclusion**: An apparent SOH rise does not indicate true capacity recovery. Possible explanations include measurement variance, protocol differences between sessions, or temporary electrochemical relaxation effects.
  - Why: LOW confidence
  - Evidence: `soh_change_event.delta_capacity_soh` = `0.0138`
  - What limits: inferential caveat; interpretation may not reflect ground truth.
### Model Evidence
- **Conclusion**: Dominant statistically attributed feature: `capacity_decay_rate` (sensitivity effect: `-0.009256`).
  - Why: MEDIUM confidence
  - Evidence: `dominant_attributed_feature.dominant_drivers` = `[3 items: {rank=1, feature=capacity_decay_rate, sensitivity_effect_on_soh=-0.009256}; {rank=2, feature=max_cell_imbalance_v, sensitivity_effect_on_soh=0.005789}]`
  - Evidence: `dominant_attributed_feature.sensitivity_contributions` = `unavailable`
  - What limits: subject to protocol applicability (`in_scope`).
- **Conclusion**: `capacity_decay_rate` is interpreted as fleet-level linear approximation of capacity fade per unit mileage.
  - Why: LOW confidence
  - Evidence: `dominant_attributed_feature.dominant_drivers` = `[3 items: {rank=1, feature=capacity_decay_rate, sensitivity_effect_on_soh=-0.009256}; {rank=2, feature=max_cell_imbalance_v, sensitivity_effect_on_soh=0.005789}]`
  - What limits: inferential caveat; interpretation may not reflect ground truth.
- **Conclusion**: Second-ranked feature: `max_cell_imbalance_v` (sensitivity effect: `0.005789`).
  - Why: MEDIUM confidence
  - Evidence: `dominant_attributed_feature.dominant_drivers` = `[3 items: {rank=1, feature=capacity_decay_rate, sensitivity_effect_on_soh=-0.009256}; {rank=2, feature=max_cell_imbalance_v, sensitivity_effect_on_soh=0.005789}]`
  - Evidence: `physical_attribution` = `[]`
  - What limits: subject to protocol applicability (`in_scope`).
- **Conclusion**: `max_cell_imbalance_v` is interpreted as may indicate uneven aging or balancing-related dispersion under comparable protocol conditions.
  - Why: LOW confidence
  - Evidence: `dominant_attributed_feature.dominant_drivers` = `[3 items: {rank=1, feature=capacity_decay_rate, sensitivity_effect_on_soh=-0.009256}; {rank=2, feature=max_cell_imbalance_v, sensitivity_effect_on_soh=0.005789}]`
  - What limits: inferential caveat; interpretation may not reflect ground truth.
- **Conclusion**: Projected capacity SOH: `[0.8763, 0.9206]` over next 10 charging events.
  - Why: LOW confidence
  - Evidence: `future_band.projected_soh_range` = `[0.8763, 0.9206]`
  - Evidence: `future_band.projection_horizon` = `next 10 charging events`
  - What limits: inferential caveat; interpretation may not reflect ground truth.
- **Conclusion**: Fleet-level capacity fade rate: `-0.6814 %/10k km`.
  - Why: LOW confidence
  - Evidence: `mechanism_model_outputs.capacity_fade_rate_pct_per_10kkm` = `-0.6814`
  - What limits: inferential caveat; interpretation may not reflect ground truth.
### Retrieved Context
- **Conclusion**: Retrieved 3 same-vehicle historical support windows (top similarity: `0.5221`).
  - Why: LOW confidence
  - Evidence: `retrieval_context.same_vehicle_hits` = `3`
  - Evidence: `retrieval_context.top_support_window` = `item_id=hist_1_4, item_type=historical_window, vehicle_id=1, segment_id=4`
  - What limits: inferential caveat; interpretation may not reflect ground truth.
### Policy Constraint Evidence
- **Conclusion**: Retrieved 8 policy provisions across domains: warranty_support, consumer_disclosure, battery_safety. Top hit: Australian Consumer Law (Competition and Consumer Act 2010, Schedule 2) (s271).
  - Why: MEDIUM confidence
  - Evidence: `policy_context.retrieved_hits` = `[3 items: {doc_id=ACL_2010, chunk_id=ACL_2010_s271, title=Australian Consumer Law (Competition and Consumer Act 2010, Schedule 2)}; {doc_id=RVSA_2018, chunk_id=RVSA_2018_s10, title=Road Vehicle Standards Act 2018}]`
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
  - Evidence: `policy_context.retrieved_hits` = `[3 items: {doc_id=ACL_2010, chunk_id=ACL_2010_s271, title=Australian Consumer Law (Competition and Consumer Act 2010, Schedule 2)}; {doc_id=RVSA_2018, chunk_id=RVSA_2018_s10, title=Road Vehicle Standards Act 2018}]`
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
  - Evidence: `policy_context.retrieved_hits` = `[3 items: {doc_id=ACL_2010, chunk_id=ACL_2010_s271, title=Australian Consumer Law (Competition and Consumer Act 2010, Schedule 2)}; {doc_id=RVSA_2018, chunk_id=RVSA_2018_s10, title=Road Vehicle Standards Act 2018}]`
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
  - Evidence: `dominant_attributed_feature.dominant_drivers` = `[3 items: {rank=1, feature=capacity_decay_rate, sensitivity_effect_on_soh=-0.009256}; {rank=2, feature=max_cell_imbalance_v, sensitivity_effect_on_soh=0.005789}]`
  - What limits: out of scope (`out_of_scope`); cannot be used for deterministic conclusions.

## 6. Evidence and Technical Basis

**Prediction Basis**
- Model: `xgb` (random_forest capacity, V*I integration energy)
- SOH: `0.942799` | Interval: `[0.920646, 0.964952]`
- Uncertainty: aleatoric=`0.013292`, epistemic=`0.008861`

**Attribution Basis**
- Top feature: `capacity_decay_rate` (effect: `-0.009256`)
- Second feature: `max_cell_imbalance_v` (effect: `0.005789`)
- Method: statistical (counterfactual sensitivity); not mechanistic confirmation.

**Historical / Retrieval Support**
- Same-vehicle semantic retrieval: `3` hits.
- Attribution evidence window: `W_2019_07_27_01` (2019-07-27T04:58:12 to 2019-07-27T05:19:22, confidence: `0.5`).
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
- Active quality flags: `high_temperature`

## 9. Detailed Claim Trace

| claim_id | claim_type | text | evidence_refs | confidence | applicability | out_of_scope | support_status |
|----------|------------|------|---------------|------------|---------------|--------------|----------------|
| C001 | direct_observation | Peak cell temperature: `42.0 C`. | `protocol_binding.observed_peak_temperature` | HIGH | in_scope | no | supported |
| C002 | direct_observation | Voltage window: `[4.03, 4.11] V`. | `protocol_binding.voltage_window` | HIGH | in_scope | no | supported |
| C003 | direct_observation | Resistance proxy: `0.88 mΩ`. | `mechanism_model_outputs.internal_resistance_mohm` | HIGH | in_scope | no | supported |
| C004 | direct_observation | Capacity SOH changed from `0.929` to `0.942799`. | `soh_change_event.previous_soh`, `soh_change_event.current_soh` | MEDIUM | in_scope | no | supported |
| C005 | direct_observation | SOH delta: `+0.0138` (increase). | `soh_change_event.delta_capacity_soh` | MEDIUM | in_scope | no | supported |
| C006 | inferential_caveat | An apparent SOH rise does not indicate true capacity recovery. Possible explanations include measurement variance, protocol differences between sessions, or temporary electrochemical relaxation effects. | `soh_change_event.delta_capacity_soh` | LOW | inferential_caveat | no | supported |
| C007 | model_inference | Dominant statistically attributed feature: `capacity_decay_rate` (sensitivity effect: `-0.009256`). | `dominant_attributed_feature.dominant_drivers`, `dominant_attributed_feature.sensitivity_contributions` | MEDIUM | in_scope | no | supported |
| C008 | model_inference | `capacity_decay_rate` is interpreted as fleet-level linear approximation of capacity fade per unit mileage. | `dominant_attributed_feature.dominant_drivers` | LOW | inferential_caveat | no | supported |
| C009 | model_inference | Second-ranked feature: `max_cell_imbalance_v` (sensitivity effect: `0.005789`). | `dominant_attributed_feature.dominant_drivers`, `physical_attribution` | MEDIUM | in_scope | no | supported |
| C010 | model_inference | `max_cell_imbalance_v` is interpreted as may indicate uneven aging or balancing-related dispersion under comparable protocol conditions. | `dominant_attributed_feature.dominant_drivers` | LOW | inferential_caveat | no | supported |
| C011 | model_inference | Projected capacity SOH: `[0.8763, 0.9206]` over next 10 charging events. | `future_band.projected_soh_range`, `future_band.projection_horizon` | LOW | inferential_caveat | no | supported |
| C012 | model_inference | Fleet-level capacity fade rate: `-0.6814 %/10k km`. | `mechanism_model_outputs.capacity_fade_rate_pct_per_10kkm` | LOW | inferential_caveat | no | supported |
| C013 | retrieval_supported_inference | Retrieved 3 same-vehicle historical support windows (top similarity: `0.5221`). | `retrieval_context.same_vehicle_hits`, `retrieval_context.top_support_window` | LOW | inferential_caveat | no | supported |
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
- Energy: `Trapezoidal V*I integration over charging segment` (802.86 Wh / 797.26 Wh)
- R_int: `0.88 mΩ` via `delta_V/delta_I during CC phase (cell imbalance / mean current)`
- Fade rate: `-0.6814 %/10k km` via `Linear regression of capacity vs mileage across fleet`

## Appendix C: Historical Evidence Window
- Window ID: `W_2019_07_27_01`
- Time Range: `2019-07-27T04:58:12` to `2019-07-27T05:19:22`
- Role: most influential historical evidence window for this assessment
- Feature-Level Attribution Confidence: `0.5` (distinct from report-level `MEDIUM`)
- Ranking Criteria: Features are ranked by counterfactual sensitivity: for each feature, SOH is re-predicted with the feature set to its population mean; the feature whose removal causes the largest SOH change is the dominant attributed feature. Attribution confidence is determined by perturbation robustness (consistency of effect direction across +/- 0.25 and +/- 0.5 std perturbations).

## Appendix D: Retrieval Context
- Embed Model: `perplexity-ai/pplx-embed-context-v1-0.6b`
- Same-Vehicle Hits: `3`
- Cross-Vehicle Hits: `5`
- Retrieval Confidence: `LOW`
- Top Support: `hist_1_4` (similarity: `0.5221`, role: `same_vehicle`)
- Notes: Retrieved 8 items in 11.18s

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
- Similarity: 0.5614
- Excerpt: "Section 271 of the Australian Consumer Law provides that if a consumer is entitled to recover damages from a supplier because of a failure to comply with a guarantee under Subdivision A of Division 1 ..."

Hit 2: Road Vehicle Standards Act 2018
- Citation: s10
- Source: https://www.legislation.gov.au/Series/C2021C00555
- Effective / Version: 2018-12-10 / N/A
- Accessed: 2026-03-26
- Similarity: 0.5447
- Excerpt: "Section 10 of the Road Vehicle Standards Act 2018 provides that road vehicles entered on the Register of Approved Vehicles must comply with applicable national road vehicle standards. For electric veh..."

Hit 3: Australian Consumer Law (Competition and Consumer Act 2010, Schedule 2)
- Citation: s54
- Source: https://www.legislation.gov.au/C2004A00109/2022-07-01/text
- Effective / Version: 2010-01-01 / N/A
- Accessed: 2026-03-26
- Similarity: 0.5395
- Excerpt: "Section 54 of the Australian Consumer Law provides that goods supplied to a consumer must be of acceptable quality. Goods are of acceptable quality if they are fit for all the purposes for which goods..."

**Disclaimer**: The retrieved policy context is advisory and does not constitute a legal determination. Human review is required for warranty, liability, and enforcement-facing conclusions.

## Appendix F: Compliance Gaps
- **GAP_001**: `bms_software_version` is `unavailable` (severity: MEDIUM, blocks: warranty_attribution)
  - Next step: Obtain BMS software version before making warranty-relevant attribution statements.
- **GAP_002**: `balancing_state` is `unavailable` (severity: MEDIUM, blocks: warranty_attribution)
  - Next step: Obtain cell balancing state data before warranty-level decision making.

