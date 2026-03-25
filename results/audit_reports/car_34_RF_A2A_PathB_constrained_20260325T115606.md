# Traceable Battery Health Audit Report
## Vehicle Identification
- Vehicle ID: `car_34`
- Assessment Timestamp: `2026-03-25T11:38:57.523206`
- Audit Model: `random_forest`
## Audit Scope
- Voltage Window: `[4.00, 4.06] V`
- Reference Temperature Band: `[15, 35] C`
- Observed Peak Temperature: `16.5 C`
- Applicability Status: `IN_PROTOCOL`
- Charge Power Band: `CC-CV_25C_20-80SOC`
- Data Quality: `high`
- Metadata Availability:
  - BMS software version: `unavailable`
  - Balancing state: `unavailable`
- Triggered Thresholds:
  - No thresholds triggered.
## SOH Summary
- Capacity SOH: `0.95334`
- Capacity SOH Prediction Interval: `[0.94334, 0.96334]`
- Energy SOH: `0.998816`
- Health Grade: `A`
- Risk Label: `LOW`
- Present-State Confidence: `HIGH`
- Attribution Confidence: `MEDIUM`
- Prognosis Confidence: `LOW`
- **Note**: SOH increased by `+0.0176` since the previous assessment. An apparent SOH rise does not indicate true capacity recovery; it may reflect measurement variance, protocol differences between sessions, or temporary electrochemical relaxation effects.
## Mechanism-Model Grounded Analysis
### Capacity SOH
- Method: `Random Forest regression on compensated features`
- Value: `0.95334`
- Prediction Interval: `[0.94334, 0.96334]`
### Energy SOH
- Method: `Trapezoidal V*I integration over charging segment`
- Measured Energy: `541.55 Wh` / Nominal: `542.19 Wh`
- Energy SOH: `0.998816`
### Internal Resistance Estimation
- Method: `delta_V/delta_I during CC phase (cell imbalance / mean current)`
- Estimated R_int: `1.16 mΩ`
### Capacity Fade Rate
- Method: `Linear regression of capacity vs mileage across fleet`
- Rate: `-0.6814 %/10,000 km`
## Dominant Anomaly Window
- Window ID: `W_2019_07_27_01`
- Time Range: `2019-07-27T04:58:12 to 2019-07-27T05:19:22`
- Estimated Capacity SOH Contribution: `-0.0120`
- Anomaly Rank: `1`
- Ranking Criteria: Anomaly windows are ranked by counterfactual causal contribution: for each feature, SOH is re-predicted with the feature set to its population mean; the feature whose removal causes the largest SOH change is the dominant causal driver. Window confidence is determined by perturbation robustness (consistency of effect direction across +/- 0.25 and +/- 0.5 std perturbations).
- Window Confidence: `0.75`

### Direct Observations
- [Evidence Strength: HIGH] The dominant anomaly window with id `W_2019_07_27_01` spans from `2019-07-27T04:58:12` to `2019-07-27T05:19:22`.
- [Evidence Strength: MEDIUM] Capacity SOH changed from `0.9357` at `2019-07-26T22:05:25` to `0.95334` at the current assessment.
- [Evidence Strength: MEDIUM] The dominant anomaly window overlaps with a peak `estimated_capacity_soh_contribution` of `-0.0120`.

### Model Inferences
- [Confidence: MEDIUM] Odometer kilometers (`odometer_end_km`) causally increase SOH by 0.0060, making it the most likely driver in the dominant window.
- [Confidence: LOW] Near-term capacity SOH is projected into `[0.9334, 0.9467]` over the next `next 10 charging events`.

### Unresolved Hypotheses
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
- `structured_evidence_pack.dominant_anomaly_window.window_confidence`
- `structured_evidence_pack.timestamped_cause_chain.dominant_drivers`
- `structured_evidence_pack.triggered_thresholds`
- `structured_evidence_pack.future_band`
- `mechanism_model_outputs.energy_computed_wh`
- `mechanism_model_outputs.internal_resistance_mohm`
- `mechanism_model_outputs.capacity_fade_rate_pct_per_10kkm`


---
**Scores:** {'hallucination_rate': 0.3165, 'evidence_traceability': 0.2785, 'meta_cognitive_declaration_coverage': 0.8861}
