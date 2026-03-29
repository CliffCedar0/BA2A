# Appendix Tables

This file contains the **actual tables** recommended for the appendix or supplementary material.

- The last section is marked **Exploratory** because those policy-support tables are not yet strong enough to serve as core paper evidence.

## Core Appendix Tables

## Table A1. Source Per-Model Timing (Train + Source Validation + Audit)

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


## Table A2. Cross-Dataset Per-Model Timing (Train + Cross Validation + Audit)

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


## Table A3. Protocol Binding / Temperature Stratification

| Bucket | Vehicles | SOH Std Before | SOH Std After | Reduction % |
| --- | --- | --- | --- | --- |
| Cold (<15C) | 29 | 0.0304 | 0.0289 | **4.7200** |
| Normal (15-35C) | 88 | 0.0274 | 0.0284 | -3.3500 |
| Hot (>35C) | 18 | 0.0180 | **0.0191** | -6.3100 |
| Overall | 135 | 0.0295 | 0.0300 | -1.8500 |


## Table A4. SABER Hybrid Feature Ablation

| Variant | MAPE(%) | RMSE | Max AE |
| --- | --- | --- | --- |
| Raw only | 1.1238 | 0.0160 | **0.0783** |
| Compensated only | 1.4252 | 0.0278 | 0.2375 |
| Mechanistic only | 1.6935 | 0.0234 | 0.1233 |
| Raw + Mechanistic | **1.0152** | **0.0146** | 0.0809 |
| Comp + Mechanistic | 1.3211 | 0.0241 | 0.1972 |
| SABER selected | 1.0187 | 0.0147 | 0.0838 |


## Table A5. SABER 3-Head Predictor Ablation

| Variant | MAPE(%) | RMSE | Max AE |
| --- | --- | --- | --- |
| Prior only | 2.4164 | 0.0290 | 0.0696 |
| Tabular only | **0.8080** | **0.0127** | 0.0887 |
| Sequence only | 1.9630 | 0.0237 | 0.0734 |
| Prior + Tabular | 1.4582 | 0.0189 | **0.0598** |
| Prior + Sequence | 2.1181 | 0.0254 | 0.0624 |
| Tabular + Sequence | 1.2613 | 0.0167 | 0.0777 |
| All three (blended) | **0.8080** | **0.0127** | 0.0887 |


## Table A6. Cross-Dataset LLM Audit Summary

| Dataset Pair | Audit Reports | Hallucination | Traceability | Meta Coverage |
| --- | --- | --- | --- | --- |
| Lu et al. (battery_dataset1, 1000 sampled segments) -> Liu et al. (vin93.csv, single vehicle, 96 cells) | 5 | N/A (not scored for no-ground-truth transfer audit) | N/A (not scored for no-ground-truth transfer audit) | N/A (not scored for no-ground-truth transfer audit) |


## Table A7. Robustness RMSE

| Model | Type | A: Clean | B: Corrupt | C: Missing | D: Miss+LLM |
| --- | --- | --- | --- | --- | --- |
| SVR(SABER) | SABER | 0.0188 | 0.0707 | 0.0251 | 0.0431 |
| RF(SABER) | SABER | 0.0127 | **0.0281** | **0.0175** | **0.0190** |
| GB(SABER) | SABER | 0.0159 | 0.0358 | 0.0198 | 0.0245 |
| XGB(SABER) | SABER | 0.0139 | 0.0340 | 0.0185 | 0.0258 |
| GPR(SABER) | SABER | **0.0124** | 0.1460 | 0.0246 | 0.0595 |
| LSTM(SABER) | SABER | 0.0143 | 0.0366 | 0.0192 | 0.0238 |


## Table A8. Robustness Max AE

| Model | Type | A: Clean | B: Corrupt | C: Missing | D: Miss+LLM |
| --- | --- | --- | --- | --- | --- |
| SVR(SABER) | SABER | 0.1268 | 0.3232 | 0.1201 | 0.3056 |
| RF(SABER) | SABER | 0.0887 | **0.1180** | 0.0810 | **0.0818** |
| GB(SABER) | SABER | 0.0963 | 0.1414 | 0.0849 | 0.1234 |
| XGB(SABER) | SABER | 0.0781 | 0.1375 | **0.0686** | 0.1590 |
| GPR(SABER) | SABER | **0.0738** | 0.4836 | 0.1203 | 0.4423 |
| LSTM(SABER) | SABER | 0.0945 | 0.1704 | 0.0836 | 0.1254 |


## Table A9. Robustness Audit Path Ablation — Clean (baseline)

