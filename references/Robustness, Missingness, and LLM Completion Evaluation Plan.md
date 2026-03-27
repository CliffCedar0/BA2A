# Robustness, Missingness, and LLM Completion Evaluation Plan

## Summary

This plan adds a new evaluation subsystem to the A2A project for validating model robustness under two controlled 20% data-quality stress scenarios:

1. **20% corrupted / noisy / invalid data**
2. **20% hidden / missing valid data**

If real missingness is confirmed in the dataset, or if the simulated `20% missing` condition causes a measurable drop in predictive accuracy or audit quality, the pipeline will optionally apply **LLM-assisted missing-data completion** as a recovery step.

This evaluation must run **all currently supported benchmark models**, save outputs to a **new dedicated results directory**, and produce both prediction-side and audit-side robustness metrics.

Default new results directory:

- `results/robustness_20pct_eval/`

This subsystem is for evaluation only. It must not silently modify the standard benchmark pipeline.

## Model Coverage

All currently benchmarked models must be included.

### Standalone models
- `SVR`
- `Random Forest`
- `GPR`
- `CNN`
- `RNN`
- `LSTM`
- `3-Modal ResNet (Lu SOTA)`
- `Multi-modal (Liu SOTA)`

### A2A models
- `SVR (A2A)`
- `Random Forest (A2A)`
- `GB (A2A)`
- `GPR (A2A)`
- `LSTM (A2A)`

If the current source benchmark internally replaces `Random Forest (A2A)` with the 3-head blended final predictor, the robustness experiment must preserve that exact runtime behavior and report the model under the same benchmark name used elsewhere in the repo.

## Evaluation Scenarios

### Scenario A: 20% corruption
Inject 20% corrupted, noisy, invalid, or interfering data into each evaluation sample.

Required corruption families:

- numeric noise corruption
- outlier corruption
- invalid-value corruption
- structural corruption for sequence-like inputs

Examples:

- additive Gaussian noise
- multiplicative scale distortion
- extreme outliers
- invalid numeric tokens
- partial sequence inconsistency
- localized segment distortion

### Scenario B: 20% missingness
Hide or remove 20% of valid data.

Required missingness families:

- random missingness
- block missingness
- semantically critical missingness

Examples:

- random field masking
- local sequence window removal
- missing protocol-related metadata
- missing balancing/BMS metadata
- missing derived-support inputs

### Scenario C: 20% missingness + LLM completion
Run the same 20% missingness setup, then apply a controlled LLM-assisted completion step before final prediction/audit.

This scenario should only complete **eligible missing fields** and must record all imputed fields explicitly.

## LLM Completion Policy

### Purpose
The LLM is not used to generate SOH labels or replace the predictor. It is only used to restore selected missing fields when deterministic handling is insufficient.

### Allowed completion targets
LLM completion may be used for:

- structured metadata fields
- semantically meaningful but missing support fields
- report-relevant contextual fields
- protocol-related descriptive or categorical fields

### Disallowed completion targets
LLM completion must not directly generate:

- ground-truth SOH
- complete raw time-series traces
- full voltage/current sequences
- final prediction targets

### Output contract
Every LLM completion must return structured fields:

- `field_name`
- `imputed_value`
- `imputation_confidence`
- `reasoning_basis`
- `source_fields_used`
- `requires_human_review`

The enriched evidence package must also record:

- `llm_imputation_used`
- `imputed_fields`
- `imputation_confidence_summary`

### Audit constraints
If LLM completion is used, the audit layer must explicitly disclose:

- which fields were imputed
- the confidence of the imputation
- whether human review is required
- whether decision-use level must be downgraded

## Implementation Changes

### 1. Add a new robustness evaluation script
Create a new driver script, for example:

- `scripts/robustness_eval.py`

Responsibilities:

- load clean benchmark splits
- generate corrupted and missing variants
- optionally run LLM completion
- run all benchmark models
- collect prediction and audit metrics
- export all results into the dedicated results directory

### 2. Add a robustness injection module
Create a new module, for example:

- `src/batteryclaw/robustness.py`

Responsibilities:

- corruption injection
- missingness injection
- seed control
- scenario metadata generation
- sample-level / field-level / sequence-level masking

