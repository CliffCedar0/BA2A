# RF vs RF(SABER) LLM Audit Comparison Appendix Tables

## Table A1. Battery Audit Factuality

| Arm | Model | Claim Support Precision | Numeric Fidelity | Unsupported Claim Rate |
| --- | --- | --- | --- | --- |
| rf_path_a | Random Forest | 0.2000 | 0.1000 | 0.7917 |
| rf_saber_path_a | Random Forest (SABER) | 0.5600 | 0.1000 | **0.0000** |
| rf_saber_path_b | Random Forest (SABER) | **0.9857** | **1.0000** | **0.0000** |

## Table A2. Battery Audit Grounding

| Arm | Model | Explicit Evidence Ref Resolution Rate | Explicit Claim-to-Evidence Completeness | Implicit Evidence Mapping Rate | Traceability |
| --- | --- | --- | --- | --- | --- |
| rf_path_a | Random Forest | 0.0000 | 0.0000 | 0.1000 | 0.1653 |
| rf_saber_path_a | Random Forest (SABER) | 0.0000 | 0.0000 | 0.2454 | 0.1543 |
| rf_saber_path_b | Random Forest (SABER) | **0.9617** | **1.0000** | **1.0000** | **1.0000** |

## Table A3. Battery Audit Governance

| Arm | Model | Implicit Boundary Declaration Coverage | Implicit Decision-Gating Accuracy | Explicit Policy Citation Validity | Explicit Jurisdiction Consistency | Implicit Policy Grounding Rate |
| --- | --- | --- | --- | --- | --- | --- |
| rf_path_a | Random Forest | 0.2000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |
| rf_saber_path_a | Random Forest (SABER) | 0.6167 | 0.1000 | 0.0000 | 0.0000 | 0.4000 |
| rf_saber_path_b | Random Forest (SABER) | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |

## Table A4. Evidence Package Consumption

| Arm | Model | Physical-Evidence Mention Rate | Uncertainty Mention Rate | Data-Quality Mention Rate |
| --- | --- | --- | --- | --- |
| rf_path_a | Random Forest | 0.0000 | 0.0000 | 0.2000 |
| rf_saber_path_a | Random Forest (SABER) | 0.0750 | 0.8333 | 0.4000 |
| rf_saber_path_b | Random Forest (SABER) | **1.0000** | **1.0000** | **1.0000** |

## Table A5. Full Exported Report Paths

