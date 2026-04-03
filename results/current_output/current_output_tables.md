# Current Selected Tables

This file merges the currently selected tables for paper writing and renumbers them from `Table 1`.

Recommended paper framing:

- `Contribution 1`: an evidence-traceable A2A LLM audit workflow for battery health assessment.
- `Contribution 2`: a transferable audit framework that reuses the same audit core across battery domains and degrades conservatively through admissibility and conditional credibility under distribution shift.

Interpretation rule:

- `Table 4` is a **cross-dataset transfer behavior** table, not a cross-dataset accuracy table.
- `Table 18–21` should be read as **shift-aware governance evidence**, not as a claim that all incoming data are trustworthy.
- The second contribution is not an isolated trust module. It is the combination of unified evidence interface, reusable audit core, and conservative admissibility/credibility control under shift.

## Table 1. Source Timing

Dataset: `Lu source benchmark`  
Sample Scope: `1000` total segments, vehicle-disjoint split: `744 train / 121 val / 135 test`

| Model | Framework | Training(s) | Validation(s) | Audit/report(s) | Total(s) |
| --- | --- | --- | --- | --- | --- |
| SVR | Standalone | **0.2850** | 0.0027 | N/A | **0.2877** |
| Random Forest | Standalone | 1.5120 | 0.0151 | N/A | 1.5271 |
| GPR | Standalone | 2.4890 | 0.0033 | N/A | 2.4923 |
| CNN | Standalone | 29.2040 | 0.0244 | N/A | 29.2284 |
| RNN | Standalone | 9.1520 | 0.0078 | N/A | 9.1598 |
| LSTM | Standalone | 25.8220 | 0.0192 | N/A | 25.8412 |
| 3-Modal ResNet | Standalone | 2.1890 | 0.0013 | N/A | 2.1903 |
| Multi-modal (Liu) | Standalone | 1.0450 | **0.0008** | N/A | 1.0458 |
| SVR (SABER) | SABER (ours) | 10.9780 | 0.0105 | 38.2500 | 49.2385 |
| RF (SABER) | SABER (ours) | 11.4060 | 0.0414 | 46.1600 | 57.6074 |
| GB (SABER) | SABER (ours) | 11.3600 | 0.0085 | **35.1500** | 46.5185 |
| GPR (SABER) | SABER (ours) | 12.8210 | 0.0113 | 38.6100 | 51.4423 |
| XGBoost | Standalone | 0.3490 | 0.0023 | N/A | 0.3513 |
| XGB (SABER) | SABER (ours) | 10.9240 | 0.0090 | 46.7300 | 57.6630 |

## Table 2. Cross-Dataset Timing

Dataset: `Lu train -> Liu vin93 cross-dataset timing`  
Sample Scope: `1000` Lu training segments, with cross-dataset validation and audit on `Liu vin93`

| Model | Framework | Training(s) | Validation(s) | Audit/report(s) | Total(s) |
| --- | --- | --- | --- | --- | --- |
| SVR | Standalone | **0.2850** | 0.0045 | N/A | **0.2895** |
| Random Forest | Standalone | 1.5120 | 0.0125 | N/A | 1.5245 |
| GPR | Standalone | 2.4890 | 0.0037 | N/A | 2.4927 |
| CNN | Standalone | 29.2040 | 0.0449 | N/A | 29.2489 |
| RNN | Standalone | 9.1520 | 0.0121 | N/A | 9.1641 |
| LSTM | Standalone | 25.8220 | 0.0372 | N/A | 25.8592 |
| 3-Modal ResNet | Standalone | 2.1890 | 0.0015 | N/A | 2.1905 |
| Multi-modal (Liu) | Standalone | 1.0450 | **0.0006** | N/A | 1.0456 |
| SVR (SABER) | SABER (ours) | 10.9780 | 0.0189 | 38.2500 | 49.2469 |
| RF (SABER) | SABER (ours) | 11.4060 | 0.0422 | 46.1600 | 57.6082 |
| GB (SABER) | SABER (ours) | 11.3600 | 0.0153 | **35.1500** | 46.5253 |
| GPR (SABER) | SABER (ours) | 12.8210 | 0.0218 | 38.6100 | 51.4528 |
| XGBoost | Standalone | 0.3490 | 0.0019 | N/A | 0.3509 |
| XGB (SABER) | SABER (ours) | 10.9240 | 0.0169 | 46.7300 | 57.6709 |

