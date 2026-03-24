# Evidence Schema

Every BatteryClaw audit artifact should preserve these top-level fields:

- `source_files`
- `vehicle_id`
- `segment_id`
- `label_method`
- `ocv_status`
- `voltage_window`
- `quality_flags`
- `modalities_present`
- `soh_estimate`
- `uncertainty`
- `evaluation_metrics`
- `applicability_boundary`
- `claim_trace`
- `artifact_hashes`

Interpretation rules:

- If a required voltage span or charging segment is missing, return `status=insufficient_evidence`.
- If OCV data are unavailable but the fallback workflow is still used, mark `ocv_status=fallback_bms_soc` and downgrade uncertainty/confidence.
- `claim_trace` should map each report claim to explicit evidence fields.
