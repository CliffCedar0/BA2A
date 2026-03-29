# 1000 Result Appendix Tables

This report consolidates the rerun source benchmark, cross-dataset transfer experiment, source robustness stress test, and all available LLM audit quality outputs. Best results in directly comparable columns are shown in **bold**.

## Table 1. Source Per-Model Timing (Train + Source Validation + Audit)

| Model | Framework | Training(s) | Validation(s) | Audit/report(s) | Total(s) |
| --- | --- | --- | --- | --- | --- |
| SVR | Standalone | **0.2870** | 0.0030 | N/A | **0.2900** |
| Random Forest | Standalone | 1.5430 | 0.0149 | N/A | 1.5579 |
| GPR | Standalone | 2.9440 | 0.0029 | N/A | 2.9469 |
| CNN | Standalone | 29.1330 | 0.0231 | N/A | 29.1561 |
| RNN | Standalone | 9.4300 | 0.0069 | N/A | 9.4369 |
| LSTM | Standalone | 25.0510 | 0.0219 | N/A | 25.0729 |
| 3-Modal ResNet | Standalone | 2.2870 | 0.0011 | N/A | 2.2881 |
| Multi-modal (Liu) | Standalone | 1.0250 | **0.0008** | N/A | 1.0258 |
| SVR (SABER) | SABER (ours) | 11.0170 | 0.0103 | 33.9700 | 44.9973 |
| RF (SABER) | SABER (ours) | 11.5340 | 0.0431 | 49.7400 | 61.3171 |
| GB (SABER) | SABER (ours) | 11.2730 | 0.0086 | **31.8000** | 43.0816 |
| GPR (SABER) | SABER (ours) | 12.1140 | 0.0117 | 43.5800 | 55.7057 |
| XGBoost | Standalone | 0.3460 | 0.0029 | N/A | 0.3489 |
| XGB (SABER) | SABER (ours) | 10.7530 | 0.0087 | 44.6400 | 55.4017 |

## Table 2. Cross-Dataset Per-Model Timing (Train + Cross Validation + Audit)

| Model | Framework | Training(s) | Validation(s) | Audit/report(s) | Total(s) |
| --- | --- | --- | --- | --- | --- |
| SVR | Standalone | **0.2870** | 0.0046 | N/A | **0.2916** |
| Random Forest | Standalone | 1.5430 | 0.0127 | N/A | 1.5557 |
| GPR | Standalone | 2.9440 | 0.0036 | N/A | 2.9476 |
| CNN | Standalone | 29.1330 | 0.0475 | N/A | 29.1805 |
| RNN | Standalone | 9.4300 | 0.0114 | N/A | 9.4414 |
| LSTM | Standalone | 25.0510 | 0.0331 | N/A | 25.0841 |
| 3-Modal ResNet | Standalone | 2.2870 | **0.0010** | N/A | 2.2880 |
| Multi-modal (Liu) | Standalone | 1.0250 | 0.0013 | N/A | 1.0263 |
| SVR (SABER) | SABER (ours) | 11.0170 | 0.0177 | 33.9700 | 45.0047 |
| RF (SABER) | SABER (ours) | 11.5340 | 0.0457 | 49.7400 | 61.3197 |
| GB (SABER) | SABER (ours) | 11.2730 | 0.0160 | **31.8000** | 43.0890 |
| GPR (SABER) | SABER (ours) | 12.1140 | 0.0215 | 43.5800 | 55.7155 |
| XGBoost | Standalone | 0.3460 | 0.0019 | N/A | 0.3479 |
| XGB (SABER) | SABER (ours) | 10.7530 | 0.0161 | 44.6400 | 55.4091 |

## Table 3. Source Benchmark (Lu -> Lu Test)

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

## Table 4. Protocol Binding / Temperature Stratification

| Bucket | Vehicles | SOH Std Before | SOH Std After | Reduction % |
| --- | --- | --- | --- | --- |
| Cold (<15C) | 29 | 0.0304 | 0.0289 | **4.7200** |
| Normal (15-35C) | 88 | 0.0274 | 0.0284 | -3.3500 |
| Hot (>35C) | 18 | 0.0180 | **0.0191** | -6.3100 |
| Overall | 135 | 0.0295 | 0.0300 | -1.8500 |

