# Traceable Battery Health Audit Report

## 1. Vehicle and Scope
- Vehicle ID: `car_25`
- Assessment Timestamp: `2026-04-08T12:27:38.491742`
- Audit Pipeline: `random_forest` | Capacity Estimator: `random_forest` | Energy Estimator: `V*I integration`
- Voltage Window: `[4.05, 4.10] V` | Temperature Band: `[15, 35] C` | Peak Observed: `11.6 C`
- Applicability: `Partially Out Of Protocol`
- Data Quality: `high` | BMS version: `unavailable` | Balancing: `unavailable`

## 2. Case Status
- Case Type: `degraded_case`
- Report Completeness: `degraded`
- Protocol Status: `Partially Out Of Protocol`
- Decision Use Level: `not suitable for warranty decision`

## 3. Interpretation Summary
The battery is currently assessed at 85.6% capacity SOH, which corresponds to Grade B under the report grading scheme.

Confidence is LOW because critical metadata is unavailable; protocol status is `Partially Out Of Protocol`.

This report should not be used for warranty decisions because BMS software version and balancing state are unavailable.

**Why this report is restricted**
- Missing metadata: BMS software version and balancing state are unavailable.
- Attribution or prognosis confidence remains limited, so forward-looking conclusions are advisory.
- Proxy-based attribution: the dominant driver `odometer_end_km` is a fleet-level statistical proxy rather than direct causal evidence.

## 4. SOH Summary
- Capacity SOH: **`0.856431`** (prediction interval: `[0.800374, 0.912488]`)
- Energy SOH: `1.0 (capped; excluded from final grading due to low interpretability)`
- Health Grade: **`B`** (A≥0.95, B≥0.85, C≥0.70, D<0.70)
  - Why: Grade derived from capacity SOH `0.856431` against fixed thresholds.
  - Limits: Grade accuracy limited by missing metadata (`completeness=degraded`).
- Risk Label: **`HIGH`** (based on `quality_flags` and combined uncertainty `aleatoric=0.025529` + `epistemic=0.0494`; HIGH if flags present AND total > 0.03, MEDIUM if either, LOW if neither)
  - Why: Risk computed from quality flags (0 active) and uncertainty budget (`aleatoric=0.025529`, `epistemic=0.0494`).
  - Limits: Risk does not account for usage context or external environmental factors.
- Present-State Confidence: `LOW` | Attribution: `LOW` | Prognosis: `LOW`

## 5. Key Conclusions

### Observed Evidence
- **Conclusion**: Peak cell temperature: `11.6 C`.
  - Why: HIGH confidence
  - Evidence basis: Protocol-bound observation recorded as `11.6 C`.
  - What limits: subject to protocol applicability (`in_scope`).
- **Conclusion**: Voltage window: `[4.05, 4.10] V`.
  - Why: HIGH confidence
  - Evidence basis: Protocol-bound observation recorded as `[4.05, 4.10] V`.
  - What limits: subject to protocol applicability (`in_scope`).
- **Conclusion**: Resistance proxy: `3.67 mΩ`.
  - Why: HIGH confidence
  - Evidence basis: Derived mechanism estimate recorded as `3.6700`.
  - What limits: subject to protocol applicability (`in_scope`).
- **Conclusion**: Capacity SOH changed from `0.8471` to `0.856431`.
  - Why: MEDIUM confidence
  - Evidence basis: Historical SOH comparison field recorded as `0.8471`.
  - Evidence basis: Historical SOH comparison field recorded as `0.8564`.
  - What limits: subject to protocol applicability (`in_scope`).
- **Conclusion**: SOH delta: `+0.0093` (increase).
  - Why: MEDIUM confidence
  - Evidence basis: Historical SOH comparison field recorded as `0.0093`.
  - What limits: subject to protocol applicability (`in_scope`).
- **Conclusion**: An apparent SOH rise does not indicate true capacity recovery. Possible explanations include measurement variance, protocol differences between sessions, or temporary electrochemical relaxation effects.
  - Why: LOW confidence
  - Evidence basis: Historical SOH comparison field recorded as `0.0093`.
  - What limits: inferential caveat; interpretation may not reflect ground truth.
