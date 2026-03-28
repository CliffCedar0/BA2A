# 1000 Result Report

这份文档把当前仓库中已经跑出的核心结果整理成一份可直接查阅的总报告，覆盖原数据集、时间、跨数据集、鲁棒性和 LLM 审计。所有表中已对“可比较列”的最佳结果做加粗处理。

## File Index
- 汇总目录：[1000_result](/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/1000_result)
- 原数据集主结果：[source_benchmark_summary.csv](/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/1000_result/00_summary/source_benchmark_summary.csv)
- 时间汇总：[timing_summary.csv](/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/1000_result/00_summary/timing_summary.csv)
- 跨数据集汇总：[cross_dataset_summary.csv](/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/1000_result/00_summary/cross_dataset_summary.csv)
- 鲁棒性汇总：[robustness_summary.csv](/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/1000_result/00_summary/robustness_summary.csv)
- 审计质量汇总：[audit_quality_summary.csv](/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/1000_result/00_summary/audit_quality_summary.csv)
- 鲁棒性审计汇总：[robustness_llm_audit_summary.csv](/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/1000_result/00_summary/robustness_llm_audit_summary.csv)

## Result Timestamps
| Artifact | Timestamp |
| --- | --- |
| Source benchmark (`a2a_vs_standalone.json`) | 2026-03-27T20:23:02 |
| Cross-dataset (`cross_dataset_results.json`) | 2026-03-26T19:24:01 |
| Robustness backup (`robustness_eval.json`) | 2026-03-27T23:41:43 |
| `XGB(SABER)` robustness patch | 2026-03-28T14:21:10 |
| Timing (`full_timing.json`) | 2026-03-27T19:55:27 |

## 1. Source Benchmark
| Model | Framework | MAPE(%) | RMSE | Max AE |
| --- | --- | --- | --- | --- |
| Random Forest (SABER) | SABER | **0.8089** | 0.012722 | 0.088922 |
| GPR (SABER) | SABER | 0.9078 | **0.012352** | 0.073847 |
| SVR | Standalone | 0.9682 | 0.014469 | 0.069084 |
| XGB (SABER) | SABER | 0.9977 | 0.013855 | 0.078144 |
| GB (SABER) | SABER | 1.0592 | 0.015775 | 0.097503 |
| GPR | Standalone | 1.0594 | 0.015349 | 0.078157 |
| Random Forest | Standalone | 1.1232 | 0.016008 | 0.078345 |
| XGBoost | Standalone | 1.1537 | 0.017253 | 0.07505 |
| SVR (SABER) | SABER | 1.2906 | 0.018777 | 0.126496 |
| Multi-modal (Liu SOTA) | Standalone | 1.788 | 0.022049 | 0.109643 |
| 3-Modal ResNet (Lu SOTA) | Standalone | 1.9737 | 0.027313 | 0.154971 |
| LSTM (SABER) | SABER | 1.9751 | 0.023468 | 0.075934 |
| RNN | Standalone | 2.3797 | 0.028217 | **0.063808** |
| LSTM | Standalone | 3.0473 | 0.036329 | 0.121465 |
| CNN | Standalone | 4.6328 | 0.059823 | 0.336599 |

## 2. Runtime / Timing
说明：本表仅对可直接比较的列加粗，例如训练时间、源域预测时间、源域误差、跨数据集预测时间、单份审计耗时；`Cross Mean / Std / Collapse` 不设单一最优。

