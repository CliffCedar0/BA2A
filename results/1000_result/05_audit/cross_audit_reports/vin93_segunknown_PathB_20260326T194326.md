# Traceable Battery Health Audit Report

## Vehicle and Scope
- Vehicle ID: `vin93`
- Assessment Timestamp: `2026-03-26T19:23:21.024038`
- Audit Pipeline: `random_forest` | Capacity Estimator: `random_forest` | Energy Estimator: `V*I integration`
- Voltage Window: `[4.21, 4.23] V` | Temperature Band: `unavailable` | Peak Observed: `32.0 C`
- Applicability: `In Protocol`
- Data Quality: `high` | BMS version: `unavailable` | Balancing: `unavailable`

## SOH Summary
- Capacity SOH: **`0.841261`** (prediction interval: `[0.7988, 0.8837]`)
- Energy SOH: `0.816023`
- Health Grade: **`C`** (A≥0.95, B≥0.85, C≥0.70, D<0.70)
- Risk Label: **`MEDIUM`** (based on `quality_flags` and combined uncertainty `aleatoric=0.018203` + `epistemic=0.02427`; HIGH if flags present AND total > 0.03, MEDIUM if either, LOW if neither)
- Present-State Confidence: `MEDIUM` | Attribution: `MEDIUM` | Prognosis: `LOW`

## Key Findings
**Observations:**
- Peak cell temperature: `32.0 C`.
- Voltage window: `[4.21, 4.23] V`.
- Capacity SOH changed from `N/A` to `0.841261`.
**Model-based inferences:**
- [LOW] Dominant feature could not be robustly identified from available attribution data.
- [LOW] Projected capacity SOH: `[N/A, N/A]` over N/A.
**Unresolved:**
- ❓ Balancing-state interference cannot be ruled out; balancing metadata unavailable.
- ❓ BMS software-version effects cannot be assessed; version metadata unavailable.
- ❓ Evidence is insufficient to attribute SOH variation to a single degradation mechanism.

## Recommended Actions
- Re-assess within the next 10 charging events.
- Track cell-imbalance trend under matched protocol conditions.
- Treat prognosis as advisory until another in-protocol segment is observed.
- Do not use attribution for warranty decisions until balancing metadata become available.

## Audit Confidence and Limitations
- Protocol applicability: `in protocol`
- Data sufficient for present-state assessment
- Low confidence for prognosis (limited historical trajectory)
- Observations and model inferences are explicitly separated in the claim trace below

## Readable Summary (non-auditable narrative)
> This vehicle's battery has a State of Health (SOH) assessed at 84.13% capacity and 81.60% energy retention, with a health grade of C and a medium risk label, indicating moderate decline. The dominant feature affecting the battery's condition is not yet identified, and there is medium confidence in the current state assessment but low confidence in predicting future performance.

## Detailed Claim Trace

| claim_id | claim_type | text | evidence_refs | confidence | applicability | out_of_scope | support_status |
|----------|------------|------|---------------|------------|---------------|--------------|----------------|
| C001 | direct_observation | Peak cell temperature: `32.0 C`. | `protocol_binding.observed_peak_temperature` | HIGH | in_scope | no | supported |
| C002 | direct_observation | Voltage window: `[4.21, 4.23] V`. | `protocol_binding.voltage_window` | HIGH | in_scope | no | supported |
| C003 | direct_observation | Capacity SOH changed from `N/A` to `0.841261`. | `soh_change_event.previous_soh`, `soh_change_event.current_soh` | MEDIUM | in_scope | no | supported |
| C004 | model_inference | Dominant feature could not be robustly identified from available attribution data. | `dominant_attributed_feature.dominant_drivers` | LOW | insufficient_data | no | supported |
| C005 | model_inference | Projected capacity SOH: `[N/A, N/A]` over N/A. | `future_band.projected_soh_range`, `future_band.projection_horizon` | LOW | inferential_caveat | no | supported |
| C006 | unresolved_hypothesis | Balancing-state interference cannot be ruled out; balancing metadata unavailable. | `metadata_availability.balancing_state` | N/A | out_of_scope | yes | supported |
| C007 | unresolved_hypothesis | BMS software-version effects cannot be assessed; version metadata unavailable. | `metadata_availability.bms_software_version` | N/A | out_of_scope | yes | supported |
| C008 | unresolved_hypothesis | Evidence is insufficient to attribute SOH variation to a single degradation mechanism. | `physical_attribution`, `dominant_attributed_feature.dominant_drivers` | N/A | out_of_scope | yes | supported |

---
<!-- APPENDICES: reference material, not scored -->

## Appendix A: Machine-Readable Evidence Links
- `dominant_attributed_feature.dominant_drivers`
- `future_band.projected_soh_range`
- `future_band.projection_horizon`
- `metadata_availability.balancing_state`
- `metadata_availability.bms_software_version`
- `physical_attribution`
- `protocol_binding.observed_peak_temperature`
- `protocol_binding.voltage_window`
- `soh_change_event.current_soh`
- `soh_change_event.previous_soh`

## Appendix C: Historical Evidence Window
- Window ID: `N/A`
- Time Range: `N/A` to `N/A`
- Role: most influential historical evidence window for this assessment
- Feature-Level Attribution Confidence: `N/A` (distinct from report-level `MEDIUM`)
- Ranking Criteria: ranked by counterfactual sensitivity score


---
**Scores:** {}