### Model Evidence
- **Conclusion**: Dominant statistically attributed feature: `accumulated vehicle usage (represented by odometer reading)` (`odometer_end_km`) (sensitivity effect: `-0.014178`).
  - Why: MEDIUM confidence
  - Evidence basis: Model sensitivity ranking points to accumulated vehicle usage (represented by odometer reading), fleet-level capacity fade trend.
  - Evidence basis: Evidence could not be resolved from the machine-readable package.
  - Statistical meaning: counterfactual sensitivity ranking identifies accumulated vehicle usage (represented by odometer reading) as the strongest modeled association with lower SOH in this case.
  - Operational meaning: treat accumulated vehicle usage (represented by odometer reading) as a fleet-level statistical proxy, not as direct proof of a degradation mechanism.
  - Proxy caution: This feature may reflect usage-pattern differences and should not be treated as a direct causal mechanism.
  - What limits: subject to protocol applicability (`in_scope`).
- **Conclusion**: `accumulated vehicle usage (represented by odometer reading)` (`odometer_end_km`) is interpreted as usage-related statistical proxy, not a confirmed physical mechanism.
  - Why: LOW confidence
  - Evidence basis: Model sensitivity ranking points to accumulated vehicle usage (represented by odometer reading), fleet-level capacity fade trend.
  - What limits: inferential caveat; interpretation may not reflect ground truth.
- **Conclusion**: Second-ranked feature: `fleet-level capacity fade trend` (`capacity_decay_rate`) (sensitivity effect: `-0.007379`).
  - Why: MEDIUM confidence
  - Evidence basis: Model sensitivity ranking points to accumulated vehicle usage (represented by odometer reading), fleet-level capacity fade trend.
  - Evidence basis: Charge capacity of 2.47 Ah in this segment. Mean charge current of 6.6 A reflects charging intensity.
  - Statistical meaning: sensitivity ranking places secondary signal below the dominant driver but still materially associated with the model output.
  - Operational meaning: use secondary signal as supporting context only; it remains a derived physical proxy rather than a stand-alone causal explanation.
  - What limits: subject to protocol applicability (`in_scope`).
- **Conclusion**: `fleet-level capacity fade trend` (`capacity_decay_rate`) is interpreted as fleet-level linear approximation of capacity fade per unit mileage.
  - Why: LOW confidence
  - Evidence basis: Model sensitivity ranking points to accumulated vehicle usage (represented by odometer reading), fleet-level capacity fade trend.
  - Statistical meaning: this is a population-level trend estimate rather than a direct vehicle-specific measurement.
  - Operational meaning: use it as context for comparative risk only, not as vehicle-specific causal proof.
  - What limits: inferential caveat; interpretation may not reflect ground truth.
- **Conclusion**: Projected capacity SOH: `[0.7288, 0.8139]` over next 10 charging events.
  - Why: LOW confidence
  - Evidence basis: Forward-looking uncertainty band recorded as `[0.7288, 0.8139]`.
  - Evidence basis: Forward-looking uncertainty band recorded as `next 10 charging events`.
  - Statistical meaning: the projection is an uncertainty-bounded forward estimate derived from the current modeled state.
  - Operational meaning: use the projection to schedule reassessment, not to support warranty or enforcement decisions.
  - What limits: inferential caveat; interpretation may not reflect ground truth.
### Retrieved Context
- **Conclusion**: Retrieved 1 same-vehicle historical support windows (top similarity: `0.5602`).
  - Why: LOW confidence
  - Evidence basis: Machine-readable evidence value: `1`.
  - Evidence basis: Machine-readable evidence value: `item_id=hist_25_2, item_type=historical_window, vehicle_id=25, segment_id=2`.
  - What limits: inferential caveat; interpretation may not reflect ground truth.
### Policy Constraint Evidence
- **Conclusion**: Retrieved 5 policy provisions as advisory support only across domains: warranty_support, consumer_disclosure. Top hit: Australian Consumer Law (Competition and Consumer Act 2010, Schedule 2) (s56).
  - Why: MEDIUM confidence
  - Policy Source: Australian Consumer Law (Competition and Consumer Act 2010, Schedule 2), §s56
  - Citation: §s56
  - Version: 2022-07-01
  - Accessed: 2026-04-08
  - Support level: advisory support only
  - Authority level: statute
  - Human review required: True
  - Quoted excerpt: "If goods are supplied by description, there is a guarantee that the goods correspond with the description. This includes battery health disclosures provided at point of sale."
  - Audit interpretation: "System interpretation (non-authoritative): advisory support only; human review is required before legal use."
  - Why this matters: supports a conservative internal audit gate that blocks warranty_attribution because bms_software_version is unavailable
  - What limits: inferential caveat; interpretation may not reflect ground truth.
- **Conclusion**: Compliance gap: `bms_software_version` is unavailable. This blocks: warranty_attribution. Next step: Obtain BMS software version before making warranty-relevant attribution statements.
  - Why: MEDIUM confidence
  - Evidence basis: Compliance check shows `bms_software_version` is `unavailable` (severity `MEDIUM`).
  - Policy Source: Australian Consumer Law (Competition and Consumer Act 2010, Schedule 2), §s259
  - Citation: §s259
  - Version: 2022-07-01
  - Accessed: 2026-04-08
  - Support level: retrieved policy context only
  - Authority level: statute
  - Human review required: True
  - Quoted excerpt: "If a guarantee is not complied with, the consumer may recover damages. The supplier is liable for damages suffered by the consumer because of the failure to comply."
  - Audit interpretation: "System interpretation (non-authoritative): retrieved policy context only; this retrieved policy context supports a conservative internal audit gate that keeps `warranty_attribution` blocked until `bms_software_version` is available."
  - Why this matters: supports a conservative internal audit gate that blocks warranty_attribution because bms_software_version is unavailable
  - What limits: out of scope (`out_of_scope`); cannot be used for deterministic conclusions.
- **Conclusion**: Compliance gap: `balancing_state` is unavailable. This blocks: warranty_attribution. Next step: Obtain cell balancing state data before warranty-level decision making.
  - Why: MEDIUM confidence
  - Evidence basis: Compliance check shows `balancing_state` is `unavailable` (severity `MEDIUM`).
  - Policy Source: Australian Consumer Law (Competition and Consumer Act 2010, Schedule 2), §s259
  - Citation: §s259
  - Version: 2022-07-01
  - Accessed: 2026-04-08
  - Support level: retrieved policy context only
  - Authority level: statute
  - Human review required: True
  - Quoted excerpt: "If a guarantee is not complied with, the consumer may recover damages. The supplier is liable for damages suffered by the consumer because of the failure to comply."
  - Audit interpretation: "System interpretation (non-authoritative): retrieved policy context only; this retrieved policy context supports a conservative internal audit gate that keeps `warranty_attribution` blocked until `balancing_state` is available."
  - Why this matters: supports a conservative internal audit gate that blocks warranty_attribution because balancing_state is unavailable
  - What limits: out of scope (`out_of_scope`); cannot be used for deterministic conclusions.
- **Conclusion**: Balancing-state interference cannot be ruled out; balancing metadata unavailable.
  - Why: N/A confidence
  - Evidence basis: Metadata availability check shows `unavailable`.
  - What limits: out of scope (`out_of_scope`); cannot be used for deterministic conclusions.
- **Conclusion**: BMS software-version effects cannot be assessed; version metadata unavailable.
  - Why: N/A confidence
  - Evidence basis: Metadata availability check shows `unavailable`.
  - What limits: out of scope (`out_of_scope`); cannot be used for deterministic conclusions.
- **Conclusion**: Evidence is insufficient to attribute SOH variation to a single degradation mechanism.
  - Why: N/A confidence
  - Evidence basis: Charge capacity of 2.47 Ah in this segment. Mean charge current of 6.6 A reflects charging intensity.
  - Evidence basis: Model sensitivity ranking points to accumulated vehicle usage (represented by odometer reading), fleet-level capacity fade trend.
  - What limits: out of scope (`out_of_scope`); cannot be used for deterministic conclusions.

## 6. Evidence and Technical Basis

**Prediction Basis**
- Model: `random_forest` (random_forest capacity, V*I integration energy)
- SOH: `0.856431` | Interval: `[0.800374, 0.912488]`
- Uncertainty: aleatoric=`0.025529`, epistemic=`0.0494`

**Attribution Basis**
- Top feature: `accumulated vehicle usage (represented by odometer reading)` (effect: `-0.014178`)
- Top feature type: `fleet-level statistical proxy`
- Second feature: `fleet-level capacity fade trend` (effect: `-0.007379`)
- Second feature type: `fleet-level statistical proxy`
- Method: statistical (counterfactual sensitivity); not mechanistic confirmation.

**Historical / Retrieval Support**
- Same-vehicle semantic retrieval: `1` hits.
- Attribution evidence window: `W_2019_07_27_01` (2019-07-27T04:58:12 to 2019-07-27T05:19:22, confidence: `1.0`).
- Attribution evidence window available from internal evidence ranking.

**Policy and Compliance Basis**
- Policy support level: `advisory support only` | Hits: `5` | Top: Australian Consumer Law (Competition and Consumer Act 2010, Schedule 2) (s56)
- Compliance gaps block: warranty_attribution

**Confidence and Uncertainty**
- Present-State: `LOW` (direct sensor + model output)
- Attribution: `LOW` (statistical feature ranking)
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
- Proxy-feature caution: `present` (dominant driver `odometer_end_km` is treated as a fleet-level statistical proxy)
- Data sufficient for present-state assessment
- Low confidence for prognosis (limited historical trajectory)
- Observations and model inferences are explicitly separated in the claim trace below

### Audit Admissibility
- Status: `pass`
- Audit passed admissibility screening.
- Reasons: No admissibility reasons recorded.

### Process Credibility Summary
- Overall Process Credibility: `0.5`
- Overall Level: `MEDIUM`
- Bottleneck Stage: `computation`
- Top Reasons: evidence_fields_incomplete; missing_key_metadata; computation_bottleneck

## 9. Detailed Claim Trace

| claim_id | claim_type | text | evidence_refs | confidence | applicability | out_of_scope | support_status |
|----------|------------|------|---------------|------------|---------------|--------------|----------------|
| C001 | direct_observation | Peak cell temperature: `11.6 C`. | `protocol_binding.observed_peak_temperature` | HIGH | in_scope | no | supported |
| C002 | direct_observation | Voltage window: `[4.05, 4.10] V`. | `protocol_binding.voltage_window` | HIGH | in_scope | no | supported |
| C003 | direct_observation | Resistance proxy: `3.67 mΩ`. | `mechanism_model_outputs.internal_resistance_mohm` | HIGH | in_scope | no | supported |
| C004 | direct_observation | Capacity SOH changed from `0.8471` to `0.856431`. | `soh_change_event.previous_soh`, `soh_change_event.current_soh` | MEDIUM | in_scope | no | supported |
| C005 | direct_observation | SOH delta: `+0.0093` (increase). | `soh_change_event.delta_capacity_soh` | MEDIUM | in_scope | no | supported |
| C006 | inferential_caveat | An apparent SOH rise does not indicate true capacity recovery. Possible explanations include measurement variance, protocol differences between sessions, or temporary electrochemical relaxation effects. | `soh_change_event.delta_capacity_soh` | LOW | inferential_caveat | no | supported |
| C007 | model_inference | Dominant statistically attributed feature: `accumulated vehicle usage (represented by odometer reading)` (`odometer_end_km`) (sensitivity effect: `-0.014178`). | `dominant_attributed_feature.dominant_drivers`, `dominant_attributed_feature.sensitivity_contributions` | MEDIUM | in_scope | no | supported |
| C008 | model_inference | `accumulated vehicle usage (represented by odometer reading)` (`odometer_end_km`) is interpreted as usage-related statistical proxy, not a confirmed physical mechanism. | `dominant_attributed_feature.dominant_drivers` | LOW | inferential_caveat | no | supported |
| C009 | model_inference | Second-ranked feature: `fleet-level capacity fade trend` (`capacity_decay_rate`) (sensitivity effect: `-0.007379`). | `dominant_attributed_feature.dominant_drivers`, `physical_attribution` | MEDIUM | in_scope | no | supported |
| C010 | model_inference | `fleet-level capacity fade trend` (`capacity_decay_rate`) is interpreted as fleet-level linear approximation of capacity fade per unit mileage. | `dominant_attributed_feature.dominant_drivers` | LOW | inferential_caveat | no | supported |
| C011 | model_inference | Projected capacity SOH: `[0.7288, 0.8139]` over next 10 charging events. | `future_band.projected_soh_range`, `future_band.projection_horizon` | LOW | inferential_caveat | no | supported |
| C012 | retrieval_supported_inference | Retrieved 1 same-vehicle historical support windows (top similarity: `0.5602`). | `retrieval_context.same_vehicle_hits`, `retrieval_context.top_support_window` | LOW | inferential_caveat | no | supported |
| C013 | unresolved_hypothesis | Balancing-state interference cannot be ruled out; balancing metadata unavailable. | `metadata_availability.balancing_state` | N/A | out_of_scope | yes | supported |
| C014 | unresolved_hypothesis | BMS software-version effects cannot be assessed; version metadata unavailable. | `metadata_availability.bms_software_version` | N/A | out_of_scope | yes | supported |
| C015 | unresolved_hypothesis | Evidence is insufficient to attribute SOH variation to a single degradation mechanism. | `physical_attribution`, `dominant_attributed_feature.dominant_drivers` | N/A | out_of_scope | yes | supported |
| C016 | external_constraint_inference | Retrieved 5 policy provisions as advisory support only across domains: warranty_support, consumer_disclosure. Top hit: Australian Consumer Law (Competition and Consumer Act 2010, Schedule 2) (s56). | `policy_context.retrieved_hits`, `policy_context.top_policy_hit` | MEDIUM | inferential_caveat | no | supported |
| C017 | external_constraint_inference | Compliance gap: `bms_software_version` is unavailable. This blocks: warranty_attribution. Next step: Obtain BMS software version before making warranty-relevant attribution statements. | `compliance_gaps.GAP_001`, `policy_context.retrieved_hits` | MEDIUM | out_of_scope | yes | supported |
| C018 | external_constraint_inference | Compliance gap: `balancing_state` is unavailable. This blocks: warranty_attribution. Next step: Obtain cell balancing state data before warranty-level decision making. | `compliance_gaps.GAP_002`, `policy_context.retrieved_hits` | MEDIUM | out_of_scope | yes | supported |

---
<!-- APPENDICES: reference material, not scored -->

## Appendix A: Machine-Readable Evidence Links
- `compliance_gaps.GAP_001`
- `compliance_gaps.GAP_002`
- `dominant_attributed_feature.dominant_drivers`
- `dominant_attributed_feature.sensitivity_contributions`
- `future_band.projected_soh_range`
- `future_band.projection_horizon`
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
- Energy: `Trapezoidal V*I integration over charging segment` (205.05 Wh / 202.35 Wh)
- R_int: `3.67 mΩ` via `delta_V/delta_I during CC phase (cell imbalance / mean current)`
- Fade rate: `0.0 %/10k km` via `Linear regression of capacity vs mileage across fleet`

## Appendix C: Historical Evidence Window
- Window ID: `W_2019_07_27_01`
- Time Range: `2019-07-27T04:58:12` to `2019-07-27T05:19:22`
- Role: most influential historical evidence window for this assessment
- Feature-Level Attribution Confidence: `1.0` (distinct from report-level `LOW`)
- Ranking Criteria: Features are ranked by counterfactual sensitivity: for each feature, SOH is re-predicted with the feature set to its population mean; the feature whose removal causes the largest SOH change is the dominant attributed feature. Attribution confidence is determined by perturbation robustness (consistency of effect direction across +/- 0.25 and +/- 0.5 std perturbations).

## Appendix D: Retrieval Context
- Embed Model: `perplexity-ai/pplx-embed-context-v1-0.6b`
- Same-Vehicle Hits: `1`
- Cross-Vehicle Hits: `4`
- Retrieval Confidence: `LOW`
- Top Support: `hist_25_2` (similarity: `0.5602`, role: `same_vehicle`)
- Notes: Retrieved 5 items in 9.48s

## Appendix E: Policy Context
- Jurisdiction: `Australia`
- Domains Queried: `warranty_support, consumer_disclosure`
- Total Hits: `5`
- Retrieval Confidence: `MEDIUM`
- Retrieval Model: `perplexity-ai/pplx-embed-context-v1-0.6b`