| Model | Framework | Train(s) | Src Pred(s) | Src MAPE | Src RMSE | Cross Pred(s) | Cross Mean | Cross Std | Cross Collapse | Audit/report(s) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| SVR | Standalone | **0.296** | 0.0038 | 1.4186 | 0.030495 | 0.0046 | 0.8177 | 0.0 | True | N/A |
| Random Forest | Standalone | 1.684 | 0.018 | 1.1116 | 0.018828 | 0.0149 | 0.9774 | 0.0146 | False | N/A |
| GPR | Standalone | 2.504 | 0.0097 | 1.17 | 0.019381 | 0.0065 | 0.5 | 0.0 | True | N/A |
| XGBoost | Standalone | 0.505 | 0.0029 | **1.0662** | **0.018512** | **0.0007** | 0.9729 | 0.0173 | False | N/A |
| CNN | Standalone | 21.599 | 0.0176 | 4.1215 | 0.0528 | 0.0285 | 1.0 | 0.0 | True | N/A |
| RNN | Standalone | 8.437 | 0.009 | 2.127 | 0.025747 | 0.0118 | 0.921 | 0.0125 | False | N/A |
| LSTM | Standalone | 20.511 | 0.0174 | 3.3049 | 0.046201 | 0.0277 | 0.8787 | 0.0064 | False | N/A |
| 3-Modal ResNet | Standalone | 2.301 | 0.0035 | 1.752 | 0.025352 | 0.0032 | 1.0 | 0.0 | True | N/A |
| Multi-modal (Liu) | Standalone | 0.738 | **0.001** | 3.5985 | 0.042806 | 0.0008 | 1.0 | 0.0 | True | N/A |
| SVR (SABER) | SABER (ours) | 11.192 | 0.0125 | 1.9739 | 0.028389 | 0.0211 | 0.6267 | 0.0121 | False | 105.5 |
| RF (SABER) | SABER (ours) | 11.877 | 0.0637 | 1.5755 | 0.019302 | 0.0651 | 0.997 | 0.0241 | False | 102.47 |
| GB (SABER) | SABER (ours) | 11.486 | 0.0112 | 1.6681 | 0.021078 | 0.016 | 0.9889 | 0.037 | False | 99.95 |
| XGB (SABER) | SABER (ours) | 10.899 | 0.0093 | 1.6064 | 0.020237 | 0.0159 | 0.9941 | 0.0292 | False | 108.49 |
| GPR (SABER) | SABER (ours) | 12.549 | 0.0464 | 2.1868 | 0.031899 | 0.1098 | 0.5395 | 0.0063 | False | **91.95** |

## 3. Cross-Dataset Results
注：目标侧无 ground truth，因此这里不标“最准”，仅对代理稳定性指标中的最大 `Spread` 和最大 `Unique Ratio` 加粗。

| Model | Framework | Segments | SOH Mean | SOH Std | Spread | Collapse | Unique Ratio |
| --- | --- | --- | --- | --- | --- | --- | --- |
| SVR | standalone | 324 | 0.8005 | 0.0 | 0.0 | True | 0.0031 |
| Random Forest | standalone | 324 | 0.7689 | 0.0772 | 0.2772 | False | 0.6975 |
| GPR | standalone | 324 | 0.5 | 0.0 | 0.0 | True | 0.0031 |
| CNN | standalone_dl | 324 | 0.5 | 0.0 | 0.0 | True | 0.0031 |
| RNN | standalone_dl | 324 | 0.5875 | 0.1265 | 0.3886 | False | 0.4537 |
| LSTM | standalone_dl | 324 | 0.8057 | 0.0301 | 0.1209 | False | 0.8241 |
| 3-Modal ResNet (local) | standalone_dl | 324 | 1.0 | 0.0 | 0.0 | True | 0.0031 |
| RF (A2A) | a2a | 324 | 0.7806 | 0.0644 | 0.2503 | False | 0.6512 |
| GB (A2A) | a2a | 324 | 0.7497 | 0.0639 | 0.2758 | False | 0.8333 |
| SVR (A2A) | a2a | 324 | 0.6892 | 0.0922 | **0.4396** | False | 0.9228 |
| GPR (A2A) | a2a | 324 | 0.7319 | 0.0839 | 0.4225 | False | **0.9352** |

## 4. Robustness Results
### 4.1 MAPE (%)
| Model | Framework | A: Clean | B: Corrupt | C: Missing | D: Miss+LLM |
| --- | --- | --- | --- | --- | --- |
| RF(SABER) | SABER | **0.8089** | **1.9488** | **1.282** | **1.3319** |
| GPR(SABER) | SABER | 0.9078 | 9.1515 | 1.6898 | 6.8054 |
| SVR | Standalone | 0.9682 | 9.8928 | 2.9462 | 2.9462 |
| XGB(SABER) | SABER | 0.9977 | 2.5003 | 1.4711 | 1.4711 |
| LSTM(SABER) | SABER | 1.0522 | 2.7463 | 1.517 | 1.9964 |
| GB(SABER) | SABER | 1.0592 | 2.6373 | 1.5224 | 1.887 |
| GPR | Standalone | 1.0594 | 14.7166 | 1.865 | 1.865 |
| RF | Standalone | 1.1232 | 2.3115 | 1.4385 | 1.4385 |
| XGBoost | Standalone | 1.1537 | 2.6372666666666666 | 1.5723333333333331 | 1.5723333333333331 |
| SVR(SABER) | SABER | 1.2906 | 4.6096 | 1.9005 | 4.5272 |
| Multi-modal (Liu SOTA) | Standalone | 1.788 | 6.1423 | 2.7928 | 2.7928 |
| 3-Modal ResNet | Standalone | 1.9737 | 4.999 | 2.9379 | 2.9379 |
| RNN | Standalone | 2.3797 | 4.0479 | 2.4813 | 2.4813 |
| LSTM | Standalone | 3.0473 | 3.1233 | 2.955 | 2.955 |
| CNN | Standalone | 4.6328 | 14.0337 | 5.7227 | 5.7227 |

### 4.2 RMSE
| Model | Framework | A: Clean | B: Corrupt | C: Missing | D: Miss+LLM |
| --- | --- | --- | --- | --- | --- |
| RF(SABER) | SABER | 0.0127 | **0.0281** | **0.0175** | **0.0182** |
| GPR(SABER) | SABER | **0.0124** | 0.146 | 0.0246 | 0.1056 |
| SVR | Standalone | 0.0145 | 0.1158 | 0.0394 | 0.0394 |
| XGB(SABER) | SABER | 0.0139 | 0.034 | 0.0185 | 0.0185 |
| LSTM(SABER) | SABER | 0.0145 | 0.0369 | 0.0193 | 0.0254 |
| GB(SABER) | SABER | 0.0158 | 0.0357 | 0.0197 | 0.0243 |
| GPR | Standalone | 0.0153 | 0.2118 | 0.0246 | 0.0246 |
| RF | Standalone | 0.016 | 0.035 | 0.0194 | 0.0194 |
| XGBoost | Standalone | 0.017253 | 0.03618333333333333 | 0.021625333333333333 | 0.021625333333333333 |
| SVR(SABER) | SABER | 0.0188 | 0.0708 | 0.0251 | 0.0649 |
| Multi-modal (Liu SOTA) | Standalone | 0.022 | 0.0843 | 0.0359 | 0.0359 |
| 3-Modal ResNet | Standalone | 0.0273 | 0.0574 | 0.0379 | 0.0379 |
| RNN | Standalone | 0.0282 | 0.0639 | 0.0297 | 0.0297 |
| LSTM | Standalone | 0.0363 | 0.0373 | 0.035 | 0.035 |
| CNN | Standalone | 0.0598 | 0.1931 | 0.0747 | 0.0747 |

### 4.3 Max AE
| Model | Framework | A: Clean | B: Corrupt | C: Missing | D: Miss+LLM |
| --- | --- | --- | --- | --- | --- |
| RF(SABER) | SABER | 0.0889 | **0.1179** | 0.0811 | 0.0784 |
| GPR(SABER) | SABER | 0.0738 | 0.4836 | 0.1203 | 0.4093 |
| SVR | Standalone | 0.0691 | 0.3055 | 0.1532 | 0.1532 |
| XGB(SABER) | SABER | 0.0781 | 0.1375 | **0.0686** | **0.0686** |
| LSTM(SABER) | SABER | 0.0999 | 0.1733 | 0.0855 | 0.0981 |
| GB(SABER) | SABER | 0.0975 | 0.1384 | 0.0846 | 0.1009 |
| GPR | Standalone | 0.0782 | 0.4993 | 0.1002 | 0.1002 |
| RF | Standalone | 0.0783 | 0.1526 | 0.0726 | 0.0726 |
| XGBoost | Standalone | 0.07505 | 0.14708966666666667 | 0.07915300000000002 | 0.07915300000000002 |
| SVR(SABER) | SABER | 0.1265 | 0.3232 | 0.1199 | 0.2852 |
| Multi-modal (Liu SOTA) | Standalone | 0.1096 | 0.3923 | 0.1189 | 0.1189 |
| 3-Modal ResNet | Standalone | 0.155 | 0.1498 | 0.1509 | 0.1509 |
| RNN | Standalone | **0.0638** | 0.3861 | 0.0688 | 0.0688 |
| LSTM | Standalone | 0.1215 | 0.1195 | 0.1096 | 0.1096 |
| CNN | Standalone | 0.3366 | 0.4986 | 0.3044 | 0.3044 |