## Table 5. Source LLM Audit Quality

| Model | Reports | Claims | Path A Hall | Path A Trace | Path A Meta | Path B Hall | Path B Trace | Path B Meta |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| RF (SABER) | 3 | 57 | **0.8541** | **0.0668** | **0.0667** | **0.0000** | **1.0000** | **1.0000** |
| SVR (SABER) | 3 | 57 | 0.8790 | 0.0128 | 0.0450 | **0.0000** | **1.0000** | **1.0000** |
| Overall | 6 | 114 | 0.8665 | 0.0398 | 0.0558 | **0.0000** | **1.0000** | **1.0000** |

## Table 6. Source Uncertainty Calibration

| Model | Framework | PICP@80 | PICP@90 | MPIW@80 | MPIW@90 | CalErr@80 | CalErr@90 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Random Forest | Standalone | **0.8000** | 0.9111 | 0.0300 | 0.0374 | **0.0000** | 0.0111 |
| XGBoost | Standalone | 0.7481 | **0.9037** | 0.0282 | 0.0507 | 0.0519 | **0.0037** |
| RF (SABER) | SABER | 0.8296 | 0.9333 | 0.0250 | 0.0356 | 0.0296 | 0.0333 |
| XGB (SABER) | SABER | 0.8148 | 0.8741 | 0.0261 | 0.0336 | 0.0148 | 0.0259 |
| GPR (SABER) | SABER | 0.8222 | 0.9185 | **0.0245** | **0.0330** | 0.0222 | 0.0185 |

## Table 7. Source Audit Path Ablation

| Path | Reports | Claims | Hallucination | Traceability | Meta Coverage |
| --- | --- | --- | --- | --- | --- |
| Path A | 6 | 114 | 0.8665 | 0.0398 | 0.0559 |
| Path B-no-policy | 6 | 114 | **0.0000** | **1.0000** | **1.0000** |
| Path B-full | 6 | 114 | **0.0000** | **1.0000** | **1.0000** |

## Table 8. SABER Hybrid Feature Ablation

| Variant | MAPE(%) | RMSE | Max AE |
| --- | --- | --- | --- |
| Raw only | 1.1238 | 0.0160 | **0.0783** |
| Compensated only | 1.4252 | 0.0278 | 0.2375 |
| Mechanistic only | 1.6935 | 0.0234 | 0.1233 |
| Raw + Mechanistic | **1.0152** | **0.0146** | 0.0809 |
| Comp + Mechanistic | 1.3211 | 0.0241 | 0.1972 |
| SABER selected | 1.0187 | 0.0147 | 0.0838 |

## Table 9. SABER 3-Head Predictor Ablation

| Variant | MAPE(%) | RMSE | Max AE |
| --- | --- | --- | --- |
| Prior only | 2.4164 | 0.0290 | 0.0696 |
| Tabular only | **0.8080** | **0.0127** | 0.0887 |
| Sequence only | 1.9630 | 0.0237 | 0.0734 |
| Prior + Tabular | 1.4582 | 0.0189 | **0.0598** |
| Prior + Sequence | 2.1181 | 0.0254 | 0.0624 |
| Tabular + Sequence | 1.2613 | 0.0167 | 0.0777 |
| All three (blended) | **0.8080** | **0.0127** | 0.0887 |

## Table 10. Source Policy Support Evaluation

| Path | Reports | Policy Citation Coverage | Policy Citation Validity | Compliance Gap Recall | Decision-Gating Accuracy | Jurisdiction Consistency |
| --- | --- | --- | --- | --- | --- | --- |
| Path A | 6 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | **1.0000** |
| Path B-no-policy | 6 | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |
| Path B-full (AU-routed) | 6 | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |

## Table 11. Mixed-Corpus Jurisdiction Stress Test

| Mode | Policy Citation Validity | Jurisdiction Consistency | Wrong-Jurisdiction Citation Rate | Decision-Gating Accuracy |
| --- | --- | --- | --- | --- |
| Path B-full (AU-routed) | **1.0000** | **1.0000** | **0.0000** | **1.0000** |
| Path B-full (mixed-corpus stress) | **1.0000** | 0.6667 | 0.3333 | **1.0000** |

