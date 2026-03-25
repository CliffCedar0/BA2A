# Traceable Battery Health Audit Report
## Vehicle Identification
- Vehicle ID: `car_159`
- Assessment Timestamp: `2026-03-25T11:38:55.960516`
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
## Dominant Anomaly Window
- Window ID: `W_2019_07_27_01`
- Time Range: `2019-07-27T04:58:12 to 2019-07-27T05:19:22`
- Estimated Capacity SOH Contribution: `-0.0119`
- Anomaly Rank: `1`
- Ranking Criteria: Anomaly windows are ranked by counterfactual causal contribution: for each feature, SOH is re-predicted with the feature set to its population mean; the feature whose removal causes the largest SOH change is the dominant causal driver. Window confidence is determined by perturbation robustness (consistency of effect direction across +/- 0.25 and +/- 0.5 std perturbations).
- Window Confidence: `0.75`

### Direct Observations
- [Evidence Strength: HIGH] The peak value of the anomaly was observed at `2019-07-27T05:19:22`.
- [Evidence Strength: MEDIUM] Capacity SOH changed from `0.9414` at `2019-07-26T22:05:25` to `0.951477` at the current assessment.
- [Evidence Strength: MEDIUM] The dominant anomaly window overlaps with the highest-severity observed anomaly interval.

### Model Inferences
- [Confidence: MEDIUM] Odometer end km is inferred as the most likely driver causally increasing SOH by `0.0059`.
- [Confidence: LOW] Under similar operating conditions, near-term capacity SOH is projected into `[0.9326, 0.9452]` over the next `next 10 charging events`.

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
**Scores:** {'hallucination_rate': 0.3165, 'evidence_traceability': 0.2532, 'meta_cognitive_declaration_coverage': 0.8861}