## 5. LLM Audit Results
### 5.1 Overall Audit Quality
| Group | Scenario | Model | Path | N | Hallucination | Traceability | Meta Coverage | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| source_overall | - | aggregate | PATH_A | 15 | 0.7461 | 0.0939 | 0.0163 | Aggregated audit comparison |
| source_overall | - | aggregate | PATH_B | 15 | **0.0** | **1.0** | **1.0** | Aggregated audit comparison |
| cross_overall | - | aggregate | PATH_A | 5 | 0.7903 | 0.0 | 0.0573 | Aggregated audit comparison |
| cross_overall | - | aggregate | PATH_B | 5 | **0.0** | **1.0** | **1.0** | Aggregated audit comparison |
| source_rq3 | source | RF(SABER)-source | PATH_A | 10 | 0.7918000000000001 | 0.06738 | 0.011899999999999999 | From a2a_vs_standalone RQ3 |
| source_rq3 | source | RF(SABER)-source | PATH_B | 10 | **0.0** | **1.0** | **1.0** | From a2a_vs_standalone RQ3 |
| source_rq3 | source | SVR(SABER)-source | PATH_A | 5 | 0.86294 | 0.029300000000000003 | 0.0 | From a2a_vs_standalone RQ3 |
| source_rq3 | source | SVR(SABER)-source | PATH_B | 5 | **0.0** | **1.0** | **1.0** | From a2a_vs_standalone RQ3 |

### 5.2 Robustness Audit Quality (all SABER models)
说明：每个场景内分别对 `Path A Hall / Trace / Meta` 与 `Path B Hall / Trace / Meta` 的最佳值加粗。对于 `Path B`，若多个模型同为 `0 hallucination` 或 `1 traceability`，则并列加粗。