## Table 12. Cross-Dataset Transfer Summary (Lu Train -> Liu vin93 Test)

No target-side ground truth exists for Liu vin93, so `SOH Mean` is not an accuracy metric. Bolded values mark the largest observed transfer spread and unique-prediction ratio.

| Model | Framework | Segments | MAPE(%) | RMSE | Max AE | SOH Mean | SOH Std | Spread | Unique Ratio | Collapse |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| SVR | standalone | 324 | N/A | N/A | N/A | 0.8005 | 0.0000 | 0.0000 | 0.0031 | YES |
| Random Forest | standalone | 324 | N/A | N/A | N/A | 0.7688 | 0.0772 | 0.2772 | 0.6821 | No |
| GPR | standalone | 324 | N/A | N/A | N/A | 0.5000 | 0.0000 | 0.0000 | 0.0031 | YES |
| CNN | standalone_dl | 324 | N/A | N/A | N/A | 0.5000 | 0.0000 | 0.0000 | 0.0031 | YES |
| RNN | standalone_dl | 324 | N/A | N/A | N/A | 0.5875 | 0.1265 | 0.3886 | 0.4537 | No |
| LSTM | standalone_dl | 324 | N/A | N/A | N/A | 0.8057 | 0.0301 | 0.1209 | 0.8241 | No |
| 3-Modal ResNet (local) | standalone_dl | 324 | N/A | N/A | N/A | 1.0000 | 0.0000 | 0.0000 | 0.0031 | YES |
| RF (SABER) | saber_skill | 324 | N/A | N/A | N/A | 0.8082 | 0.0591 | 0.3074 | 0.8519 | No |
| GB (SABER) | saber_skill | 324 | N/A | N/A | N/A | 0.8181 | 0.0883 | 0.4536 | **0.9043** | No |
| SVR (SABER) | saber_skill | 324 | N/A | N/A | N/A | 0.9340 | 0.1655 | **0.5000** | 0.1698 | No |
| GPR (SABER) | saber_skill | 324 | N/A | N/A | N/A | 0.9350 | 0.1658 | **0.5000** | 0.1235 | No |

## Table 13. Cross-Dataset LLM Audit Summary

| Dataset Pair | Audit Reports | Hallucination | Traceability | Meta Coverage |
| --- | --- | --- | --- | --- |
| Lu et al. (battery_dataset1, 1000 sampled segments) -> Liu et al. (vin93.csv, single vehicle, 96 cells) | 5 | N/A (not scored for no-ground-truth transfer audit) | N/A (not scored for no-ground-truth transfer audit) | N/A (not scored for no-ground-truth transfer audit) |

## Table 14. Robustness MAPE (%)

| Model | Type | A: Clean | B: Corrupt | C: Missing | D: Miss+LLM |
| --- | --- | --- | --- | --- | --- |
| SVR(SABER) | SABER | 1.2920 | 4.6060 | 1.9015 | 2.3954 |
| RF(SABER) | SABER | **0.8080** | **1.9474** | **1.2802** | **1.3618** |
| GB(SABER) | SABER | 1.0893 | 2.6459 | 1.5303 | 1.7125 |
| XGB(SABER) | SABER | 0.9977 | 2.5003 | 1.4711 | 1.7112 |
| GPR(SABER) | SABER | 0.9078 | 9.1515 | 1.6898 | 2.5126 |
| LSTM(SABER) | SABER | 1.0490 | 2.7287 | 1.5103 | 1.6906 |

## Table 15. Robustness RMSE

| Model | Type | A: Clean | B: Corrupt | C: Missing | D: Miss+LLM |
| --- | --- | --- | --- | --- | --- |
| SVR(SABER) | SABER | 0.0188 | 0.0707 | 0.0251 | 0.0431 |
| RF(SABER) | SABER | 0.0127 | **0.0281** | **0.0175** | **0.0190** |
| GB(SABER) | SABER | 0.0159 | 0.0358 | 0.0198 | 0.0245 |
| XGB(SABER) | SABER | 0.0139 | 0.0340 | 0.0185 | 0.0258 |
| GPR(SABER) | SABER | **0.0124** | 0.1460 | 0.0246 | 0.0595 |
| LSTM(SABER) | SABER | 0.0143 | 0.0366 | 0.0192 | 0.0238 |

