# Credibility Evaluation

This note consolidates the current **two-level credibility evaluation** results used by the paper:

- `audit_admissibility`
- `conditional process credibility`

The goal is not to claim that all incoming data are trustworthy. The goal is to show that the framework:

1. distinguishes `audit-admissible` from `non-admissible` evidence, and
2. evaluates which stage remains the bottleneck for samples that are admissible.

## Evaluation Inputs

- Source admissibility:
  `/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260403_two_level_credibility_rerun_no_llm/summary/source_audit_admissibility_summary.json`
- Source conditional process credibility:
  `/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260403_two_level_credibility_rerun_no_llm/summary/source_conditional_process_credibility_summary.json`
- Cross-dataset admissibility:
  `/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260403_two_level_credibility_rerun_no_llm/summary/cross_dataset_audit_admissibility_summary.json`
- Cross-dataset conditional process credibility:
  `/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260403_two_level_credibility_rerun_no_llm/summary/cross_dataset_conditional_process_credibility_summary.json`
- Credibility vs audit validity:
  `/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260403_two_level_credibility_rerun_no_llm/summary/credibility_vs_audit_validity.json`

## Table 1. Source Audit Admissibility

Dataset: `Lu source benchmark, 1000 real source segments, no external LLM backend enabled`

| Metric | Value |
| --- | --- |
| Samples | `1000` |
| Completed | `1000` |
| Errors | `0` |
| Elapsed Seconds | `37.778` |
| Pass | `65` |
| Restricted | `0` |
| Block | `935` |
| Dominant Bottleneck Stage | `triage` (`935`) |
| Top Block Reason 1 | `triage_block` (`935`) |
| Top Block Reason 2 | `full_charge_missing` (`880`) |
| Top Block Reason 3 | `voltage_window_missing` (`769`) |

Interpretation:

- Source benchmark windows are **not automatically audit-admissible evidence**.
- The main filtering happens at `triage`, not at the downstream audit stage.

## Table 2. Source Conditional Process Credibility

Dataset: `Lu source benchmark, conditional on audit-admissible samples only`

| Metric | Value |
| --- | --- |
| Evaluable Samples | `65` |
| HIGH | `0` |
| MEDIUM | `65` |
| LOW | `0` |
| Mean Overall Credibility | `0.7000` |
| Mean Perception Credibility | `0.9825` |
| Mean Computation Credibility | `0.7000` |
| Mean Audit Credibility | `1.0000` |
| Dominant Bottleneck Stage | `computation` (`65`) |
| Top Reason 1 | `evidence_fields_incomplete` (`65`) |
| Top Reason 2 | `missing_key_metadata` (`65`) |

Interpretation:

- Once a source sample becomes admissible, the remaining bottleneck is mainly in `computation`.
- The weak point is `evidence completeness / metadata coverage`, not `audit` generation.

## Table 3. Cross-Dataset Audit Admissibility

Dataset: `Liu vin93 cross-dataset transfer, no external LLM backend enabled`

| Metric | Value |
| --- | --- |
| Samples | `324` |
| Completed | `321` |
| Errors | `3` |
| Elapsed Seconds | `19.020` |
| Pass | `0` |
| Restricted | `0` |
| Block | `321` |
| Dominant Bottleneck Stage | `triage` (`321`) |
| Top Block Reason 1 | `triage_block` (`321`) |
| Top Block Reason 2 | `charging_segment_missing` (`315`) |
| Top Block Reason 3 | `voltage_window_missing` (`6`) |

Interpretation:

- Under external transfer, the same audit core remains reusable, but the incoming evidence is **conservatively blocked**.
- This is a governance result, not a failure of the framework.

## Table 4. Cross-Dataset Conditional Process Credibility

Dataset: `Liu vin93 cross-dataset transfer, conditional on audit-admissible samples only`

| Metric | Value |
| --- | --- |
| Evaluable Samples | `0` |
| Interpretation | `No target samples met audit admissibility under current evidence requirements.` |

Interpretation:

- `0` evaluable target samples is itself a valid result.
- The framework does not force normal credibility scoring on inadmissible external evidence.

## Table 5. Credibility vs Audit Validity

Dataset: `Lu source benchmark, evaluable samples only`

| Credibility Level | N | Grounding | Governance | Traceability | Decision-Use Consistency |
| --- | --- | --- | --- | --- | --- |
| HIGH | `0` | `N/A` | `N/A` | `N/A` | `N/A` |
| MEDIUM | `65` | `1.0000` | `1.0000` | `1.0000` | `1.0000` |
| LOW | `0` | `N/A` | `N/A` | `N/A` | `N/A` |

Interpretation:

- On the currently evaluable source cases, conditional process credibility does **not conflict** with audit validity.
- This table is a secondary consistency check rather than the main source of the credibility claim.

## Overall Reading

The credibility results support the paper's governance claim in the audit sense:

- `audit_admissibility` decides whether evidence is strong enough for formal audit.
- `conditional process credibility` explains where the bottleneck lies for samples that are admissible.
- Under source conditions, a subset of samples is admissible and the main remaining weakness is `computation`.
- Under cross-dataset shift, the framework reuses the same audit core but blocks inadmissible evidence rather than producing overconfident audit output.