### 3. Add an imputation module
Create a new module, for example:

- `src/batteryclaw/imputation.py`

Responsibilities:

- deterministic missing-data handling
- LLM-assisted structured completion
- imputation tracking metadata
- fallback behavior if LLM is unavailable

### 4. Add a robustness metrics module
Create a new module, for example:

- `src/batteryclaw/robustness_metrics.py`

Responsibilities:

- compare clean vs corrupted vs missing vs completed performance
- compute degradation and recovery metrics
- summarize prediction-side and audit-side robustness

### 5. Extend the evidence package
Add robustness-related fields such as:

- `data_corruption_status`
- `data_missingness_status`
- `corruption_type`
- `missingness_type`
- `missing_fraction`
- `llm_imputation_used`
- `imputed_fields`
- `imputation_confidence_summary`

The audit layer must consume these fields if present.

## Results Directory Structure

All outputs must be saved to a new dedicated directory:

- `results/robustness_20pct_eval/`

Recommended structure:

- `results/robustness_20pct_eval/config.json`
- `results/robustness_20pct_eval/summary_metrics.json`
- `results/robustness_20pct_eval/summary_metrics.csv`
- `results/robustness_20pct_eval/per_model/`
- `results/robustness_20pct_eval/per_scenario/`
- `results/robustness_20pct_eval/audit_reports/`
- `results/robustness_20pct_eval/logs/`

Recommended scenario folder names:

- `clean/`
- `corruption_20pct/`
- `missing_20pct/`
- `missing_20pct_llm_completion/`

Each scenario should include:

- prediction metrics by model
- audit metrics by model
- seed-level outputs
- optional sampled audit reports

## Metrics

### Prediction-side metrics
For every model and scenario, report:

- `MAPE`
- `RMSE`
- `Max AE`
- collapse indicator or collapse rate
- mean prediction
- prediction spread or uncertainty summary where available

### Audit-side metrics
For every model and scenario, report:

- audit report generation success rate
- field fill rate
- claim trace consistency
- report completeness distribution
- decision-use-level distribution
- policy-context availability rate
- compliance-gap detection rate
- human-review-required rate

### Recovery metrics for LLM completion
For the `missing_20pct_llm_completion` scenario, also report:

- absolute recovery vs `missing_20pct`
- relative recovery vs `clean`
- number of imputed fields
- imputation disclosure rate
- audit downgrade rate after imputation

## Experimental Protocol

### Seeds
Each scenario must be run with at least:

- `3` random seeds

Report:

- mean
- standard deviation

### Baseline control
All scenario results must be compared to the same clean split and same model configuration.

### Dataset scope
The subsystem must support:

- source benchmark dataset
- each external/public dataset available in the project
- optional private dataset if enabled

The evaluation design should support per-dataset outputs as well as pooled summaries.

## Test Plan

### 1. Scenario generation test
Verify that clean samples can be transformed into:

- `corruption_20pct`
- `missing_20pct`
- `missing_20pct_llm_completion`

with correct metadata and stable randomness by seed.

### 2. Full model coverage test
Verify that all benchmarked models are executed in every scenario and that no model is silently skipped.

### 3. Results directory test
Verify that all outputs are saved only inside:

- `results/robustness_20pct_eval/`

and do not overwrite the existing benchmark result folders.

### 4. LLM completion gating test
Verify that LLM completion only runs in the designated scenario and only for allowed field types.

### 5. Audit disclosure test
Verify that reports generated after LLM completion explicitly disclose imputed fields and any resulting human-review requirement.

### 6. Clean-vs-stress comparison test
Verify that the summary outputs correctly compare:

- clean baseline
- corruption degradation
- missingness degradation
- LLM-assisted recovery

## Assumptions and Defaults

- All currently benchmarked standalone and A2A models must run.
- The default robustness level is `20%`.
- The default output directory is `results/robustness_20pct_eval/`.
- The evaluation is additive and does not replace the current main benchmark scripts.
- LLM completion is a constrained recovery mechanism, not a predictor replacement.
- Any field completed by LLM must remain explicitly marked as imputed in downstream audit artifacts.