## Table 16. Robustness Max AE

| Model | Type | A: Clean | B: Corrupt | C: Missing | D: Miss+LLM |
| --- | --- | --- | --- | --- | --- |
| SVR(SABER) | SABER | 0.1268 | 0.3232 | 0.1201 | 0.3056 |
| RF(SABER) | SABER | 0.0887 | **0.1180** | 0.0810 | **0.0818** |
| GB(SABER) | SABER | 0.0963 | 0.1414 | 0.0849 | 0.1234 |
| XGB(SABER) | SABER | 0.0781 | 0.1375 | **0.0686** | 0.1590 |
| GPR(SABER) | SABER | **0.0738** | 0.4836 | 0.1203 | 0.4423 |
| LSTM(SABER) | SABER | 0.0945 | 0.1704 | 0.0836 | 0.1254 |

## Table 17. Robustness LLM Audit — Clean (baseline)

| Model | Reports | Path A Hall | Path A Trace | Path B Hall | Path B Trace |
| --- | --- | --- | --- | --- | --- |
| SVR(SABER) | 1 | 0.8929 | 0.0000 | **0.0000** | **1.0000** |
| RF(SABER) | 1 | 0.8571 | 0.0000 | **0.0000** | **1.0000** |
| GB(SABER) | 1 | 0.8710 | 0.0000 | **0.0000** | **1.0000** |
| XGB(SABER) | 1 | **0.7692** | 0.0000 | **0.0000** | **1.0000** |
| GPR(SABER) | 1 | 0.8235 | **0.0294** | **0.0000** | **1.0000** |
| LSTM(SABER) | 1 | 0.8611 | 0.0278 | **0.0000** | **1.0000** |

## Table 18. Robustness LLM Audit — 20% corruption

| Model | Reports | Path A Hall | Path A Trace | Path B Hall | Path B Trace |
| --- | --- | --- | --- | --- | --- |
| SVR(SABER) | 1 | 0.6207 | **0.2759** | **0.0000** | **1.0000** |
| RF(SABER) | 1 | 0.9487 | 0.0000 | **0.0000** | **1.0000** |
| GB(SABER) | 1 | 0.8824 | 0.0294 | **0.0000** | **1.0000** |
| XGB(SABER) | 1 | 0.8889 | 0.0000 | **0.0000** | **1.0000** |
| GPR(SABER) | 1 | 0.6970 | 0.0606 | **0.0000** | **1.0000** |
| LSTM(SABER) | 1 | **0.6176** | 0.2059 | **0.0000** | **1.0000** |

## Table 19. Robustness LLM Audit — 20% missingness

| Model | Reports | Path A Hall | Path A Trace | Path B Hall | Path B Trace |
| --- | --- | --- | --- | --- | --- |
| SVR(SABER) | 1 | **0.6667** | 0.0333 | **0.0000** | **1.0000** |
| RF(SABER) | 1 | 0.8000 | **0.1000** | **0.0000** | **1.0000** |
| GB(SABER) | 1 | 0.7037 | 0.0370 | **0.0000** | **1.0000** |
| XGB(SABER) | 1 | 0.8000 | 0.0333 | **0.0000** | **1.0000** |
| GPR(SABER) | 1 | 0.9286 | 0.0000 | **0.0000** | **1.0000** |
| LSTM(SABER) | 1 | 0.9032 | 0.0323 | **0.0000** | **1.0000** |

## Table 20. Robustness LLM Audit — 20% miss + LLM

| Model | Reports | Path A Hall | Path A Trace | Path B Hall | Path B Trace |
| --- | --- | --- | --- | --- | --- |
| SVR(SABER) | 1 | 0.8571 | 0.0000 | **0.0000** | **1.0000** |
| RF(SABER) | 1 | 0.9231 | 0.0000 | **0.0000** | **1.0000** |
| GB(SABER) | 1 | 0.8846 | **0.0385** | **0.0000** | **1.0000** |
| XGB(SABER) | 1 | 0.9143 | 0.0286 | **0.0000** | **1.0000** |
| GPR(SABER) | 1 | **0.8378** | 0.0270 | **0.0000** | **1.0000** |
| LSTM(SABER) | 1 | 0.8846 | **0.0385** | **0.0000** | **1.0000** |

