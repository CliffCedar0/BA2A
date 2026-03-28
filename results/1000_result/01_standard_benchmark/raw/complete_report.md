# Traceable Battery Health Audit Report
## Vehicle Identification
- Vehicle ID: `baticm_vehicle_1_excerpt`
- Assessment Timestamp: `2019-07-27T05:47:08`
- Audit Model: `random_forest`
## Audit Scope
- Voltage Window: `[3.66, 4.25] V`
- Reference Temperature Band: `[15, 35] C`
- Observed Peak Temperature: `41.5 C`
- Applicability Status: `PARTIALLY_OUT_OF_PROTOCOL`
- Charge Power Band: `CC-CV_25C_20-80SOC`
- Data Quality: `medium`
- Metadata Availability:
  - BMS software version: `unavailable`
  - Balancing state: `unavailable`
## SOH Summary
- Capacity SOH: `0.9341`
- Capacity SOH Prediction Interval: `[0.9141, 0.9541]`
- Energy SOH: `1.0 (capped; excluded from final grading due to low interpretability)`
- Health Grade: `B`
- Risk Label: `MEDIUM`
- Present-State Confidence: `MEDIUM`
- Attribution Confidence: `MEDIUM`
- Prognosis Confidence: `LOW`
## Dominant Anomaly Window
- Window ID: `W_2019_07_27_01`
- Time Range: `2019-07-27T04:58:12.960693 to 2019-07-27T05:28:58.937012`
- Estimated Capacity SOH Contribution: `not robustly identifiable`
- Anomaly Rank: `1`
- Window Confidence: `0.7`

### Direct Observations
- [Evidence Strength: HIGH] The peak temperature reached 41.5 C during the window "W_2019_07_27_01".
- [Evidence Strength: MEDIUM] Capacity SOH changed from `0.9211` at `2019-07-26T22:05:25` to `0.9341` at the current assessment.
- [Evidence Strength: MEDIUM] The dominant anomaly window overlaps with the highest-severity observed anomaly interval.
### Model Inferences
- [Confidence: MEDIUM] Elevated temperature is the most likely driver of the observed anomaly pattern in the dominant window.
- [Confidence: LOW] Under similar operating conditions, near-term capacity SOH is projected into `[0.9041, 0.9241]` over the next `next 5 charging events`.
### Unresolved Hyptheses
- Balancing-state interference cannot be ruled out because balancing metadata are unavailable.
- BMS/software-version effects cannot be assessed because version metadata are unavailable.
- The current evidence is insufficient to attribute the observed SOH variation to a single degradation mechanism.
## Meta-Cognitive Declarations
- PARTIALLY_OUT_OF_PROTOCOL
- DATA_SUFFICIENT_FOR_PRESENT_STATE
- LOW_CONFIDENCE_FOR_PROGNOSIS
- DIRECT_OBSERVATIONS_AND_MODEL_INFERENCES_EXPLICITLY_SEPARATED
## Machine-Readable Evidence Links
- `standardized_health_record.capacity_soh`
- `structured_evidence_pack.soh_change_event.delta_capacity_soh`
- `structured_evidence_pack.timestamped_cause_chain.dominant_drivers`
- `structured_evidence_pack.future_band`