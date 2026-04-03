# Generalization Evaluation

This note tests the paper's second innovation as a **transferable audit framework with shift-aware admissibility and credibility governance**. It reuses the latest real no-LLM source benchmark, cross-dataset transfer run, and two-level credibility rerun outputs.

## Evaluation Inputs

- Source benchmark: `/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/1000_result/raw/source_benchmark.json`
- Cross-dataset transfer: `/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260403_rerun_cross_dataset_fullmodels_1000_no_llm/cross_dataset_results.json`
- Source admissibility: `/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260403_two_level_credibility_rerun_no_llm/summary/source_audit_admissibility_summary.json`
- Source conditional credibility: `/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260403_two_level_credibility_rerun_no_llm/summary/source_conditional_process_credibility_summary.json`
- Cross admissibility: `/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260403_two_level_credibility_rerun_no_llm/summary/cross_dataset_audit_admissibility_summary.json`
- Cross conditional credibility: `/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260403_two_level_credibility_rerun_no_llm/summary/cross_dataset_conditional_process_credibility_summary.json`

## Table 1. Source Anchor and Cross-Dataset Transfer Stability

| Check | Result | Interpretation |
| --- | --- | --- |
| Best source MAPE anchor | `Random Forest (SABER)` = `0.8080` | Source-domain predictor/evidence backbone remains competitive before transfer. |
| Best source RMSE anchor | `GPR (SABER)` = `0.0124` | Source-domain baseline is strong enough to support later transfer analysis. |
| Best source Max AE anchor | `RNN` = `0.0638` | Worst-case source error remains bounded before external transfer. |
| Non-collapsed SABER models on target | `5/6` | SABER transfer does not collapse globally under external shift. |
| Non-collapsed standalone models on target | `4/9` | Standalone transfer is less stable overall than SABER on the same target domain. |
| Most balanced SABER transfer candidate | `Random Forest (SABER)`; spread=`0.3078`, unique ratio=`0.8395`, collapse=`No` | Best trade-off between non-collapse, spread, and output diversity on target data. |
| Highest target-side uniqueness | `GB (SABER)`; unique ratio=`0.9043`, collapse=`No` | Shows SABER can maintain rich non-degenerate output on the external domain. |
| Largest non-collapsed spread | `SVR (SABER)` and `GPR (SABER)`; spread=`0.5000` / `0.5000` | External transfer remains operational even in high-variance settings, though not always balanced. |

## Table 2. Automatic Domain-Shift Detection

| Feature | z-score | Source Mean | Target Mean | Interpretation |
| --- | --- | --- | --- | --- |
| `duration_seconds` | `2545.54` | `1270.0000` | `3815.5401` | severe shift |
| `max_totalvoltage_v` | `82.91` | `85.7730` | `398.4262` | severe shift |
| `mean_totalvoltage_v` | `81.06` | `85.2488` | `380.4312` | severe shift |
| `odometer_end_km` | `59.70` | `110431.7110` | `3091829.6296` | severe shift |
| `charge_curve_slope` | `32.82` | `0.0011` | `0.1003` | severe shift |

## Table 3. Audit Admissibility Under Domain Shift

| Domain | Samples | Completed | Errors | Pass | Restricted | Block | Dominant Bottleneck | Top Block Reasons |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Source | `1000` | `1000` | `0` | `65` | `0` | `935` | `triage` | `triage_block` (935); `full_charge_missing` (880); `voltage_window_missing` (769) |
| Cross-dataset | `324` | `321` | `3` | `0` | `0` | `321` | `triage` | `triage_block` (321); `charging_segment_missing` (315); `voltage_window_missing` (6) |

## Table 4. Conditional Process Credibility on Admissible Evidence

| Domain | Evaluable Samples | Mean Overall | Mean Perception | Mean Computation | Mean Audit | Dominant Bottleneck | Interpretation |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Source | `65` | `0.7000` | `0.9825` | `0.7000` | `1.0000` | `computation` | Admissible source samples remain auditable; the main remaining bottleneck is `computation`, not `audit` generation. |
| Cross-dataset | `0` | `N/A` | `N/A` | `N/A` | `N/A` | `N/A` | No target samples met audit admissibility under current evidence requirements. |

## Table 5. Generalization Claim Check

| Claim | Evidence | Verdict |
| --- | --- | --- |
| The framework remains operational across datasets | Cross-dataset run completed `321/324` target segments and retained `5/6` non-collapsed SABER models. | Supported |
| The framework can automatically detect distribution shift | Top target-side shift indicators reached z-scores up to `2545.54` with multiple features above `5`. | Supported |
| Generalization is governed rather than blindly trusted | Source admissibility: `65/1000` pass; cross admissibility: `0/321` pass. | Supported |
| External-domain outputs degrade conservatively under shift | Cross-dataset admissible samples = `0`; blocked target samples are not forced into normal credibility scoring. | Supported |
| Conditional credibility remains meaningful on admissible evidence | Source admissible cases retained mean conditional credibility `0.7000` with `computation` as the dominant bottleneck. | Supported |

## Overall Interpretation

This evaluation supports the paper's generalization claim in the audit sense: the same evidence interface and audit core remain reusable across domains, cross-dataset transfer does not globally collapse, and the framework reacts to external shift by conservative admissibility screening rather than by overconfident audit output.