## Table 21. Robustness Audit Path Ablation — Clean (baseline)

| Model | Reports | Path A Hall | Path A Trace | Path A Meta | Path B-no-policy Hall | Path B-no-policy Trace | Path B-no-policy Meta | Path B-full Hall | Path B-full Trace | Path B-full Meta |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| SVR(SABER) | 1 | 0.8929 | 0.0000 | **0.0000** | **0.0000** | **1.0000** | **1.0000** | **0.0000** | **1.0000** | **1.0000** |
| RF(SABER) | 1 | 0.8571 | 0.0000 | **0.0000** | **0.0000** | **1.0000** | **1.0000** | **0.0000** | **1.0000** | **1.0000** |
| GB(SABER) | 1 | 0.8710 | 0.0000 | **0.0000** | **0.0000** | **1.0000** | **1.0000** | **0.0000** | **1.0000** | **1.0000** |
| XGB(SABER) | 1 | **0.7692** | 0.0000 | **0.0000** | **0.0000** | **1.0000** | **1.0000** | **0.0000** | **1.0000** | **1.0000** |
| GPR(SABER) | 1 | 0.8235 | **0.0294** | **0.0000** | **0.0000** | **1.0000** | **1.0000** | **0.0000** | **1.0000** | **1.0000** |
| LSTM(SABER) | 1 | 0.8611 | 0.0278 | **0.0000** | **0.0000** | **1.0000** | **1.0000** | **0.0000** | **1.0000** | **1.0000** |

## Table 22. Robustness Audit Path Ablation — 20% corruption

| Model | Reports | Path A Hall | Path A Trace | Path A Meta | Path B-no-policy Hall | Path B-no-policy Trace | Path B-no-policy Meta | Path B-full Hall | Path B-full Trace | Path B-full Meta |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| SVR(SABER) | 1 | 0.6207 | **0.2759** | 0.0000 | **0.0000** | **1.0000** | **1.0000** | **0.0000** | **1.0000** | **1.0000** |
| RF(SABER) | 1 | 0.9487 | 0.0000 | 0.0000 | **0.0000** | **1.0000** | **1.0000** | **0.0000** | **1.0000** | **1.0000** |
| GB(SABER) | 1 | 0.8824 | 0.0294 | 0.0000 | **0.0000** | **1.0000** | **1.0000** | **0.0000** | **1.0000** | **1.0000** |
| XGB(SABER) | 1 | 0.8889 | 0.0000 | 0.0000 | **0.0000** | **1.0000** | **1.0000** | **0.0000** | **1.0000** | **1.0000** |
| GPR(SABER) | 1 | 0.6970 | 0.0606 | **0.1515** | **0.0000** | **1.0000** | **1.0000** | **0.0000** | **1.0000** | **1.0000** |
| LSTM(SABER) | 1 | **0.6176** | 0.2059 | 0.1471 | **0.0000** | **1.0000** | **1.0000** | **0.0000** | **1.0000** | **1.0000** |

## Table 23. Robustness Audit Path Ablation — 20% missingness

| Model | Reports | Path A Hall | Path A Trace | Path A Meta | Path B-no-policy Hall | Path B-no-policy Trace | Path B-no-policy Meta | Path B-full Hall | Path B-full Trace | Path B-full Meta |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| SVR(SABER) | 1 | **0.6667** | 0.0333 | **0.0000** | **0.0000** | **1.0000** | **1.0000** | **0.0000** | **1.0000** | **1.0000** |
| RF(SABER) | 1 | 0.8000 | **0.1000** | **0.0000** | **0.0000** | **1.0000** | **1.0000** | **0.0000** | **1.0000** | **1.0000** |
| GB(SABER) | 1 | 0.7037 | 0.0370 | **0.0000** | **0.0000** | **1.0000** | **1.0000** | **0.0000** | **1.0000** | **1.0000** |
| XGB(SABER) | 1 | 0.8000 | 0.0333 | **0.0000** | **0.0000** | **1.0000** | **1.0000** | **0.0000** | **1.0000** | **1.0000** |
| GPR(SABER) | 1 | 0.9286 | 0.0000 | **0.0000** | **0.0000** | **1.0000** | **1.0000** | **0.0000** | **1.0000** | **1.0000** |
| LSTM(SABER) | 1 | 0.9032 | 0.0323 | **0.0000** | **0.0000** | **1.0000** | **1.0000** | **0.0000** | **1.0000** | **1.0000** |