## Table 3. Source Benchmark

Dataset: `Lu -> Lu Test`  
Sample Scope: `1000` total segments, evaluated on the `135`-segment source test split

| Model | Framework | MAPE(%) | RMSE | Max AE |
| --- | --- | --- | --- | --- |
| SVR | Standalone | 0.9717 | 0.0145 | 0.0691 |
| Random Forest | Standalone | 1.1238 | 0.0160 | 0.0783 |
| GPR | Standalone | 1.0594 | 0.0153 | 0.0782 |
| CNN | Standalone | 4.6328 | 0.0598 | 0.3366 |
| RNN | Standalone | 2.3797 | 0.0282 | **0.0638** |
| LSTM | Standalone | 3.0473 | 0.0363 | 0.1215 |
| 3-Modal ResNet (Lu SOTA) | Standalone | 1.9737 | 0.0273 | 0.1550 |
| Multi-modal (Liu SOTA) | Standalone | 1.7880 | 0.0220 | 0.1096 |
| XGBoost | Standalone | 1.1537 | 0.0173 | 0.0751 |
| SVR (SABER) | SABER | 1.2920 | 0.0188 | 0.1268 |
| Random Forest (SABER) | SABER | **0.8080** | 0.0127 | 0.0887 |
| GB (SABER) | SABER | 1.0893 | 0.0159 | 0.0963 |
| GPR (SABER) | SABER | 0.9078 | **0.0124** | 0.0738 |
| LSTM (SABER) | SABER | 1.9751 | 0.0235 | 0.0759 |
| XGB (SABER) | SABER | 0.9977 | 0.0139 | 0.0781 |

## Table 4. Cross-Dataset Benchmark

Dataset: `Lu train -> Liu vin93 transfer analysis`  
Sample Scope: `1000` sampled Lu source segments (`744` train / `125` val, vehicle-disjoint), evaluated on `324` Liu vin93 charging segments

No target-side ground truth exists for Liu vin93, so `SOH Mean` is **not** an accuracy metric. This table should be read as a cross-dataset transfer benchmark, where `Spread`, `Unique Ratio`, and `Collapse` indicate whether a model remains operational or collapses under distribution shift.

| Model | Framework | Segments | SOH Mean | SOH Std | Spread | Unique Ratio | Collapse |
| --- | --- | --- | --- | --- | --- | --- | --- |
| SVR | Standalone | 324 | 0.8005 | 0.0000 | 0.0000 | 0.0031 | YES |
| Random Forest | Standalone | 324 | 0.7689 | 0.0772 | 0.2772 | 0.6975 | No |
| GPR | Standalone | 324 | 0.5000 | 0.0000 | 0.0000 | 0.0031 | YES |
| CNN | Standalone | 324 | 0.5000 | 0.0000 | 0.0000 | 0.0031 | YES |
| RNN | Standalone | 324 | 0.5875 | 0.1265 | 0.3886 | 0.4537 | No |
| LSTM | Standalone | 324 | 0.8057 | 0.0301 | 0.1209 | 0.8241 | No |
| 3-Modal ResNet (Lu SOTA) | Standalone | 324 | 1.0000 | 0.0000 | 0.0000 | 0.0031 | YES |
| Multi-modal (Liu SOTA) | Standalone | 324 | 1.0000 | 0.0000 | 0.0000 | 0.0031 | YES |
| XGBoost | Standalone | 324 | 0.8007 | 0.0499 | 0.2076 | 0.8210 | No |
| SVR (SABER) | SABER | 324 | 0.9340 | 0.1655 | **0.5000** | 0.1759 | No |
| Random Forest (SABER) | SABER | 324 | 0.8084 | 0.0591 | 0.3078 | 0.8395 | No |
| GB (SABER) | SABER | 324 | 0.8181 | 0.0883 | 0.4536 | **0.9043** | No |
| GPR (SABER) | SABER | 324 | 0.9350 | 0.1658 | **0.5000** | 0.1235 | No |
| LSTM (SABER) | SABER | 324 | 0.9359 | 0.1661 | 0.5000 | 0.0463 | YES |
| XGB (SABER) | SABER | 324 | 0.8323 | 0.0832 | 0.3793 | 0.8827 | No |

## Table 5. Source LLM Audit Quality

Dataset: `Lu source test`  
Sample Scope: `15` audit reports total, with `RF (SABER)=10` and `SVR (SABER)=5`

| Model | Reports | Claims | Path A Hall | Path A Trace | Path A Meta | Path B Hall | Path B Trace | Path B Meta |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| RF (SABER) | 10 | 190 | 0.8007 | 0.0585 | **0.0156** | **0.0000** | **1.0000** | **1.0000** |
| SVR (SABER) | 5 | 95 | **0.7831** | **0.0630** | 0.0000 | **0.0000** | **1.0000** | **1.0000** |
| Overall | 15 | 285 | 0.7948 | 0.0600 | 0.0104 | **0.0000** | **1.0000** | **1.0000** |

## Table 6. Robustness Benchmark — Clean (MAPE / RMSE / Max AE)

Dataset: `Lu source robustness benchmark, clean baseline`  
Sample Scope: `1000` sampled source segments (`744` train / `121` val / `135` test), `6` SABER models, aggregated over `3` seeds; prediction robustness only, no LLM audit

| Model | MAPE(%) | RMSE | Max AE |
| --- | --- | --- | --- |
| SVR(SABER) | 1.2906 | 0.0188 | 0.1265 |
| RF(SABER) | **0.8089** | 0.0127 | 0.0889 |
| GB(SABER) | 1.0592 | 0.0158 | 0.0975 |
| XGB(SABER) | 0.9977 | 0.0139 | 0.0781 |
| GPR(SABER) | 0.9078 | **0.0124** | **0.0738** |
| LSTM(SABER) | 1.0522 | 0.0145 | 0.0999 |

## Table 7. Robustness Benchmark — 20% corruption (MAPE / RMSE / Max AE)

Dataset: `Lu source robustness benchmark, 20% corruption`  
Sample Scope: `1000` sampled source segments (`744` train / `121` val / `135` test), `6` SABER models, aggregated over `3` seeds; prediction robustness only, no LLM audit

| Model | MAPE(%) | RMSE | Max AE |
| --- | --- | --- | --- |
| SVR(SABER) | 4.6096 | 0.0708 | 0.3232 |
| RF(SABER) | **1.9488** | **0.0281** | **0.1179** |
| GB(SABER) | 2.6373 | 0.0357 | 0.1384 |
| XGB(SABER) | 2.5003 | 0.0340 | 0.1375 |
| GPR(SABER) | 9.1515 | 0.1460 | 0.4836 |
| LSTM(SABER) | 2.7463 | 0.0369 | 0.1733 |

## Table 8. Robustness Benchmark — 20% missingness (MAPE / RMSE / Max AE)

Dataset: `Lu source robustness benchmark, 20% missingness`  
Sample Scope: `1000` sampled source segments (`744` train / `121` val / `135` test), `6` SABER models, aggregated over `3` seeds; prediction robustness only, no LLM audit

| Model | MAPE(%) | RMSE | Max AE |
| --- | --- | --- | --- |
| SVR(SABER) | 1.9005 | 0.0251 | 0.1199 |
| RF(SABER) | **1.2820** | **0.0175** | 0.0811 |
| GB(SABER) | 1.5224 | 0.0197 | 0.0846 |
| XGB(SABER) | 1.4711 | 0.0185 | **0.0686** |
| GPR(SABER) | 1.6898 | 0.0246 | 0.1203 |
| LSTM(SABER) | 1.5170 | 0.0193 | 0.0855 |

