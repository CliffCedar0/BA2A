# Traceable Battery Health Audit Report
## Vehicle Identification
- Vehicle ID: `car_156`
- Assessment Timestamp: `2026-03-25T12:26:14.511575`
- Audit Model: `random_forest`
## Audit Scope
- Voltage Window: `[3.83, 4.07] V`
- Reference Temperature Band: `[15, 35] C`
- Observed Peak Temperature: `23.1 C`
- Applicability Status: `IN_PROTOCOL`
- Charge Power Band: `CC-CV_25C_20-80SOC`
- Data Quality: `high`
- Metadata Availability:
  - BMS software version: `unavailable`
  - Balancing state: `unavailable`
- Triggered Thresholds:
  - No thresholds triggered.
## SOH Summary
- Capacity SOH: `0.958131`
- Capacity SOH Prediction Interval: `[0.938383, 0.977879]`
- Energy SOH: `0.958067`
- Health Grade: `A`
- Risk Label: `LOW`
- Present-State Confidence: `HIGH`
- Attribution Confidence: `MEDIUM`
- Prognosis Confidence: `LOW`
- **Note**: SOH increased by `+0.0148` since the previous assessment. An apparent SOH rise does not indicate true capacity recovery; it may reflect measurement variance, protocol differences between sessions, or temporary electrochemical relaxation effects.
## Mechanism-Model Grounded Analysis
### Capacity SOH
- Method: `Random Forest regression on compensated features`
- Value: `0.958131`
- Prediction Interval: `[0.938383, 0.977879]`
### Energy SOH
- Method: `Trapezoidal V*I integration over charging segment`
- Measured Energy: `3515.8 Wh` / Nominal: `3669.68 Wh`
- Energy SOH: `0.958067`
### Internal Resistance Estimation
- Method: `delta_V/delta_I during CC phase (cell imbalance / mean current)`
- Estimated R_int: `0.13 mΩ`
### Capacity Fade Rate
- Method: `Linear regression of capacity vs mileage across fleet`
- Rate: `-0.6814 %/10,000 km`
## Dominant Attributed Feature
- Evidence Window ID: `W_2019_07_27_01`
- Time Range: `2019-07-27T04:58:12 to 2019-07-27T05:19:22`
- Sensitivity Effect on SOH: `not robustly identifiable` (counterfactual: SOH re-predicted with this feature set to fleet mean; the difference measures how much this feature shifts SOH relative to baseline)
- Attribution Rank: `1`
- Ranking Criteria: Features are ranked by counterfactual sensitivity: for each feature, SOH is re-predicted with the feature set to its population mean; the feature whose removal causes the largest SOH change is the dominant attributed feature. Attribution confidence is determined by perturbation robustness (consistency of effect direction across +/- 0.25 and +/- 0.5 std perturbations).
- Attribution Confidence: `0.5`

### Direct Observations
- [Evidence Strength: HIGH] The peak temperature recorded was 23.1 C at the assessment timestamp of 2026-03-25T12:26:14.511575.
- [Evidence Strength: MEDIUM] Capacity SOH changed from `0.9433` at `2019-07-26T22:05:25` to `0.958131` at the current assessment.

### Model Inferences
- [Confidence: MEDIUM] The most significant contributor to SOH was `max_cell_imbalance_v`, increasing SOH by 0.0087.
- [Confidence: MEDIUM] Second, `soc_start` increased SOH by 0.0048.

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
**Scores:** {'hallucination_rate': 0.2949, 'evidence_traceability': 0.2692, 'meta_cognitive_declaration_coverage': 1.0}