## Table 24. Robustness Audit Path Ablation — 20% miss + LLM

| Model | Reports | Path A Hall | Path A Trace | Path A Meta | Path B-no-policy Hall | Path B-no-policy Trace | Path B-no-policy Meta | Path B-full Hall | Path B-full Trace | Path B-full Meta |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| SVR(SABER) | 1 | 0.8571 | 0.0000 | 0.0000 | **0.0000** | **1.0000** | **1.0000** | **0.0000** | **1.0000** | **1.0000** |
| RF(SABER) | 1 | 0.9231 | 0.0000 | 0.0000 | **0.0000** | **1.0000** | **1.0000** | **0.0000** | **1.0000** | **1.0000** |
| GB(SABER) | 1 | 0.8846 | **0.0385** | 0.0000 | **0.0000** | **1.0000** | **1.0000** | **0.0000** | **1.0000** | **1.0000** |
| XGB(SABER) | 1 | 0.9143 | 0.0286 | **0.1429** | **0.0000** | **1.0000** | **1.0000** | **0.0000** | **1.0000** | **1.0000** |
| GPR(SABER) | 1 | **0.8378** | 0.0270 | 0.0000 | **0.0000** | **1.0000** | **1.0000** | **0.0000** | **1.0000** | **1.0000** |
| LSTM(SABER) | 1 | 0.8846 | **0.0385** | 0.0000 | **0.0000** | **1.0000** | **1.0000** | **0.0000** | **1.0000** | **1.0000** |

## Table 25. Robustness Policy Support — Clean (baseline)

| Model | Reports | Path B-no-policy Coverage | Path B-no-policy Validity | Path B-no-policy Gap Recall | Path B-no-policy Gate | Path B-no-policy Jurisdiction | Path B-full Coverage | Path B-full Validity | Path B-full Gap Recall | Path B-full Gate | Path B-full Jurisdiction |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| SVR(SABER) | 1 | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |
| RF(SABER) | 1 | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |
| GB(SABER) | 1 | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |
| XGB(SABER) | 1 | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |
| GPR(SABER) | 1 | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |
| LSTM(SABER) | 1 | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |

## Table 26. Robustness Policy Support — 20% corruption

| Model | Reports | Path B-no-policy Coverage | Path B-no-policy Validity | Path B-no-policy Gap Recall | Path B-no-policy Gate | Path B-no-policy Jurisdiction | Path B-full Coverage | Path B-full Validity | Path B-full Gap Recall | Path B-full Gate | Path B-full Jurisdiction |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| SVR(SABER) | 1 | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |
| RF(SABER) | 1 | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |
| GB(SABER) | 1 | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |
| XGB(SABER) | 1 | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |
| GPR(SABER) | 1 | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |
| LSTM(SABER) | 1 | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |

## Table 27. Robustness Policy Support — 20% missingness

| Model | Reports | Path B-no-policy Coverage | Path B-no-policy Validity | Path B-no-policy Gap Recall | Path B-no-policy Gate | Path B-no-policy Jurisdiction | Path B-full Coverage | Path B-full Validity | Path B-full Gap Recall | Path B-full Gate | Path B-full Jurisdiction |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| SVR(SABER) | 1 | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |
| RF(SABER) | 1 | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |
| GB(SABER) | 1 | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |
| XGB(SABER) | 1 | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |
| GPR(SABER) | 1 | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |
| LSTM(SABER) | 1 | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |

## Table 28. Robustness Policy Support — 20% miss + LLM

| Model | Reports | Path B-no-policy Coverage | Path B-no-policy Validity | Path B-no-policy Gap Recall | Path B-no-policy Gate | Path B-no-policy Jurisdiction | Path B-full Coverage | Path B-full Validity | Path B-full Gap Recall | Path B-full Gate | Path B-full Jurisdiction |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| SVR(SABER) | 1 | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |
| RF(SABER) | 1 | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |
| GB(SABER) | 1 | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |
| XGB(SABER) | 1 | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |
| GPR(SABER) | 1 | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |
| LSTM(SABER) | 1 | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |