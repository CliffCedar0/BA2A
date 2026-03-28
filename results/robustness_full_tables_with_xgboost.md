# Robustness Full Tables With XGBoost

This document consolidates the robustness experiment tables across four scenarios:

- `A`: Clean
- `B`: 20% corruption
- `C`: 20% missingness
- `D`: 20% missingness + LLM

Notes:

- All non-XGBoost rows are taken from `/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/robustness_20pct_eval_backup_20260328_121632/robustness_eval.json`
- The `XGBoost` row is taken from `/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/xgboost_robustness_only/xgboost_robustness_only.json`
- The `XGB(SABER)` numeric rows and `LLM audit` rows are taken from `/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/xgb_saber_robustness_only/xgb_saber_robustness_only.json`
- Raw `XGB(SABER)` audit payloads are saved at `/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/xgb_saber_robustness_only/xgb_saber_llm_audit_raw.json`
- Individual `XGB(SABER)` audit reports are saved as Markdown in `/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/xgb_saber_robustness_only/audit_reports`
- Values below are mean values across `3` seeds
- `LLM Audit` applies only to SABER models

## Table R1. MAPE (%)

| Model | Type | A: Clean | B: Corrupt | C: Missing | D: Miss+LLM |
|---|---|---:|---:|---:|---:|
| SVR | Standalone | 0.97 | 9.89 | 2.95 | 2.95 |
| RF | Standalone | 1.12 | 2.31 | 1.44 | 1.44 |
| GPR | Standalone | 1.06 | 14.72 | 1.86 | 1.86 |
| XGBoost | Standalone | 1.15 | 2.64 | 1.57 | 1.57 |
| CNN | Standalone | 4.63 | 14.03 | 5.72 | 5.72 |
| RNN | Standalone | 2.38 | 4.05 | 2.48 | 2.48 |
| LSTM | Standalone | 3.05 | 3.12 | 2.96 | 2.96 |
| 3-Modal ResNet | Standalone | 1.97 | 5.00 | 2.94 | 2.94 |
| Multi-modal (Liu SOTA) | Standalone | 1.79 | 6.14 | 2.79 | 2.79 |
| SVR(SABER) | SABER | 1.29 | 4.61 | 1.90 | 4.53 |
| RF(SABER) | SABER | 0.81 | 1.95 | 1.28 | 1.33 |
| GB(SABER) | SABER | 1.06 | 2.64 | 1.52 | 1.89 |
| XGB(SABER) | SABER | 1.00 | 2.50 | 1.47 | 1.47 |
| GPR(SABER) | SABER | 0.91 | 9.15 | 1.69 | 6.81 |
| LSTM(SABER) | SABER | 1.05 | 2.75 | 1.52 | 2.00 |

## Table R2. RMSE

| Model | Type | A: Clean | B: Corrupt | C: Missing | D: Miss+LLM |
|---|---|---:|---:|---:|---:|
| SVR | Standalone | 0.0145 | 0.1158 | 0.0394 | 0.0394 |
| RF | Standalone | 0.0160 | 0.0350 | 0.0194 | 0.0194 |
| GPR | Standalone | 0.0153 | 0.2118 | 0.0246 | 0.0246 |
| XGBoost | Standalone | 0.0173 | 0.0362 | 0.0216 | 0.0216 |
| CNN | Standalone | 0.0598 | 0.1931 | 0.0747 | 0.0747 |
| RNN | Standalone | 0.0282 | 0.0639 | 0.0297 | 0.0297 |
| LSTM | Standalone | 0.0363 | 0.0373 | 0.0350 | 0.0350 |
| 3-Modal ResNet | Standalone | 0.0273 | 0.0574 | 0.0379 | 0.0379 |
| Multi-modal (Liu SOTA) | Standalone | 0.0220 | 0.0843 | 0.0359 | 0.0359 |
| SVR(SABER) | SABER | 0.0188 | 0.0708 | 0.0251 | 0.0649 |
| RF(SABER) | SABER | 0.0127 | 0.0281 | 0.0175 | 0.0182 |
| GB(SABER) | SABER | 0.0158 | 0.0357 | 0.0197 | 0.0243 |
| XGB(SABER) | SABER | 0.0139 | 0.0340 | 0.0185 | 0.0185 |
| GPR(SABER) | SABER | 0.0124 | 0.1460 | 0.0246 | 0.1056 |
| LSTM(SABER) | SABER | 0.0145 | 0.0369 | 0.0193 | 0.0254 |

## Table R3. Max AE