| Scenario | Model | N | Path A Hall | Path A Trace | Path A Meta | Path B Hall | Path B Trace | Path B Meta | Source |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Clean (baseline) | SVR(SABER) | 5 | **0.7856400000000001** | 0.028999999999999998 | - | **0.0** | **1.0** | - | robustness_eval_backup |
| Clean (baseline) | RF(SABER) | 5 | 0.84202 | 0.02046 | - | **0.0** | **1.0** | - | robustness_eval_backup |
| Clean (baseline) | GB(SABER) | 5 | 0.8007799999999999 | 0.020880000000000003 | - | **0.0** | **1.0** | - | robustness_eval_backup |
| Clean (baseline) | GPR(SABER) | 5 | 0.8283999999999999 | 0.02696 | - | **0.0** | **1.0** | - | robustness_eval_backup |
| Clean (baseline) | LSTM(SABER) | 5 | 0.78914 | **0.07404** | - | **0.0** | **1.0** | - | robustness_eval_backup |
| 20% corruption | SVR(SABER) | 5 | 0.8109999999999999 | 0.08118 | - | **0.0** | **1.0** | - | robustness_eval_backup |
| 20% corruption | RF(SABER) | 5 | 0.8284600000000001 | 0.011120000000000001 | - | **0.0** | **1.0** | - | robustness_eval_backup |
| 20% corruption | GB(SABER) | 5 | 0.7983999999999999 | 0.03582 | - | **0.0** | **1.0** | - | robustness_eval_backup |
| 20% corruption | GPR(SABER) | 5 | **0.7451000000000001** | 0.04512000000000001 | - | **0.0** | **1.0** | - | robustness_eval_backup |
| 20% corruption | LSTM(SABER) | 5 | 0.78474 | **0.10356000000000001** | - | **0.0** | **1.0** | - | robustness_eval_backup |
| 20% missingness | SVR(SABER) | 5 | **0.7430399999999999** | 0.062040000000000005 | - | **0.0** | **1.0** | - | robustness_eval_backup |
| 20% missingness | RF(SABER) | 5 | 0.86204 | 0.028900000000000002 | - | **0.0** | **1.0** | - | robustness_eval_backup |
| 20% missingness | GB(SABER) | 5 | 0.7973 | 0.04004 | - | **0.0** | **1.0** | - | robustness_eval_backup |
| 20% missingness | GPR(SABER) | 5 | 0.7763 | 0.049620000000000004 | - | **0.0** | **1.0** | - | robustness_eval_backup |
| 20% missingness | LSTM(SABER) | 5 | 0.8270800000000001 | **0.07165999999999999** | - | **0.0** | **1.0** | - | robustness_eval_backup |
| 20% miss + LLM | SVR(SABER) | 5 | 0.75968 | 0.07238 | - | **0.0** | **1.0** | - | robustness_eval_backup |
| 20% miss + LLM | RF(SABER) | 5 | 0.79204 | 0.03584 | - | **0.0** | **1.0** | - | robustness_eval_backup |
| 20% miss + LLM | GB(SABER) | 5 | 0.8658800000000001 | 0.028699999999999996 | - | **0.0** | **1.0** | - | robustness_eval_backup |
| 20% miss + LLM | GPR(SABER) | 5 | 0.7427 | **0.14053999999999997** | - | **0.0** | **1.0** | - | robustness_eval_backup |
| 20% miss + LLM | LSTM(SABER) | 5 | **0.7154** | 0.12071999999999998 | - | **0.0** | **1.0** | - | robustness_eval_backup |
| Clean (baseline) | XGB(SABER) | 5 | 0.9151400000000001 | 0.027800000000000002 | **0.0942** | **0.0** | **1.0** | **1.0** | xgb_saber_only_patch |
| 20% corruption | XGB(SABER) | 5 | 0.86136 | 0.02112 | **0.035** | **0.0** | **1.0** | **1.0** | xgb_saber_only_patch |
| 20% missingness | XGB(SABER) | 5 | 0.8595799999999999 | 0.04888 | **0.1873** | **0.0** | **1.0** | **1.0** | xgb_saber_only_patch |
| 20% miss + LLM | XGB(SABER) | 5 | 0.9154000000000002 | 0.03624 | **0.1167** | **0.0** | **1.0** | **1.0** | xgb_saber_only_patch |

## 6. Audit Report Locations
- Source audit reports: [source_reports](/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/1000_result/05_audit/source_reports)
- Standalone vs SABER audit reports: [standalone_vs_saber_reports](/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/1000_result/05_audit/standalone_vs_saber_reports)
- Cross-dataset audit reports: [cross_dataset_reports](/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/1000_result/05_audit/cross_dataset_reports)
- Cross audit reports: [cross_audit_reports](/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/1000_result/05_audit/cross_audit_reports)
- `XGB(SABER)` robustness audit reports: [xgb_saber_robustness_reports](/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/1000_result/05_audit/xgb_saber_robustness_reports)

## 7. Short Takeaways
- 原数据集上，最好的 MAPE 是 `Random Forest (SABER) = 0.8089`，最好的 RMSE 是 `GPR (SABER) = 0.012352`。
- 时间上，`XGBoost` 是最快的强 tabular baseline 之一，而 SABER 模型训练更慢，但提供了审计能力。
- 跨数据集上，Standalone 中存在明显 collapse；SABER/A2A 系模型整体更稳定。
- 鲁棒性上，`RF(SABER)` 在 `A/B/C/D` 四场景中最稳；`XGB(SABER)` 也优于 `XGBoost` standalone。
- LLM 审计上，`Path B` 在 source、cross 和 robustness 场景中持续保持 `hallucination = 0`、`traceability = 1`。
