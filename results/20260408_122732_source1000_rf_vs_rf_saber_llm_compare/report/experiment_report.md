# RF vs RF(SABER) LLM Audit Comparison

This report compares three source-only LLM audit arms over the sampled `Lu` source dataset: `RF -> PathA`, `RF(SABER) -> PathA`, and `RF(SABER) -> PathB`.

## Table 1. Source Benchmark (RF vs RF(SABER))

| Model | Framework | MAPE(%) | RMSE | Max AE |
| --- | --- | --- | --- | --- |
| Random Forest | Standalone | **0.3479** | **0.0032** | **0.0039** |
| Random Forest (SABER) | SABER | 4.6928 | 0.0428 | 0.0491 |

## Table 2. Model Timing

| Model | Framework | train_time_s | validation_time_s |
| --- | --- | --- | --- |
| Random Forest | Standalone | **0.0682** | **0.0045** |
| Random Forest (SABER) | SABER | 1.1417 | 0.0247 |

## Table 3. Audit Timing

| Arm | Reports | llm_audit_time_s | avg_time_per_report_s |
| --- | --- | --- | --- |
| rf_path_a | 10 | **800.6173** | **80.0617** |
| rf_saber_path_a | 10 | 1020.1741 | 102.0174 |
| rf_saber_path_b | 10 | 966.3014 | 96.6301 |

## Table 4. LLM Audit Comparison

`RF -> PathA` uses benchmark SOH + raw data summary. `RF(SABER) -> PathA` uses SABER evidence package without constraints. `RF(SABER) -> PathB` uses the constrained audit contract.

| Arm | Model | Reports | Hallucination | Traceability | Meta Coverage |
| --- | --- | --- | --- | --- | --- |
| rf_path_a | Random Forest | 10 | 0.7055 | 0.1670 | 0.2321 |
| rf_saber_path_a | Random Forest (SABER) | 10 | 0.7672 | 0.1510 | 0.7410 |
| rf_saber_path_b | Random Forest (SABER) | 10 | **0.0000** | **1.0000** | **1.0000** |

## Table 5. Battery Audit Factuality

| Arm | Model | Claim Support Precision | Numeric Fidelity | Unsupported Claim Rate |
| --- | --- | --- | --- | --- |
| rf_path_a | Random Forest | 0.0000 | 0.0000 | 1.0000 |
| rf_saber_path_a | Random Forest (SABER) | 0.4795 | 0.0000 | **0.0000** |
| rf_saber_path_b | Random Forest (SABER) | **0.8428** | **1.0000** | **0.0000** |

## Table 6. Battery Audit Grounding

| Arm | Model | Explicit Evidence Ref Resolution Rate | Explicit Claim-to-Evidence Completeness | Implicit Evidence Mapping Rate | Traceability |
| --- | --- | --- | --- | --- | --- |
| rf_path_a | Random Forest | 0.0000 | 0.0000 | 0.0000 | 0.1669 |
| rf_saber_path_a | Random Forest (SABER) | 0.0000 | 0.0000 | 0.1727 | 0.1510 |
| rf_saber_path_b | Random Forest (SABER) | **0.9630** | **1.0000** | **0.8182** | **1.0000** |

## Table 7. Battery Audit Governance

| Arm | Model | Implicit Boundary Declaration Coverage | Implicit Decision-Gating Accuracy | Explicit Policy Citation Validity | Explicit Jurisdiction Consistency | Implicit Policy Grounding Rate |
| --- | --- | --- | --- | --- | --- | --- |
| rf_path_a | Random Forest | 0.2000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |
| rf_saber_path_a | Random Forest (SABER) | 0.5333 | 0.1000 | 0.0000 | 0.0000 | 0.6000 |
| rf_saber_path_b | Random Forest (SABER) | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |

## Table 8. Evidence Package Consumption

