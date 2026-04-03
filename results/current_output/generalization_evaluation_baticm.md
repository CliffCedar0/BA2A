# Generalization Evaluation (BatICM)

This note extends the paper's second innovation to a **second external target domain**. BatICM is treated as an unlabeled target battery domain, so the evaluation is framed as **transfer behavior plus shift-aware admissibility and credibility governance**, not as cross-domain accuracy.

## Evaluation Inputs

- Source benchmark: `/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/1000_result/raw/source_benchmark.json`
- BatICM transfer: `/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260403_rerun_cross_dataset_baticm_1000_no_llm/baticm_cross_dataset_results.json`
- Source admissibility: `/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260403_two_level_credibility_rerun_no_llm/summary/source_audit_admissibility_summary.json`
- Source conditional credibility: `/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260403_two_level_credibility_rerun_no_llm/summary/source_conditional_process_credibility_summary.json`
- BatICM admissibility: `/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260403_rerun_cross_dataset_baticm_1000_no_llm/summary/baticm_audit_admissibility_summary.json`
- BatICM conditional credibility: `/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260403_rerun_cross_dataset_baticm_1000_no_llm/summary/baticm_conditional_process_credibility_summary.json`

## Table 1. Source Anchor and BatICM Transfer Stability

| Check | Result | Interpretation |
| --- | --- | --- |
| Best source MAPE anchor | `Random Forest (SABER)` = `0.8080` | Source-domain predictor/evidence backbone remains competitive before external transfer. |
| Best source RMSE anchor | `GPR (SABER)` = `0.0124` | Source-domain baseline is strong enough to support later BatICM transfer analysis. |
| Best source Max AE anchor | `RNN` = `0.0638` | Worst-case source error remains bounded before the second external-domain test. |
| Non-collapsed SABER models on BatICM | `6/6` | SABER transfer does not collapse globally under the second external domain. |
| Non-collapsed standalone models on BatICM | `4/9` | Standalone transfer is less stable overall than SABER on the same target domain. |
| Most balanced SABER transfer candidate | `Random Forest (SABER)`; spread=`0.1172`, unique ratio=`0.5350`, collapse=`No` | Best trade-off between non-collapse, spread, and output diversity on BatICM. |
| Highest target-side uniqueness | `GB (SABER)`; unique ratio=`0.6940`, collapse=`No` | Shows SABER can preserve non-degenerate target-side variation on BatICM. |

## Table 2. Automatic Domain-Shift Detection

| Feature | z-score | Source Mean | Target Mean | Interpretation |
| --- | --- | --- | --- | --- |
| `duration_seconds` | `1088.57` | `1270.0000` | `2358.5740` | severe shift |
| `max_totalvoltage_v` | `73.55` | `85.7730` | `363.1459` | severe shift |
| `mean_totalvoltage_v` | `73.46` | `85.2488` | `352.7499` | severe shift |
| `resistance_proxy` | `5.68` | `0.0021` | `0.0228` | severe shift |
| `voltage_trend_slope` | `3.56` | `0.0122` | `0.0592` | moderate shift |

## Table 3. BatICM Audit Admissibility Under Domain Shift

| Domain | Samples | Completed | Errors | Pass | Restricted | Block | Dominant Bottleneck | Top Block Reasons |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Source | `1000` | `1000` | `0` | `65` | `0` | `935` | `triage` | `triage_block` (935); `full_charge_missing` (880); `voltage_window_missing` (769) |
| BatICM | `1000` | `1000` | `0` | `146` | `0` | `854` | `triage` | `triage_block` (854); `full_charge_missing` (692); `voltage_window_missing` (674) |

## Table 4. BatICM Conditional Process Credibility on Admissible Evidence

| Domain | Evaluable Samples | Mean Overall | Mean Perception | Mean Computation | Mean Audit | Dominant Bottleneck | Interpretation |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Source | `65` | `0.7000` | `0.9825` | `0.7000` | `1.0000` | `computation` | Admissible source samples remain auditable; the main remaining bottleneck is `computation`, not `audit` generation. |
| BatICM | `146` | `0.6993` | `0.9000` | `0.6993` | `1.0000` | `computation` | Admissible BatICM samples retain interpretable process credibility under the same audit core. |

## Table 5. Generalization Claim Check

| Claim | Evidence | Verdict |
| --- | --- | --- |
| The framework remains reusable on a second external battery domain | BatICM run retained `6/6` non-collapsed SABER models without changing the audit core. | Supported |
| The framework can automatically detect domain shift on BatICM | Top target-side shift indicators reached z-scores up to `1088.57`. | Supported |
| Generalization is governed rather than blindly trusted | Source admissibility: `65/1000` pass; BatICM admissibility: `146/1000` pass. | Supported |
| External-domain outputs degrade conservatively under shift | BatICM admissible samples = `146` and blocked samples are not forced into normal credibility scoring. | Supported |
| This is a transfer-governance result, not a cross-domain accuracy claim | BatICM is an unlabeled external target, so no target-side ground truth accuracy claim is made. | Supported |

## Overall Interpretation

This evaluation supports the paper's generalization claim at the framework level: the same evidence interface and audit core are reused on BatICM, the transfer stack does not globally collapse, and the framework responds to the second external domain through shift-aware admissibility and conditional credibility governance rather than through overconfident audit output.
