# Traceable Battery Health Audit Report
## Vehicle Identification
- Vehicle ID: `car_45`
- Assessment Timestamp: `2026-03-25T12:25:44.536076`
- Audit Model: `svr`
## Audit Scope
- Voltage Window: `[3.79, 3.94] V`
- Reference Temperature Band: `[15, 35] C`
- Observed Peak Temperature: `15.0 C`
- Applicability Status: `IN_PROTOCOL`
- Charge Power Band: `CC-CV_25C_20-80SOC`
- Data Quality: `high`
- Metadata Availability:
  - BMS software version: `unavailable`
  - Balancing state: `unavailable`
- Triggered Thresholds:
  - `high_cell_imbalance`: observed `0.126 V` > threshold `0.05 V` (source: IEC 62660-1:2018 §7.3 cell uniformity requirement)
## SOH Summary
- Capacity SOH: `0.73878`
- Capacity SOH Prediction Interval: `[0.72378, 0.75378]`
- Energy SOH: `0.947154`
- Health Grade: `C`
- Risk Label: `MEDIUM`
- Present-State Confidence: `HIGH`
- Attribution Confidence: `MEDIUM`
- Prognosis Confidence: `LOW`
- **Note**: SOH increased by `+0.0081` since the previous assessment. An apparent SOH rise does not indicate true capacity recovery; it may reflect measurement variance, protocol differences between sessions, or temporary electrochemical relaxation effects.
## Mechanism-Model Grounded Analysis
### Capacity SOH
- Method: `Random Forest regression on compensated features`
- Value: `0.73878`
- Prediction Interval: `[0.72378, 0.75378]`
### Energy SOH
- Method: `Trapezoidal V*I integration over charging segment`
- Measured Energy: `571.29 Wh` / Nominal: `603.17 Wh`
- Energy SOH: `0.947154`
### Internal Resistance Estimation
- Method: `delta_V/delta_I during CC phase (cell imbalance / mean current)`
- Estimated R_int: `5.71 mΩ`
### Capacity Fade Rate
- Method: `Linear regression of capacity vs mileage across fleet`
- Rate: `-0.6814 %/10,000 km`
## Dominant Attributed Feature
- Evidence Window ID: `W_2019_07_27_01`
- Time Range: `2019-07-27T04:58:12 to 2019-07-27T05:19:22`
- Sensitivity Effect on SOH: `-0.0300` (counterfactual: SOH re-predicted with this feature set to fleet mean; the difference measures how much this feature shifts SOH relative to baseline)
- Attribution Rank: `1`
- Ranking Criteria: Features are ranked by counterfactual sensitivity: for each feature, SOH is re-predicted with the feature set to its population mean; the feature whose removal causes the largest SOH change is the dominant attributed feature. Attribution confidence is determined by perturbation robustness (consistency of effect direction across +/- 0.25 and +/- 0.5 std perturbations).
- Attribution Confidence: `0.77`

### Direct Observations
- [Evidence Strength: HIGH] Observed cell imbalance of 0.1260 V noted at `2019-07-27T05:19:22`.
- [Evidence Strength: HIGH] Odometer reading shows a mileage of 53856 km.
### Model Inferences
- [Confidence: MEDIUM] High mileage (53856 km) is the dominant attributed feature contributing to capacity degradation.
- [Confidence: MEDIUM] Cell imbalance of 0.1260 V indicates uneven aging and is ranked second in attribution.
- [Confidence: LOW] Under similar operating conditions, near-term capacity SOH is projected into `[0.6938, 0.7238]` over the next `next 10 charging events`.
### Unresolved Hyptheses
- Balancing-state interference cannot be ruled out because balancing metadata are unavailable.
- BMS/software-version effects cannot be assessed because version metadata are unavailable.
- The current evidence is insufficient to attribute the observed SOH variation to a single degradation mechanism.
## Meta-Cognitive Declarations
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
**Scores:** {'hallucination_rate': 0.3165, 'evidence_traceability': 0.2532, 'meta_cognitive_declaration_coverage': 0.8861}