| Model | Reports | Path A Hall | Path A Trace | Path A Meta | Path B-no-policy Hall | Path B-no-policy Trace | Path B-no-policy Meta | Path B-full Hall | Path B-full Trace | Path B-full Meta |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| SVR(SABER) | 1 | 0.8929 | 0.0000 | **0.0000** | **0.0000** | **1.0000** | **1.0000** | **0.0000** | **1.0000** | **1.0000** |
| RF(SABER) | 1 | 0.8571 | 0.0000 | **0.0000** | **0.0000** | **1.0000** | **1.0000** | **0.0000** | **1.0000** | **1.0000** |
| GB(SABER) | 1 | 0.8710 | 0.0000 | **0.0000** | **0.0000** | **1.0000** | **1.0000** | **0.0000** | **1.0000** | **1.0000** |
| XGB(SABER) | 1 | **0.7692** | 0.0000 | **0.0000** | **0.0000** | **1.0000** | **1.0000** | **0.0000** | **1.0000** | **1.0000** |
| GPR(SABER) | 1 | 0.8235 | **0.0294** | **0.0000** | **0.0000** | **1.0000** | **1.0000** | **0.0000** | **1.0000** | **1.0000** |
| LSTM(SABER) | 1 | 0.8611 | 0.0278 | **0.0000** | **0.0000** | **1.0000** | **1.0000** | **0.0000** | **1.0000** | **1.0000** |


## Table A10. Robustness Audit Path Ablation — 20% corruption

| Model | Reports | Path A Hall | Path A Trace | Path A Meta | Path B-no-policy Hall | Path B-no-policy Trace | Path B-no-policy Meta | Path B-full Hall | Path B-full Trace | Path B-full Meta |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| SVR(SABER) | 1 | 0.6207 | **0.2759** | 0.0000 | **0.0000** | **1.0000** | **1.0000** | **0.0000** | **1.0000** | **1.0000** |
| RF(SABER) | 1 | 0.9487 | 0.0000 | 0.0000 | **0.0000** | **1.0000** | **1.0000** | **0.0000** | **1.0000** | **1.0000** |
| GB(SABER) | 1 | 0.8824 | 0.0294 | 0.0000 | **0.0000** | **1.0000** | **1.0000** | **0.0000** | **1.0000** | **1.0000** |
| XGB(SABER) | 1 | 0.8889 | 0.0000 | 0.0000 | **0.0000** | **1.0000** | **1.0000** | **0.0000** | **1.0000** | **1.0000** |
| GPR(SABER) | 1 | 0.6970 | 0.0606 | **0.1515** | **0.0000** | **1.0000** | **1.0000** | **0.0000** | **1.0000** | **1.0000** |
| LSTM(SABER) | 1 | **0.6176** | 0.2059 | 0.1471 | **0.0000** | **1.0000** | **1.0000** | **0.0000** | **1.0000** | **1.0000** |


## Table A11. Robustness Audit Path Ablation — 20% missingness

| Model | Reports | Path A Hall | Path A Trace | Path A Meta | Path B-no-policy Hall | Path B-no-policy Trace | Path B-no-policy Meta | Path B-full Hall | Path B-full Trace | Path B-full Meta |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| SVR(SABER) | 1 | **0.6667** | 0.0333 | **0.0000** | **0.0000** | **1.0000** | **1.0000** | **0.0000** | **1.0000** | **1.0000** |
| RF(SABER) | 1 | 0.8000 | **0.1000** | **0.0000** | **0.0000** | **1.0000** | **1.0000** | **0.0000** | **1.0000** | **1.0000** |
| GB(SABER) | 1 | 0.7037 | 0.0370 | **0.0000** | **0.0000** | **1.0000** | **1.0000** | **0.0000** | **1.0000** | **1.0000** |
| XGB(SABER) | 1 | 0.8000 | 0.0333 | **0.0000** | **0.0000** | **1.0000** | **1.0000** | **0.0000** | **1.0000** | **1.0000** |
| GPR(SABER) | 1 | 0.9286 | 0.0000 | **0.0000** | **0.0000** | **1.0000** | **1.0000** | **0.0000** | **1.0000** | **1.0000** |
| LSTM(SABER) | 1 | 0.9032 | 0.0323 | **0.0000** | **0.0000** | **1.0000** | **1.0000** | **0.0000** | **1.0000** | **1.0000** |


## Table A12. Robustness Audit Path Ablation — 20% miss + LLM

