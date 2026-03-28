# 1000 Result Appendix Tables

This report consolidates the rerun source benchmark, cross-dataset transfer experiment, source robustness stress test, and all available LLM audit quality outputs. Best results in directly comparable columns are shown in **bold**.

## Table 1. Source Per-Model Timing (Train + Source Validation + Audit)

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

## Table 2. Cross-Dataset Per-Model Timing (Train + Cross Validation + Audit)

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
| RF (SABER) | 10 | 190 | 0.8007 | 0.0585 | **0.0156** | **0.0000** | **1.0000** | **1.0000** |
| SVR (SABER) | 5 | 95 | **0.7831** | **0.0630** | 0.0000 | **0.0000** | **1.0000** | **1.0000** |
| Overall | 15 | 285 | 0.7948 | 0.0600 | 0.0104 | **0.0000** | **1.0000** | **1.0000** |

## Table 6. SABER Hybrid Feature Ablation

| Variant | MAPE(%) | RMSE | Max AE |
| --- | --- | --- | --- |
| Raw only | 1.1238 | 0.0160 | **0.0783** |
| Compensated only | 1.4252 | 0.0278 | 0.2375 |
| Mechanistic only | 1.6935 | 0.0234 | 0.1233 |
| Raw + Mechanistic | **1.0152** | **0.0146** | 0.0809 |
| Comp + Mechanistic | 1.3211 | 0.0241 | 0.1972 |
| SABER selected | 1.0187 | 0.0147 | 0.0838 |

## Table 7. SABER 3-Head Predictor Ablation

| Variant | MAPE(%) | RMSE | Max AE |
| --- | --- | --- | --- |
| Prior only | 2.4164 | 0.0290 | 0.0696 |
| Tabular only | **0.8080** | **0.0127** | 0.0887 |
| Sequence only | 1.9630 | 0.0237 | 0.0734 |
| Prior + Tabular | 1.4582 | 0.0189 | **0.0598** |
| Prior + Sequence | 2.1181 | 0.0254 | 0.0624 |
| Tabular + Sequence | 1.2613 | 0.0167 | 0.0777 |
| All three (blended) | **0.8080** | **0.0127** | 0.0887 |

## Table 8. Cross-Dataset Transfer Summary (Lu Train -> Liu vin93 Test)

No target-side ground truth exists for Liu vin93, so `SOH Mean` is not an accuracy metric. Bolded values mark the largest observed transfer spread and unique-prediction ratio.

| Model | Framework | Segments | SOH Mean | SOH Std | Spread | Unique Ratio | Collapse |
| --- | --- | --- | --- | --- | --- | --- | --- |
| SVR | standalone | 324 | 0.8005 | 0.0000 | 0.0000 | 0.0031 | YES |
| Random Forest | standalone | 324 | 0.7688 | 0.0772 | 0.2772 | 0.6821 | No |
| GPR | standalone | 324 | 0.5000 | 0.0000 | 0.0000 | 0.0031 | YES |
| CNN | standalone_dl | 324 | 0.5000 | 0.0000 | 0.0000 | 0.0031 | YES |
| RNN | standalone_dl | 324 | 0.5875 | 0.1265 | 0.3886 | 0.4537 | No |
| LSTM | standalone_dl | 324 | 0.8057 | 0.0301 | 0.1209 | 0.8241 | No |
| 3-Modal ResNet (local) | standalone_dl | 324 | 1.0000 | 0.0000 | 0.0000 | 0.0031 | YES |
| RF (SABER) | saber_skill | 324 | 0.8082 | 0.0591 | 0.3074 | 0.8519 | No |
| GB (SABER) | saber_skill | 324 | 0.8181 | 0.0883 | 0.4536 | **0.9043** | No |
| SVR (SABER) | saber_skill | 324 | 0.9340 | 0.1655 | **0.5000** | 0.1698 | No |
| GPR (SABER) | saber_skill | 324 | 0.9350 | 0.1658 | **0.5000** | 0.1235 | No |

## Table 9. Cross-Dataset LLM Audit Summary

| Dataset Pair | Audit Reports | Hallucination | Traceability | Meta Coverage |
| --- | --- | --- | --- | --- |
| Lu et al. (battery_dataset1, 1000 segments, 700 train) -> Liu et al. (vin93.csv, single vehicle, 96 cells) | 5 | N/A (not scored for no-ground-truth transfer audit) | N/A (not scored for no-ground-truth transfer audit) | N/A (not scored for no-ground-truth transfer audit) |

## Table 10. Robustness MAPE (%)

| Model | Type | A: Clean | B: Corrupt | C: Missing | D: Miss+LLM |
| --- | --- | --- | --- | --- | --- |
| SVR(SABER) | SABER | 1.2920 | 4.6060 | 1.9015 | 2.3954 |
| RF(SABER) | SABER | **0.8080** | **1.9474** | **1.2802** | **1.3618** |
| GB(SABER) | SABER | 1.0893 | 2.6459 | 1.5303 | 1.7125 |
| XGB(SABER) | SABER | 0.9977 | 2.5003 | 1.4711 | 1.7112 |
| GPR(SABER) | SABER | 0.9078 | 9.1515 | 1.6898 | 2.5126 |
| LSTM(SABER) | SABER | 1.0490 | 2.7287 | 1.5103 | 1.6906 |

## Table 11. Robustness RMSE

| Model | Type | A: Clean | B: Corrupt | C: Missing | D: Miss+LLM |
| --- | --- | --- | --- | --- | --- |
| SVR(SABER) | SABER | 0.0188 | 0.0707 | 0.0251 | 0.0431 |
| RF(SABER) | SABER | 0.0127 | **0.0281** | **0.0175** | **0.0190** |
| GB(SABER) | SABER | 0.0159 | 0.0358 | 0.0198 | 0.0245 |
| XGB(SABER) | SABER | 0.0139 | 0.0340 | 0.0185 | 0.0258 |
| GPR(SABER) | SABER | **0.0124** | 0.1460 | 0.0246 | 0.0595 |
| LSTM(SABER) | SABER | 0.0143 | 0.0366 | 0.0192 | 0.0238 |

## Table 12. Robustness Max AE

| Model | Type | A: Clean | B: Corrupt | C: Missing | D: Miss+LLM |
| --- | --- | --- | --- | --- | --- |
| SVR(SABER) | SABER | 0.1268 | 0.3232 | 0.1201 | 0.3056 |
| RF(SABER) | SABER | 0.0887 | **0.1180** | 0.0810 | **0.0818** |
| GB(SABER) | SABER | 0.0963 | 0.1414 | 0.0849 | 0.1234 |
| XGB(SABER) | SABER | 0.0781 | 0.1375 | **0.0686** | 0.1590 |
| GPR(SABER) | SABER | **0.0738** | 0.4836 | 0.1203 | 0.4423 |
| LSTM(SABER) | SABER | 0.0945 | 0.1704 | 0.0836 | 0.1254 |

## Table 13. Robustness LLM Audit — Clean (baseline)

| Model | Reports | Path A Hall | Path A Trace | Path B Hall | Path B Trace |
| --- | --- | --- | --- | --- | --- |
| SVR(SABER) | 5 | 0.8272 | 0.0239 | **0.0000** | **1.0000** |
| RF(SABER) | 5 | 0.8161 | 0.0165 | **0.0000** | **1.0000** |
| GB(SABER) | 5 | 0.7963 | 0.0157 | **0.0000** | **1.0000** |
| XGB(SABER) | 5 | 0.8221 | 0.0061 | **0.0000** | **1.0000** |
| GPR(SABER) | 5 | 0.8263 | 0.0133 | **0.0000** | **1.0000** |
| LSTM(SABER) | 5 | **0.7385** | **0.0828** | **0.0000** | **1.0000** |

## Table 14. Robustness LLM Audit — 20% corruption

| Model | Reports | Path A Hall | Path A Trace | Path B Hall | Path B Trace |
| --- | --- | --- | --- | --- | --- |
| SVR(SABER) | 5 | 0.8052 | 0.0667 | **0.0000** | **1.0000** |
| RF(SABER) | 5 | 0.8046 | 0.0374 | **0.0000** | **1.0000** |
| GB(SABER) | 5 | 0.8870 | 0.0228 | **0.0000** | **1.0000** |
| XGB(SABER) | 5 | 0.8000 | 0.0378 | **0.0000** | **1.0000** |
| GPR(SABER) | 5 | 0.8029 | 0.0548 | **0.0000** | **1.0000** |
| LSTM(SABER) | 5 | **0.7671** | **0.1408** | **0.0000** | **1.0000** |

## Table 15. Robustness LLM Audit — 20% missingness

| Model | Reports | Path A Hall | Path A Trace | Path B Hall | Path B Trace |
| --- | --- | --- | --- | --- | --- |
| SVR(SABER) | 5 | 0.8044 | 0.0543 | **0.0000** | **1.0000** |
| RF(SABER) | 5 | 0.8357 | 0.0258 | **0.0000** | **1.0000** |
| GB(SABER) | 5 | 0.7997 | 0.0328 | **0.0000** | **1.0000** |
| XGB(SABER) | 5 | 0.8596 | 0.0412 | **0.0000** | **1.0000** |
| GPR(SABER) | 5 | 0.8336 | 0.0661 | **0.0000** | **1.0000** |
| LSTM(SABER) | 5 | **0.7638** | **0.0771** | **0.0000** | **1.0000** |

## Table 16. Robustness LLM Audit — 20% miss + LLM

| Model | Reports | Path A Hall | Path A Trace | Path B Hall | Path B Trace |
| --- | --- | --- | --- | --- | --- |
| SVR(SABER) | 5 | **0.7620** | 0.0737 | **0.0000** | **1.0000** |
| RF(SABER) | 5 | 0.8230 | 0.0450 | **0.0000** | **1.0000** |
| GB(SABER) | 5 | 0.7705 | 0.0558 | **0.0000** | **1.0000** |
| XGB(SABER) | 5 | 0.8232 | 0.0340 | **0.0000** | **1.0000** |
| GPR(SABER) | 5 | 0.7661 | 0.0817 | **0.0000** | **1.0000** |
| LSTM(SABER) | 5 | 0.7855 | **0.1115** | **0.0000** | **1.0000** |