Hit 1: Australian Consumer Law (Competition and Consumer Act 2010, Schedule 2)
- Citation: s56
- Source: https://www.legislation.gov.au/C2004A00109/2022-07-01/text
- Effective / Version: 2010-01-01 / 2022-07-01
- Accessed: 2026-04-08
- Support level: advisory support only
- Authority level: statute
- Human review required: True
- Similarity: 0.5201
- Quoted excerpt: "If goods are supplied by description, there is a guarantee that the goods correspond with the description. This includes battery health disclosures provided at point of sale."
- Audit interpretation: "System interpretation (non-authoritative): advisory support only; human review is required before legal use."

Hit 2: Australian Consumer Law (Competition and Consumer Act 2010, Schedule 2)
- Citation: s259
- Source: https://www.legislation.gov.au/C2004A00109/2022-07-01/text
- Effective / Version: 2010-01-01 / 2022-07-01
- Accessed: 2026-04-08
- Support level: retrieved policy context only
- Authority level: statute
- Human review required: True
- Similarity: 0.2245
- Quoted excerpt: "If a guarantee is not complied with, the consumer may recover damages. The supplier is liable for damages suffered by the consumer because of the failure to comply."
- Audit interpretation: "System interpretation (non-authoritative): retrieved policy context only; human review is required before legal use."

Hit 3: Australian Consumer Law (Competition and Consumer Act 2010, Schedule 2)
- Citation: s54
- Source: https://www.legislation.gov.au/C2004A00109/2022-07-01/text
- Effective / Version: 2010-01-01 / 2022-07-01
- Accessed: 2026-04-08
- Support level: retrieved policy context only
- Authority level: statute
- Human review required: True
- Similarity: 0.1968
- Quoted excerpt: "Goods supplied to a consumer must be of acceptable quality. Goods are of acceptable quality if they are fit for all the purposes for which goods of that kind are commonly supplied, acceptable in appea..."
- Audit interpretation: "System interpretation (non-authoritative): retrieved policy context only; human review is required before legal use."

**Disclaimer**: The retrieved policy context is advisory and does not constitute a legal determination. Human review is required for warranty, liability, and enforcement-facing conclusions.

## Appendix F: Compliance Gaps
- **GAP_001**: `bms_software_version` is `unavailable` (severity: MEDIUM, blocks: warranty_attribution)
  - Next step: Obtain BMS software version before making warranty-relevant attribution statements.
- **GAP_002**: `balancing_state` is `unavailable` (severity: MEDIUM, blocks: warranty_attribution)
  - Next step: Obtain cell balancing state data before warranty-level decision making.

## Appendix G: Process Credibility Diagnostics
### Triage Credibility Diagnostics
- score: `0.5`
- level: `MEDIUM`
- status: `pass`
- segment_admissibility: `0.0`
- sequence_integrity: `1.0`
- field_validity: `1.0`
- metadata_presence: `0.0`
- reasons: None recorded.
- evidence_refs: `triage_gate.details`

### Perception Credibility Diagnostics
- score: `0.8`
- level: `HIGH`
- status: `pass`
- protocol_conformity: `0.6`
- sensor_consistency: `1.0`
- uncertainty_readiness: `1.0`
- distribution_support: `0.6`
- reasons: credibility_profile_missing; distribution_shift_detected
- evidence_refs: `protocol_binding`, `quality_flags`, `credibility_features`
- doo_value: `None`
- doo_support: `0.6`
- ommd_value: `None`
- ommd_support: `0.6`
- feature_outliers: none
- profile_version: `None`

### Computation Credibility Diagnostics
- score: `0.5`
- level: `MEDIUM`
- status: `restricted`
- evidence_completeness: `0.6`
- uncertainty_consistency: `0.6`
- metadata_coverage: `0.2`
- attribution_reliability: `0.6`
- reasons: evidence_fields_incomplete; missing_key_metadata
- evidence_refs: `prediction_interval`, `metadata_availability`, `quality_flags`, `dominant_attributed_feature`

### Audit Credibility Diagnostics
- score: `0.9`
- level: `HIGH`
- status: `pass`
- claim_grounding: `1.0`
- boundary_consistency: `1.0`
- policy_consistency: `0.6`
- decision_use_consistency: `1.0`
- reasons: policy_alignment_limited
- evidence_refs: `claim_trace`, `policy_context`, `compliance_gaps`

- credibility_profile version: `None`
