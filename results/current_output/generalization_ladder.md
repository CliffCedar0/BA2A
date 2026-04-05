# Generalization Ladder

This page compresses the paper's second innovation into a single **generalization governance ladder**. It is not a cross-domain accuracy ladder. Instead, it shows how the same audit core moves from the reference domain to the first external target and then to the second external target while remaining shift-aware and conservatively governed.

## Inputs

- Source admissibility: `/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260403_two_level_credibility_rerun_no_llm/summary/source_audit_admissibility_summary.json`
- Source conditional credibility: `/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260403_two_level_credibility_rerun_no_llm/summary/source_conditional_process_credibility_summary.json`
- vin93 transfer: `/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260403_rerun_cross_dataset_fullmodels_1000_no_llm/cross_dataset_results.json`
- vin93 admissibility: `/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260403_two_level_credibility_rerun_no_llm/summary/cross_dataset_audit_admissibility_summary.json`
- vin93 conditional credibility: `/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260403_two_level_credibility_rerun_no_llm/summary/cross_dataset_conditional_process_credibility_summary.json`
- BatICM transfer: `/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260403_rerun_cross_dataset_baticm_1000_no_llm/baticm_cross_dataset_results.json`
- BatICM admissibility: `/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260403_rerun_cross_dataset_baticm_1000_no_llm/summary/baticm_audit_admissibility_summary.json`
- BatICM conditional credibility: `/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260403_rerun_cross_dataset_baticm_1000_no_llm/summary/baticm_conditional_process_credibility_summary.json`

## Table 1. Generalization Governance Ladder

| Domain | Role | Shift Intensity | Non-collapsed SABER Models | Admissible Ratio | Evaluable Ratio | Interpretation |
| --- | --- | --- | --- | --- | --- | --- |
| Source | Reference domain | `0.00 (reference)` | `N/A (reference)` | `0.0650 (65/1000)` | `0.0650 (65/1000)` | Reference-domain baseline for evidence and governance. Benchmark-usable windows are not automatically audit-admissible. |
| vin93 | External target 1 | `2545.54` | `5/6` | `0.0000 (0/321)` | `0.0000 (0/321)` | First external target under strong shift; transfer remains operational, but governance blocks all target-side audit use under current evidence requirements. |
| BatICM | External target 2 | `1088.57` | `6/6` | `0.1460 (146/1000)` | `0.1460 (146/1000)` | Second external target shows reusable audit-core behavior with conservative gating and a non-zero admissible/evaluable subset. |

## Table 2. How To Read This Ladder

| Rule | Meaning |
| --- | --- |
| `source` is reference | It anchors the framework but does not participate in target-side collapse comparison. |
| `vin93` and `BatICM` are external targets | Their rows summarize **transfer behavior + governance**, not cross-domain accuracy. |
| `Non-collapsed SABER Models` is SABER-only | This isolates framework-level transfer stability instead of mixing in standalone baselines. |

## Shift Notes

- `vin93` top shifted feature: `duration_seconds` with max absolute z-score `2545.54`.
- `BatICM` top shifted feature: `duration_seconds` with max absolute z-score `1088.57`.

## Interpretation

The ladder should be read as a framework-level generalization result. Generalization here does not mean that external domains automatically receive high-confidence audit output. It means the same evidence interface and audit core remain reusable, SABER transfer stays non-collapsed on external targets, and stronger shift leads to more conservative admissibility and conditional credibility outcomes rather than overconfident reporting.