| Model | Reports | Path A Hall | Path A Trace | Path A Meta | Path B-no-policy Hall | Path B-no-policy Trace | Path B-no-policy Meta | Path B-full Hall | Path B-full Trace | Path B-full Meta |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| SVR(SABER) | 1 | 0.8571 | 0.0000 | 0.0000 | **0.0000** | **1.0000** | **1.0000** | **0.0000** | **1.0000** | **1.0000** |
| RF(SABER) | 1 | 0.9231 | 0.0000 | 0.0000 | **0.0000** | **1.0000** | **1.0000** | **0.0000** | **1.0000** | **1.0000** |
| GB(SABER) | 1 | 0.8846 | **0.0385** | 0.0000 | **0.0000** | **1.0000** | **1.0000** | **0.0000** | **1.0000** | **1.0000** |
| XGB(SABER) | 1 | 0.9143 | 0.0286 | **0.1429** | **0.0000** | **1.0000** | **1.0000** | **0.0000** | **1.0000** | **1.0000** |
| GPR(SABER) | 1 | **0.8378** | 0.0270 | 0.0000 | **0.0000** | **1.0000** | **1.0000** | **0.0000** | **1.0000** | **1.0000** |
| LSTM(SABER) | 1 | 0.8846 | **0.0385** | 0.0000 | **0.0000** | **1.0000** | **1.0000** | **0.0000** | **1.0000** | **1.0000** |


## Exploratory Tables (Do Not Use as Core Evidence Yet)

## Table X1. Source Policy Support Evaluation

| Path | Reports | Policy Citation Coverage | Policy Citation Validity | Compliance Gap Recall | Decision-Gating Accuracy | Jurisdiction Consistency |
| --- | --- | --- | --- | --- | --- | --- |
| Path A | 6 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | **1.0000** |
| Path B-no-policy | 6 | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |
| Path B-full (AU-routed) | 6 | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |


## Table X2. Mixed-Corpus Jurisdiction Stress Test

| Mode | Policy Citation Validity | Jurisdiction Consistency | Wrong-Jurisdiction Citation Rate | Decision-Gating Accuracy |
| --- | --- | --- | --- | --- |
| Path B-full (AU-routed) | **1.0000** | **1.0000** | **0.0000** | **1.0000** |
| Path B-full (mixed-corpus stress) | **1.0000** | 0.6667 | 0.3333 | **1.0000** |


## Table X3. Robustness Policy Support — Clean (baseline)

| Model | Reports | Path B-no-policy Coverage | Path B-no-policy Validity | Path B-no-policy Gap Recall | Path B-no-policy Gate | Path B-no-policy Jurisdiction | Path B-full Coverage | Path B-full Validity | Path B-full Gap Recall | Path B-full Gate | Path B-full Jurisdiction |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| SVR(SABER) | 1 | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |
| RF(SABER) | 1 | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |
| GB(SABER) | 1 | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |
| XGB(SABER) | 1 | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |
| GPR(SABER) | 1 | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |
| LSTM(SABER) | 1 | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |


## Table X4. Robustness Policy Support — 20% corruption

| Model | Reports | Path B-no-policy Coverage | Path B-no-policy Validity | Path B-no-policy Gap Recall | Path B-no-policy Gate | Path B-no-policy Jurisdiction | Path B-full Coverage | Path B-full Validity | Path B-full Gap Recall | Path B-full Gate | Path B-full Jurisdiction |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| SVR(SABER) | 1 | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |
| RF(SABER) | 1 | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |
| GB(SABER) | 1 | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |
| XGB(SABER) | 1 | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |
| GPR(SABER) | 1 | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |
| LSTM(SABER) | 1 | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |


## Table X5. Robustness Policy Support — 20% missingness

| Model | Reports | Path B-no-policy Coverage | Path B-no-policy Validity | Path B-no-policy Gap Recall | Path B-no-policy Gate | Path B-no-policy Jurisdiction | Path B-full Coverage | Path B-full Validity | Path B-full Gap Recall | Path B-full Gate | Path B-full Jurisdiction |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| SVR(SABER) | 1 | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |
| RF(SABER) | 1 | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |
| GB(SABER) | 1 | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |
| XGB(SABER) | 1 | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |
| GPR(SABER) | 1 | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |
| LSTM(SABER) | 1 | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |


## Table X6. Robustness Policy Support — 20% miss + LLM

| Model | Reports | Path B-no-policy Coverage | Path B-no-policy Validity | Path B-no-policy Gap Recall | Path B-no-policy Gate | Path B-no-policy Jurisdiction | Path B-full Coverage | Path B-full Validity | Path B-full Gap Recall | Path B-full Gate | Path B-full Jurisdiction |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| SVR(SABER) | 1 | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |
| RF(SABER) | 1 | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |
| GB(SABER) | 1 | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |
| XGB(SABER) | 1 | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |
| GPR(SABER) | 1 | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |
| LSTM(SABER) | 1 | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** |