| Vehicle ID | Sample Index | RF PathA | RF(SABER) PathA | RF(SABER) PathB |
| --- | --- | --- | --- | --- |
| car_5 | 0 | /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260329_231900_source10_rf_vs_rf_saber_llm_compare_validation_v2/raw/source/audit_reports/rf_path_a/car_5_sample0_rf_path_a_20260329T230549.md | /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260329_231900_source10_rf_vs_rf_saber_llm_compare_validation_v2/raw/source/audit_reports/rf_saber_path_a/car_5_sample0_rf_saber_path_a_20260329T230549.md | /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260329_231900_source10_rf_vs_rf_saber_llm_compare_validation_v2/raw/source/audit_reports/rf_saber_path_b/car_5_sample0_rf_saber_path_b_20260329T230549.md |
| car_23 | 1 | /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260329_231900_source10_rf_vs_rf_saber_llm_compare_validation_v2/raw/source/audit_reports/rf_path_a/car_23_sample1_rf_path_a_20260329T230549.md | /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260329_231900_source10_rf_vs_rf_saber_llm_compare_validation_v2/raw/source/audit_reports/rf_saber_path_a/car_23_sample1_rf_saber_path_a_20260329T230549.md | /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260329_231900_source10_rf_vs_rf_saber_llm_compare_validation_v2/raw/source/audit_reports/rf_saber_path_b/car_23_sample1_rf_saber_path_b_20260329T230549.md |
| car_25 | 2 | /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260329_231900_source10_rf_vs_rf_saber_llm_compare_validation_v2/raw/source/audit_reports/rf_path_a/car_25_sample2_rf_path_a_20260329T230549.md | /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260329_231900_source10_rf_vs_rf_saber_llm_compare_validation_v2/raw/source/audit_reports/rf_saber_path_a/car_25_sample2_rf_saber_path_a_20260329T230549.md | /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260329_231900_source10_rf_vs_rf_saber_llm_compare_validation_v2/raw/source/audit_reports/rf_saber_path_b/car_25_sample2_rf_saber_path_b_20260329T230549.md |
| car_29 | 3 | /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260329_231900_source10_rf_vs_rf_saber_llm_compare_validation_v2/raw/source/audit_reports/rf_path_a/car_29_sample3_rf_path_a_20260329T230549.md | /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260329_231900_source10_rf_vs_rf_saber_llm_compare_validation_v2/raw/source/audit_reports/rf_saber_path_a/car_29_sample3_rf_saber_path_a_20260329T230549.md | /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260329_231900_source10_rf_vs_rf_saber_llm_compare_validation_v2/raw/source/audit_reports/rf_saber_path_b/car_29_sample3_rf_saber_path_b_20260329T230549.md |
| car_35 | 4 | /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260329_231900_source10_rf_vs_rf_saber_llm_compare_validation_v2/raw/source/audit_reports/rf_path_a/car_35_sample4_rf_path_a_20260329T230549.md | /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260329_231900_source10_rf_vs_rf_saber_llm_compare_validation_v2/raw/source/audit_reports/rf_saber_path_a/car_35_sample4_rf_saber_path_a_20260329T230549.md | /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260329_231900_source10_rf_vs_rf_saber_llm_compare_validation_v2/raw/source/audit_reports/rf_saber_path_b/car_35_sample4_rf_saber_path_b_20260329T230549.md |
| car_56 | 5 | /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260329_231900_source10_rf_vs_rf_saber_llm_compare_validation_v2/raw/source/audit_reports/rf_path_a/car_56_sample5_rf_path_a_20260329T230549.md | /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260329_231900_source10_rf_vs_rf_saber_llm_compare_validation_v2/raw/source/audit_reports/rf_saber_path_a/car_56_sample5_rf_saber_path_a_20260329T230549.md | /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260329_231900_source10_rf_vs_rf_saber_llm_compare_validation_v2/raw/source/audit_reports/rf_saber_path_b/car_56_sample5_rf_saber_path_b_20260329T230549.md |
| car_62 | 6 | /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260329_231900_source10_rf_vs_rf_saber_llm_compare_validation_v2/raw/source/audit_reports/rf_path_a/car_62_sample6_rf_path_a_20260329T230549.md | /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260329_231900_source10_rf_vs_rf_saber_llm_compare_validation_v2/raw/source/audit_reports/rf_saber_path_a/car_62_sample6_rf_saber_path_a_20260329T230549.md | /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260329_231900_source10_rf_vs_rf_saber_llm_compare_validation_v2/raw/source/audit_reports/rf_saber_path_b/car_62_sample6_rf_saber_path_b_20260329T230549.md |
| car_69 | 7 | /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260329_231900_source10_rf_vs_rf_saber_llm_compare_validation_v2/raw/source/audit_reports/rf_path_a/car_69_sample7_rf_path_a_20260329T230549.md | /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260329_231900_source10_rf_vs_rf_saber_llm_compare_validation_v2/raw/source/audit_reports/rf_saber_path_a/car_69_sample7_rf_saber_path_a_20260329T230549.md | /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260329_231900_source10_rf_vs_rf_saber_llm_compare_validation_v2/raw/source/audit_reports/rf_saber_path_b/car_69_sample7_rf_saber_path_b_20260329T230549.md |
| car_163 | 8 | /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260329_231900_source10_rf_vs_rf_saber_llm_compare_validation_v2/raw/source/audit_reports/rf_path_a/car_163_sample8_rf_path_a_20260329T230549.md | /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260329_231900_source10_rf_vs_rf_saber_llm_compare_validation_v2/raw/source/audit_reports/rf_saber_path_a/car_163_sample8_rf_saber_path_a_20260329T230549.md | /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260329_231900_source10_rf_vs_rf_saber_llm_compare_validation_v2/raw/source/audit_reports/rf_saber_path_b/car_163_sample8_rf_saber_path_b_20260329T230549.md |
| car_187 | 9 | /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260329_231900_source10_rf_vs_rf_saber_llm_compare_validation_v2/raw/source/audit_reports/rf_path_a/car_187_sample9_rf_path_a_20260329T230549.md | /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260329_231900_source10_rf_vs_rf_saber_llm_compare_validation_v2/raw/source/audit_reports/rf_saber_path_a/car_187_sample9_rf_saber_path_a_20260329T230549.md | /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260329_231900_source10_rf_vs_rf_saber_llm_compare_validation_v2/raw/source/audit_reports/rf_saber_path_b/car_187_sample9_rf_saber_path_b_20260329T230549.md |

Metric rows CSV: `/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260329_231900_source10_rf_vs_rf_saber_llm_compare_validation_v2_v2/summary/battery_audit_metric_rows.csv`

Manifest: `/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260329_231900_source10_rf_vs_rf_saber_llm_compare_validation_v2_v2/raw/source/audit_reports/audit_manifest.json`