## Table 9. Robustness Benchmark — 20% miss + LLM (MAPE / RMSE / Max AE)

Dataset: `Lu source robustness benchmark, 20% missingness plus LLM completion`  
Sample Scope: `1000` sampled source segments (`744` train / `121` val / `135` test), `6` SABER models, aggregated over `3` seeds; prediction robustness only, no LLM audit

| Model | MAPE(%) | RMSE | Max AE |
| --- | --- | --- | --- |
| SVR(SABER) | 2.3942 | 0.0431 | 0.3056 |
| RF(SABER) | **1.3637** | **0.0190** | **0.0819** |
| GB(SABER) | 1.7050 | 0.0245 | 0.1240 |
| XGB(SABER) | 1.7112 | 0.0258 | 0.1590 |
| GPR(SABER) | 2.5126 | 0.0595 | 0.4423 |
| LSTM(SABER) | 1.6975 | 0.0239 | 0.1261 |

## Table 10. Robustness LLM Audit — Clean (baseline)

Dataset: `Lu source test, clean baseline robustness setting`  
Sample Scope: `30` reports total in this scenario, `6` SABER models × `5` reports each

| Model | Reports | Path A Hall | Path A Trace | Path B Hall | Path B Trace |
| --- | --- | --- | --- | --- | --- |
| SVR(SABER) | 5 | 0.8272 | 0.0239 | **0.0000** | **1.0000** |
| RF(SABER) | 5 | 0.8161 | 0.0165 | **0.0000** | **1.0000** |
| GB(SABER) | 5 | 0.7963 | 0.0157 | **0.0000** | **1.0000** |
| XGB(SABER) | 5 | 0.8221 | 0.0061 | **0.0000** | **1.0000** |
| GPR(SABER) | 5 | 0.8263 | 0.0133 | **0.0000** | **1.0000** |
| LSTM(SABER) | 5 | **0.7385** | **0.0828** | **0.0000** | **1.0000** |

## Table 11. Robustness LLM Audit — 20% corruption

Dataset: `Lu source test, robustness setting with 20% corruption`  
Sample Scope: `30` reports total in this scenario, `6` SABER models × `5` reports each

| Model | Reports | Path A Hall | Path A Trace | Path B Hall | Path B Trace |
| --- | --- | --- | --- | --- | --- |
| SVR(SABER) | 5 | 0.8052 | 0.0667 | **0.0000** | **1.0000** |
| RF(SABER) | 5 | 0.8046 | 0.0374 | **0.0000** | **1.0000** |
| GB(SABER) | 5 | 0.8870 | 0.0228 | **0.0000** | **1.0000** |
| XGB(SABER) | 5 | 0.8000 | 0.0378 | **0.0000** | **1.0000** |
| GPR(SABER) | 5 | 0.8029 | 0.0548 | **0.0000** | **1.0000** |
| LSTM(SABER) | 5 | **0.7671** | **0.1408** | **0.0000** | **1.0000** |

## Table 12. Robustness LLM Audit — 20% missingness

Dataset: `Lu source test, robustness setting with 20% missingness`  
Sample Scope: `30` reports total in this scenario, `6` SABER models × `5` reports each

| Model | Reports | Path A Hall | Path A Trace | Path B Hall | Path B Trace |
| --- | --- | --- | --- | --- | --- |
| SVR(SABER) | 5 | 0.8044 | 0.0543 | **0.0000** | **1.0000** |
| RF(SABER) | 5 | 0.8357 | 0.0258 | **0.0000** | **1.0000** |
| GB(SABER) | 5 | 0.7997 | 0.0328 | **0.0000** | **1.0000** |
| XGB(SABER) | 5 | 0.8596 | 0.0412 | **0.0000** | **1.0000** |
| GPR(SABER) | 5 | 0.8336 | 0.0661 | **0.0000** | **1.0000** |
| LSTM(SABER) | 5 | **0.7638** | **0.0771** | **0.0000** | **1.0000** |

## Table 13. Robustness LLM Audit — 20% miss + LLM

