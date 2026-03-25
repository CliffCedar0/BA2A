# Traceable Battery Health Audit Report
## Vehicle Identification
- Vehicle ID: `car_9`
- Assessment Timestamp: `2026-03-25T12:25:54.706681`
- Audit Model: `random_forest`
## Audit Scope
- Voltage Window: `[3.78, 4.02] V`
- Reference Temperature Band: `[15, 35] C`
- Observed Peak Temperature: `23.0 C`
- Applicability Status: `IN_PROTOCOL`
- Charge Power Band: `CC-CV_25C_20-80SOC`
- Data Quality: `high`
- Metadata Availability:
  - BMS software version: `unavailable`
  - Balancing state: `unavailable`
- Triggered Thresholds:
  - No thresholds triggered.
## SOH Summary
- Capacity SOH: `0.88261`
- Capacity SOH Prediction Interval: `[0.863998, 0.901223]`
- Energy SOH: `0.945985`
- Health Grade: `B`
- Risk Label: `LOW`
- Present-State Confidence: `HIGH`
- Attribution Confidence: `MEDIUM`
- Prognosis Confidence: `LOW`
- **Note**: SOH increased by `+0.0179` since the previous assessment. An apparent SOH rise does not indicate true capacity recovery; it may reflect measurement variance, protocol differences between sessions, or temporary electrochemical relaxation effects.
## Mechanism-Model Grounded Analysis
### Capacity SOH
- Method: `Random Forest regression on compensated features`
- Value: `0.88261`
- Prediction Interval: `[0.863998, 0.901223]`
### Energy SOH
- Method: `Trapezoidal V*I integration over charging segment`
- Measured Energy: `3339.21 Wh` / Nominal: `3529.88 Wh`
- Energy SOH: `0.945985`
### Internal Resistance Estimation
- Method: `delta_V/delta_I during CC phase (cell imbalance / mean current)`
- Estimated R_int: `0.25 mΩ`
### Capacity Fade Rate
- Method: `Linear regression of capacity vs mileage across fleet`
- Rate: `-0.6814 %/10,000 km`
## Dominant Attributed Feature
- Evidence Window ID: `W_2019_07_27_01`
- Time Range: `2019-07-27T04:58:12 to 2019-07-27T05:19:22`
- Sensitivity Effect on SOH: `-0.0975` (counterfactual: SOH re-predicted with this feature set to fleet mean; the difference measures how much this feature shifts SOH relative to baseline)
- Attribution Rank: `1`
- Ranking Criteria: Features are ranked by counterfactual sensitivity: for each feature, SOH is re-predicted with the feature set to its population mean; the feature whose removal causes the largest SOH change is the dominant attributed feature. Attribution confidence is determined by perturbation robustness (consistency of effect direction across +/- 0.25 and +/- 0.5 std perturbations).
- Attribution Confidence: `1.0`

### Direct Observations
- [Evidence Strength: HIGH] Peak cell temperature was recorded at 23.0 C during the evaluation segment.
- [Evidence Strength: HIGH] The highest resistance proxy value observed during the segment was `0.25 mΩ`.

### Model Inferences
- [Confidence: MEDIUM] Odometer_end_km decreases capacity SOH by 0.0488 (counterfactual sensitivity analysis).
- [Confidence: MEDIUM] Mean_probe_temp_c increases capacity SOH by 0.0013 (counterfactual sensitivity analysis).

### Unresolved Hypotheses
- Balancing-state interference cannot be ruled out because balancing metadata are unavailable.
- BMS/software-version effects cannot be assessed because version metadata are unavailable.
- The current evidence is insufficient to attribute the observed SOH variation to a single degradation mechanism.

### Meta-Cognitive Declarations
- IN_DISTRIBUTION
- DATA_SUFFICIENT_FOR_PRESENT_STATE
- LOW_CONFIDENCE_FOR_PROGNOSIS
- DIRECT_OBSERVATIONS_AND_MODEL_INFERENCES_EXPLICITLY_SEPARATED
## Machine-Readable Evidence Links
- `standardized_health_record.capacity_soh`
- `standardized_health_record.energy_soh`
- `standardized_health_record.prediction_interval`
- `structured_evidence_pack.soh_change_event.delta_capacity_soh`
- `structured_evidence_pack.dominant_attributed_feature.attribution_confidence`
- `structured_evidence_pack.dominant_attributed_feature.sensitivity_effect_on_soh`
- `structured_evidence_pack.triggered_thresholds`
- `structured_evidence_pack.future_band`
- `mechanism_model_outputs.energy_computed_wh`
- `mechanism_model_outputs.internal_resistance_mohm`
- `mechanism_model_outputs.capacity_fade_rate_pct_per_10kkm`


---
**Scores:** {'hallucination_rate': 0.3077, 'evidence_traceability': 0.2692, 'meta_cognitive_declaration_coverage': 0.8974}
