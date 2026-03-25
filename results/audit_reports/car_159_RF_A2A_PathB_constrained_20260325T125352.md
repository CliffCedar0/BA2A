# Traceable Battery Health Audit Report
## Vehicle Identification
- Vehicle ID: `car_159`
- Assessment Timestamp: `2026-03-25T12:26:19.960968`
- Audit Model: `random_forest`
## Audit Scope
- Voltage Window: `[4.08, 4.15] V`
- Reference Temperature Band: `[15, 35] C`
- Observed Peak Temperature: `15.5 C`
- Applicability Status: `IN_PROTOCOL`
- Charge Power Band: `CC-CV_25C_20-80SOC`
- Data Quality: `high`
- Metadata Availability:
  - BMS software version: `unavailable`
  - Balancing state: `unavailable`
- Triggered Thresholds:
  - No thresholds triggered.
## SOH Summary
- Capacity SOH: `0.951477`
- Capacity SOH Prediction Interval: `[0.941477, 0.961477]`
- Energy SOH: `1.0 (capped; excluded from final grading due to low interpretability)`
- Health Grade: `A`
- Risk Label: `LOW`
- Present-State Confidence: `HIGH`
- Attribution Confidence: `MEDIUM`
- Prognosis Confidence: `LOW`
- **Note**: SOH increased by `+0.0101` since the previous assessment. An apparent SOH rise does not indicate true capacity recovery; it may reflect measurement variance, protocol differences between sessions, or temporary electrochemical relaxation effects.
## Mechanism-Model Grounded Analysis
### Capacity SOH
- Method: `Random Forest regression on compensated features`
- Value: `0.951477`
- Prediction Interval: `[0.941477, 0.961477]`
### Energy SOH
- Method: `Trapezoidal V*I integration over charging segment`
- Measured Energy: `552.11 Wh` / Nominal: `541.46 Wh`
- Energy SOH: `1.0 (capped; excluded from final grading due to low interpretability)`
### Internal Resistance Estimation
- Method: `delta_V/delta_I during CC phase (cell imbalance / mean current)`
- Estimated R_int: `1.35 mΩ`
### Capacity Fade Rate
- Method: `Linear regression of capacity vs mileage across fleet`
- Rate: `-0.6814 %/10,000 km`
## Dominant Attributed Feature
- Evidence Window ID: `W_2019_07_27_01`
- Time Range: `2019-07-27T04:58:12 to 2019-07-27T05:19:22`
- Sensitivity Effect on SOH: `-0.0119` (counterfactual: SOH re-predicted with this feature set to fleet mean; the difference measures how much this feature shifts SOH relative to baseline)
- Attribution Rank: `1`
- Ranking Criteria: Features are ranked by counterfactual sensitivity: for each feature, SOH is re-predicted with the feature set to its population mean; the feature whose removal causes the largest SOH change is the dominant attributed feature. Attribution confidence is determined by perturbation robustness (consistency of effect direction across +/- 0.25 and +/- 0.5 std perturbations).
- Attribution Confidence: `0.75`

### Direct Observations
- [Evidence Strength: HIGH] Maximum internal temperature recorded at 15.5 C during the assessment.
- [Evidence Strength: HIGH] Observed capacity SOH increased from `0.9414` to `0.951477`.
- [Evidence Strength: HIGH] Current capacity is measured within the `[4.08, 4.15] V` voltage window.

### Model Inferences
- [Confidence: MEDIUM] Odometer end (`odometer_end_km`) contributed positively by approximately `+0.00593` to SOH.
- [Confidence: LOW] Capacity decay rate negatively influenced SOH by `-0.004357`.
- [Confidence: LOW] Starting state of charge marginally increased SOH by `+0.001086`.

### Unresolved Hypotheses
- Balancing-state interference cannot be ruled out due to unavailable metadata.
- BMS/software version effects remain unknown without specific software version details.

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
**Scores:** {'hallucination_rate': 0.3418, 'evidence_traceability': 0.2658, 'meta_cognitive_declaration_coverage': 0.6329}