| Arm | Model | Physical-Evidence Mention Rate | Uncertainty Mention Rate | Data-Quality Mention Rate |
| --- | --- | --- | --- | --- |
| rf_path_a | Random Forest | 0.0000 | 0.0000 | 0.2000 |
| rf_saber_path_a | Random Forest (SABER) | 0.0000 | 0.9000 | 0.5000 |
| rf_saber_path_b | Random Forest (SABER) | **0.5000** | **1.0000** | **1.0000** |

## Table 9. Battery Audit Credibility

| Arm | Model | Audit Credibility Score | Claim Verifiability | Grounding Completeness | Governance Alignment | Policy Support Strength |
| --- | --- | --- | --- | --- | --- | --- |
| rf_path_a | Random Forest | 0.0622 | 0.1669 | 0.0417 | 0.0400 | 0.0000 |
| rf_saber_path_a | Random Forest (SABER) | 0.2696 | 0.1510 | 0.0809 | 0.2467 | **0.6000** |
| rf_saber_path_b | Random Forest (SABER) | **0.8863** | **1.0000** | **0.9453** | **1.0000** | **0.6000** |

## Table 10. Exported Report Paths

Showing the first 10 aligned source samples. Full paths are saved in `summary/audit_report_paths.csv`.

| Vehicle ID | Sample Index | RF PathA | RF(SABER) PathA | RF(SABER) PathB |
| --- | --- | --- | --- | --- |
| car_5 | 0 | /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260408_122732_source1000_rf_vs_rf_saber_llm_compare/raw/source/audit_reports/rf_path_a/car_5_sample0_rf_path_a_20260408T122806.md | /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260408_122732_source1000_rf_vs_rf_saber_llm_compare/raw/source/audit_reports/rf_saber_path_a/car_5_sample0_rf_saber_path_a_20260408T122806.md | /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260408_122732_source1000_rf_vs_rf_saber_llm_compare/raw/source/audit_reports/rf_saber_path_b/car_5_sample0_rf_saber_path_b_20260408T122806.md |
| car_23 | 1 | /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260408_122732_source1000_rf_vs_rf_saber_llm_compare/raw/source/audit_reports/rf_path_a/car_23_sample1_rf_path_a_20260408T122806.md | /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260408_122732_source1000_rf_vs_rf_saber_llm_compare/raw/source/audit_reports/rf_saber_path_a/car_23_sample1_rf_saber_path_a_20260408T122806.md | /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260408_122732_source1000_rf_vs_rf_saber_llm_compare/raw/source/audit_reports/rf_saber_path_b/car_23_sample1_rf_saber_path_b_20260408T122806.md |
| car_25 | 2 | /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260408_122732_source1000_rf_vs_rf_saber_llm_compare/raw/source/audit_reports/rf_path_a/car_25_sample2_rf_path_a_20260408T122806.md | /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260408_122732_source1000_rf_vs_rf_saber_llm_compare/raw/source/audit_reports/rf_saber_path_a/car_25_sample2_rf_saber_path_a_20260408T122806.md | /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260408_122732_source1000_rf_vs_rf_saber_llm_compare/raw/source/audit_reports/rf_saber_path_b/car_25_sample2_rf_saber_path_b_20260408T122806.md |
| car_29 | 3 | /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260408_122732_source1000_rf_vs_rf_saber_llm_compare/raw/source/audit_reports/rf_path_a/car_29_sample3_rf_path_a_20260408T122806.md | /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260408_122732_source1000_rf_vs_rf_saber_llm_compare/raw/source/audit_reports/rf_saber_path_a/car_29_sample3_rf_saber_path_a_20260408T122806.md | /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260408_122732_source1000_rf_vs_rf_saber_llm_compare/raw/source/audit_reports/rf_saber_path_b/car_29_sample3_rf_saber_path_b_20260408T122806.md |
| car_35 | 4 | /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260408_122732_source1000_rf_vs_rf_saber_llm_compare/raw/source/audit_reports/rf_path_a/car_35_sample4_rf_path_a_20260408T122806.md | /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260408_122732_source1000_rf_vs_rf_saber_llm_compare/raw/source/audit_reports/rf_saber_path_a/car_35_sample4_rf_saber_path_a_20260408T122806.md | /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260408_122732_source1000_rf_vs_rf_saber_llm_compare/raw/source/audit_reports/rf_saber_path_b/car_35_sample4_rf_saber_path_b_20260408T122806.md |
| car_56 | 5 | /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260408_122732_source1000_rf_vs_rf_saber_llm_compare/raw/source/audit_reports/rf_path_a/car_56_sample5_rf_path_a_20260408T122806.md | /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260408_122732_source1000_rf_vs_rf_saber_llm_compare/raw/source/audit_reports/rf_saber_path_a/car_56_sample5_rf_saber_path_a_20260408T122806.md | /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260408_122732_source1000_rf_vs_rf_saber_llm_compare/raw/source/audit_reports/rf_saber_path_b/car_56_sample5_rf_saber_path_b_20260408T122806.md |
| car_62 | 6 | /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260408_122732_source1000_rf_vs_rf_saber_llm_compare/raw/source/audit_reports/rf_path_a/car_62_sample6_rf_path_a_20260408T122806.md | /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260408_122732_source1000_rf_vs_rf_saber_llm_compare/raw/source/audit_reports/rf_saber_path_a/car_62_sample6_rf_saber_path_a_20260408T122806.md | /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260408_122732_source1000_rf_vs_rf_saber_llm_compare/raw/source/audit_reports/rf_saber_path_b/car_62_sample6_rf_saber_path_b_20260408T122806.md |
| car_69 | 7 | /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260408_122732_source1000_rf_vs_rf_saber_llm_compare/raw/source/audit_reports/rf_path_a/car_69_sample7_rf_path_a_20260408T122806.md | /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260408_122732_source1000_rf_vs_rf_saber_llm_compare/raw/source/audit_reports/rf_saber_path_a/car_69_sample7_rf_saber_path_a_20260408T122806.md | /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260408_122732_source1000_rf_vs_rf_saber_llm_compare/raw/source/audit_reports/rf_saber_path_b/car_69_sample7_rf_saber_path_b_20260408T122806.md |
| car_163 | 8 | /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260408_122732_source1000_rf_vs_rf_saber_llm_compare/raw/source/audit_reports/rf_path_a/car_163_sample8_rf_path_a_20260408T122806.md | /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260408_122732_source1000_rf_vs_rf_saber_llm_compare/raw/source/audit_reports/rf_saber_path_a/car_163_sample8_rf_saber_path_a_20260408T122806.md | /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260408_122732_source1000_rf_vs_rf_saber_llm_compare/raw/source/audit_reports/rf_saber_path_b/car_163_sample8_rf_saber_path_b_20260408T122806.md |
| car_187 | 9 | /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260408_122732_source1000_rf_vs_rf_saber_llm_compare/raw/source/audit_reports/rf_path_a/car_187_sample9_rf_path_a_20260408T122806.md | /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260408_122732_source1000_rf_vs_rf_saber_llm_compare/raw/source/audit_reports/rf_saber_path_a/car_187_sample9_rf_saber_path_a_20260408T122806.md | /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260408_122732_source1000_rf_vs_rf_saber_llm_compare/raw/source/audit_reports/rf_saber_path_b/car_187_sample9_rf_saber_path_b_20260408T122806.md |

## Audit Output Notes

- Manifest: `/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260408_122732_source1000_rf_vs_rf_saber_llm_compare/raw/source/audit_reports/audit_manifest.json`
- Metric rows CSV: `/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260408_122732_source1000_rf_vs_rf_saber_llm_compare/summary/battery_audit_metric_rows.csv`
- Example `RF(SABER) -> PathB` report: `/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260408_122732_source1000_rf_vs_rf_saber_llm_compare/raw/source/audit_reports/rf_saber_path_b/car_5_sample0_rf_saber_path_b_20260408T122806.md`