| Model | Type | A: Clean | B: Corrupt | C: Missing | D: Miss+LLM |
|---|---|---:|---:|---:|---:|
| SVR | Standalone | 0.0691 | 0.3055 | 0.1532 | 0.1532 |
| RF | Standalone | 0.0783 | 0.1526 | 0.0726 | 0.0726 |
| GPR | Standalone | 0.0782 | 0.4993 | 0.1002 | 0.1002 |
| XGBoost | Standalone | 0.0751 | 0.1471 | 0.0792 | 0.0792 |
| CNN | Standalone | 0.3366 | 0.4986 | 0.3044 | 0.3044 |
| RNN | Standalone | 0.0638 | 0.3861 | 0.0688 | 0.0688 |
| LSTM | Standalone | 0.1215 | 0.1195 | 0.1096 | 0.1096 |
| 3-Modal ResNet | Standalone | 0.1550 | 0.1498 | 0.1509 | 0.1509 |
| Multi-modal (Liu SOTA) | Standalone | 0.1096 | 0.3923 | 0.1189 | 0.1189 |
| SVR(SABER) | SABER | 0.1265 | 0.3232 | 0.1199 | 0.2852 |
| RF(SABER) | SABER | 0.0889 | 0.1179 | 0.0811 | 0.0784 |
| GB(SABER) | SABER | 0.0975 | 0.1384 | 0.0846 | 0.1009 |
| XGB(SABER) | SABER | 0.0781 | 0.1375 | 0.0686 | 0.0686 |
| GPR(SABER) | SABER | 0.0738 | 0.4836 | 0.1203 | 0.4093 |
| LSTM(SABER) | SABER | 0.0999 | 0.1733 | 0.0855 | 0.0981 |

## Table R6. LLM Audit

| Scenario | Model | Path A Hall | Path A Trace | Path B Hall | Path B Trace |
|---|---|---:|---:|---:|---:|
| Clean (baseline) | SVR(SABER) | 0.786 | 0.029 | 0.000 | 1.000 |
| Clean (baseline) | RF(SABER) | 0.842 | 0.020 | 0.000 | 1.000 |
| Clean (baseline) | GB(SABER) | 0.801 | 0.021 | 0.000 | 1.000 |
| Clean (baseline) | XGB(SABER) | 0.915 | 0.028 | 0.000 | 1.000 |
| Clean (baseline) | GPR(SABER) | 0.828 | 0.027 | 0.000 | 1.000 |
| Clean (baseline) | LSTM(SABER) | 0.789 | 0.074 | 0.000 | 1.000 |
| 20% corruption | SVR(SABER) | 0.811 | 0.081 | 0.000 | 1.000 |
| 20% corruption | RF(SABER) | 0.828 | 0.011 | 0.000 | 1.000 |
| 20% corruption | GB(SABER) | 0.798 | 0.036 | 0.000 | 1.000 |
| 20% corruption | XGB(SABER) | 0.861 | 0.021 | 0.000 | 1.000 |
| 20% corruption | GPR(SABER) | 0.745 | 0.045 | 0.000 | 1.000 |
| 20% corruption | LSTM(SABER) | 0.785 | 0.104 | 0.000 | 1.000 |
| 20% missingness | SVR(SABER) | 0.743 | 0.062 | 0.000 | 1.000 |
| 20% missingness | RF(SABER) | 0.862 | 0.029 | 0.000 | 1.000 |
| 20% missingness | GB(SABER) | 0.797 | 0.040 | 0.000 | 1.000 |
| 20% missingness | XGB(SABER) | 0.860 | 0.049 | 0.000 | 1.000 |
| 20% missingness | GPR(SABER) | 0.776 | 0.050 | 0.000 | 1.000 |
| 20% missingness | LSTM(SABER) | 0.827 | 0.072 | 0.000 | 1.000 |
| 20% miss + LLM | SVR(SABER) | 0.760 | 0.072 | 0.000 | 1.000 |
| 20% miss + LLM | RF(SABER) | 0.792 | 0.036 | 0.000 | 1.000 |
| 20% miss + LLM | GB(SABER) | 0.866 | 0.029 | 0.000 | 1.000 |
| 20% miss + LLM | XGB(SABER) | 0.915 | 0.036 | 0.000 | 1.000 |
| 20% miss + LLM | GPR(SABER) | 0.743 | 0.141 | 0.000 | 1.000 |
| 20% miss + LLM | LSTM(SABER) | 0.715 | 0.121 | 0.000 | 1.000 |

## Short Takeaways

- `RF(SABER)` is the strongest robustness model overall across `A/B/C/D`
- `XGB(SABER)` improves over standalone `XGBoost` across all four numeric robustness scenarios
- `XGB(SABER)` now also has complete `LLM audit` coverage across all four scenarios, with `Path B = 0.000 hallucination / 1.000 traceability`
- `XGBoost` is stronger than several standalone baselines, but both `RF(SABER)` and `XGB(SABER)` remain stronger on average robustness
- `Path B` audit remains `0.000` hallucination and `1.000` traceability across all four scenarios for all SABER models
- `D: Miss+LLM` is not a uniform improvement; it helps some models only marginally and hurts others