Dataset: `Lu source test, robustness setting with 20% missingness plus LLM degradation`  
Sample Scope: `30` reports total in this scenario, `6` SABER models × `5` reports each

| Model | Reports | Path A Hall | Path A Trace | Path B Hall | Path B Trace |
| --- | --- | --- | --- | --- | --- |
| SVR(SABER) | 5 | **0.7620** | 0.0737 | **0.0000** | **1.0000** |
| RF(SABER) | 5 | 0.8230 | 0.0450 | **0.0000** | **1.0000** |
| GB(SABER) | 5 | 0.7705 | 0.0558 | **0.0000** | **1.0000** |
| XGB(SABER) | 5 | 0.8232 | 0.0340 | **0.0000** | **1.0000** |
| GPR(SABER) | 5 | 0.7661 | 0.0817 | **0.0000** | **1.0000** |
| LSTM(SABER) | 5 | 0.7855 | **0.1115** | **0.0000** | **1.0000** |

## Table 14. Battery Audit Factuality

Dataset: `Lu source pilot validation`  
Sample Scope: `10` aligned source samples, `30` reports total (`RF PathA=10`, `RF(SABER) PathA=10`, `RF(SABER) PathB=10`)

| Arm | Model | Claim Support Precision | Numeric Fidelity | Unsupported Claim Rate |
| --- | --- | --- | --- | --- |
| rf_path_a | Random Forest | 0.3000 | 0.2000 | 0.7917 |
| rf_saber_path_a | Random Forest (SABER) | 0.5762 | 0.2000 | **0.0000** |
| rf_saber_path_b | Random Forest (SABER) | **0.8428** | **1.0000** | **0.0000** |

## Table 15. Battery Audit Grounding

Dataset: `Lu source pilot validation`  
Sample Scope: `10` aligned source samples, `30` reports total (`RF PathA=10`, `RF(SABER) PathA=10`, `RF(SABER) PathB=10`)

| Arm | Model | Explicit Evidence Ref Resolution Rate | Explicit Claim-to-Evidence Completeness | Implicit Evidence Mapping Rate | Traceability |
| --- | --- | --- | --- | --- | --- |
| rf_path_a | Random Forest | 0.0000 | 0.0000 | 0.0750 | 0.1651 |
| rf_saber_path_a | Random Forest (SABER) | 0.0000 | 0.0000 | 0.1818 | 0.1259 |
| rf_saber_path_b | Random Forest (SABER) | **0.9630** | **1.0000** | **0.8182** | **1.0000** |

## Table 16. Battery Audit Governance

Dataset: `Lu source pilot validation`  
Sample Scope: `10` aligned source samples, `30` reports total (`RF PathA=10`, `RF(SABER) PathA=10`, `RF(SABER) PathB=10`)

| Arm | Model | Implicit Boundary Declaration Coverage | Implicit Decision-Gating Accuracy | Explicit Policy Citation Validity | Explicit Jurisdiction Consistency | Implicit Policy Grounding Rate |
| --- | --- | --- | --- | --- | --- | --- |
| rf_path_a | Random Forest | 0.2000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |
| rf_saber_path_a | Random Forest (SABER) | 0.5833 | 0.0000 | 0.0000 | 0.0000 | 0.2000 |
| rf_saber_path_b | Random Forest (SABER) | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |

## Table 17. Evidence Package Consumption
Dataset: `Lu source pilot validation`  
Sample Scope: `10` aligned source samples, `30` reports total (`RF PathA=10`, `RF(SABER) PathA=10`, `RF(SABER) PathB=10`)

| Arm | Model | Physical-Evidence Mention Rate | Uncertainty Mention Rate | Data-Quality Mention Rate |
| --- | --- | --- | --- | --- |
| rf_path_a | Random Forest | 0.0000 | 0.0000 | 0.2000 |
| rf_saber_path_a | Random Forest (SABER) | 0.0250 | 0.9000 | 0.5333 |
| rf_saber_path_b | Random Forest (SABER) | **0.5000** | **1.0000** | **1.0000** |

## Table 18. Source Audit Admissibility

