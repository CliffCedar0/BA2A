# RF vs RF(SABER) LLM Audit Comparison Appendix Tables

## Table A1. Battery Audit Factuality

| Arm | Model | Claim Support Precision | Numeric Fidelity | Unsupported Claim Rate |
| --- | --- | --- | --- | --- |
| rf_path_a | Random Forest | 0.0000 | 0.0000 | 1.0000 |
| rf_saber_path_a | Random Forest (SABER) | 0.4795 | 0.0000 | **0.0000** |
| rf_saber_path_b | Random Forest (SABER) | **0.8428** | **1.0000** | **0.0000** |

## Table A2. Battery Audit Grounding

| Arm | Model | Explicit Evidence Ref Resolution Rate | Explicit Claim-to-Evidence Completeness | Implicit Evidence Mapping Rate | Traceability |
| --- | --- | --- | --- | --- | --- |
| rf_path_a | Random Forest | 0.0000 | 0.0000 | 0.0000 | 0.1669 |
| rf_saber_path_a | Random Forest (SABER) | 0.0000 | 0.0000 | 0.1727 | 0.1510 |
| rf_saber_path_b | Random Forest (SABER) | **0.9630** | **1.0000** | **0.8182** | **1.0000** |

## Table A3. Battery Audit Governance

| Arm | Model | Implicit Boundary Declaration Coverage | Implicit Decision-Gating Accuracy | Explicit Policy Citation Validity | Explicit Jurisdiction Consistency | Implicit Policy Grounding Rate |
| --- | --- | --- | --- | --- | --- | --- |
| rf_path_a | Random Forest | 0.2000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |
| rf_saber_path_a | Random Forest (SABER) | 0.5333 | 0.1000 | 0.0000 | 0.0000 | 0.6000 |
| rf_saber_path_b | Random Forest (SABER) | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |

## Table A4. Evidence Package Consumption

| Arm | Model | Physical-Evidence Mention Rate | Uncertainty Mention Rate | Data-Quality Mention Rate |
| --- | --- | --- | --- | --- |
| rf_path_a | Random Forest | 0.0000 | 0.0000 | 0.2000 |
| rf_saber_path_a | Random Forest (SABER) | 0.0000 | 0.9000 | 0.5000 |
| rf_saber_path_b | Random Forest (SABER) | **0.5000** | **1.0000** | **1.0000** |

## Table A5. Battery Audit Credibility

| Arm | Model | Audit Credibility Score | Claim Verifiability | Grounding Completeness | Governance Alignment | Policy Support Strength |
| --- | --- | --- | --- | --- | --- | --- |
| rf_path_a | Random Forest | 0.0622 | 0.1669 | 0.0417 | 0.0400 | 0.0000 |
| rf_saber_path_a | Random Forest (SABER) | 0.2696 | 0.1510 | 0.0809 | 0.2467 | **0.6000** |
| rf_saber_path_b | Random Forest (SABER) | **0.8863** | **1.0000** | **0.9453** | **1.0000** | **0.6000** |

## Table A6. Full Exported Report Paths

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

Metric rows CSV: `/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260408_122732_source1000_rf_vs_rf_saber_llm_compare/summary/battery_audit_metric_rows.csv`

Manifest: `/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260408_122732_source1000_rf_vs_rf_saber_llm_compare/raw/source/audit_reports/audit_manifest.json`