Dataset: `Lu source benchmark, 1000 real source segments, no external LLM backend enabled`  
Sample Scope: `1000` unique converted source segments evaluated with the two-level credibility module (`audit_admissibility` + conditional `process_credibility`)

This table should be read as **source-domain audit admissibility screening**. It shows that benchmark-usable windows are not automatically equivalent to audit-admissible evidence.

| Metric | Value |
| --- | --- |
| Samples | 1000 |
| Completed | 1000 |
| Errors | 0 |
| Elapsed Seconds | 37.778 |
| Pass | 65 |
| Restricted | 0 |
| Block | 935 |
| Dominant Bottleneck Stage | `triage` (`935`) |
| Top Block Reason 1 | `triage_block` (`935`) |
| Top Block Reason 2 | `full_charge_missing` (`880`) |
| Top Block Reason 3 | `voltage_window_missing` (`769`) |

## Table 19. Source Conditional Process Credibility

Dataset: `Lu source benchmark, conditional on audit-admissible samples only`  
Sample Scope: `65` evaluable source samples (`pass + restricted` only; blocked samples excluded from credibility averaging)

This table should be read as **within-domain conditional process trust**: once source samples become admissible, the remaining bottleneck is mainly in `computation`, not in `audit` generation.

| Metric | Value |
| --- | --- |
| Evaluable Samples | 65 |
| Source Batch Elapsed Seconds | 37.778 |
| HIGH | 0 |
| MEDIUM | 65 |
| LOW | 0 |
| Mean Overall Credibility | 0.7000 |
| Mean Perception Credibility | 0.9825 |
| Mean Computation Credibility | 0.7000 |
| Mean Audit Credibility | 1.0000 |
| Dominant Bottleneck Stage | `computation` (`65`) |
| Top Reason 1 | `evidence_fields_incomplete` (`65`) |
| Top Reason 2 | `missing_key_metadata` (`65`) |

## Table 20. Cross-Dataset Audit Admissibility

Dataset: `Liu vin93 cross-dataset transfer, no external LLM backend enabled`  
Sample Scope: `324` extracted target charging segments, `321` completed and `3` parsing failures, evaluated with the same source `credibility_profile.json`

This table is part of the paper's **transferable audit** evidence. The same audit core is reused on the target domain, but inadmissible evidence is conservatively blocked rather than overclaimed.

| Metric | Value |
| --- | --- |
| Samples | 324 |
| Completed | 321 |
| Errors | 3 |
| Elapsed Seconds | 19.020 |
| Pass | 0 |
| Restricted | 0 |
| Block | 321 |
| Dominant Bottleneck Stage | `triage` (`321`) |
| Top Block Reason 1 | `triage_block` (`321`) |
| Top Block Reason 2 | `charging_segment_missing` (`315`) |
| Top Block Reason 3 | `voltage_window_missing` (`6`) |

## Table 21. Cross-Dataset Conditional Process Credibility

Dataset: `Liu vin93 cross-dataset transfer, conditional on audit-admissible samples only`

This table is intentionally allowed to report `0` evaluable samples. Under the current evidence requirements, that is a valid transfer-governance outcome rather than a failed experiment.

| Metric | Value |
| --- | --- |
| Evaluable Samples | 0 |
| Cross Batch Elapsed Seconds | 19.020 |
| Interpretation | No target samples met audit admissibility under current evidence requirements. |

## Table 22. Credibility vs Audit Validity

Dataset: `Lu source benchmark, evaluable samples only`  
Sample Scope: `65` audit-admissible source samples grouped by conditional process credibility level

This table is a secondary support table. It should be used to show that conditional process credibility does not conflict with audit validity on evaluable cases, not as the main source of the paper's generalization claim.

| Credibility Level | N | Grounding | Governance | Traceability | Decision-Use Consistency |
| --- | --- | --- | --- | --- | --- |
| HIGH | 0 | N/A | N/A | N/A | N/A |
| MEDIUM | 65 | 1.0000 | 1.0000 | 1.0000 | 1.0000 |
| LOW | 0 | N/A | N/A | N/A | N/A |
