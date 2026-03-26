# `a2a_dual_objective_upgrade_plan.md`

## Summary

To make the framework both:

- a strong `audit / transfer wrapper`, and
- a genuinely stronger `SOH predictor`,

the system must stop treating A2A as a single feature-wrapping trick and instead become a **dual-objective architecture**:

1. a **prediction core** optimized for RMSE/MAPE under vehicle-disjoint evaluation, and  
2. an **audit core** optimized for traceability, transfer honesty, and structured reporting.

The current code already proves the audit side is strong. The missing part is the predictor core. The main change is:

- **keep audit deterministic and structured**
- **replace the current A2A predictor path with a mechanistic-residual hybrid ensemble that is transfer-aware**

Important constraint:

- you still cannot claim “universally stronger SOH prediction” unless the upgraded A2A main model actually beats the best standalone baselines under the corrected benchmark.
- this plan is how to make that claim *technically achievable and defensible*.

---

## Key Changes

### 1. Split A2A into two explicit subsystems

Refactor the framework into:

- `Predictor Core`
  - responsible only for SOH estimation quality
  - optimized for source-domain accuracy and external transfer robustness
- `Audit Core`
  - responsible only for evidence packaging, criterion cards, claim trace, confidence, and refusal/downgrade behavior

Design rule:

- the audit core must consume predictor outputs as structured evidence
- the predictor core must not be constrained by audit-report rendering logic

This prevents the current problem where “A2A” is judged as one monolithic thing even though its predictor and audit behaviors are very different.

### 2. Replace the current A2A predictor path with a hybrid ensemble

The new default A2A prediction path should not be:

- `compensated-only`
- `mechanistic-only`
- `single selected A2A feature subset`

It should be a **three-part predictor bundle**:

#### 2.1 Mechanistic prior head
Estimate a first-pass SOH prior using battery-relevant variables:

- resistance proxy
- charge throughput proxy
- imbalance proxy
- thermal burden proxy
- charge acceptance proxy
- mileage burden proxy

Output:

- `prior_soh`
- `prior_confidence`

#### 2.2 Tabular residual head
Fit a strong residual learner on:

- raw invariant features
- mechanistic features
- selected protocol/context features that survive shift checks

Default primary models:

- `Random Forest`
- `Gradient Boosting`

Default role:

- these become the main A2A predictor family

#### 2.3 Sequence residual head
Fit a lightweight sequence model on normalized charging curves:

- per-cell voltage trajectory
- current trajectory
- SOC-relative resampled sequence
- temperature trajectory

Default model:

- `1D CNN` or `small LSTM`, but only after input normalization is made transfer-safe

This head should be treated as additive evidence, not the main production predictor until it proves stable.

#### 2.4 Validation blender
Blend the heads with a meta-learner trained on validation vehicles only.

Default blender:

- `ridge regression` or `small gradient boosting regressor`

Final prediction:

- `final_soh = blend(prior, tabular_residual, sequence_residual)`

This is the most realistic way to outperform the best standalone model while keeping the framework auditable.

### 3. Make transfer-robust features a first-class contract

The current shift-gating logic is useful, but not enough.

The predictor core must distinguish between:

- `source-useful features`
- `transfer-safe features`

Introduce a `feature_compatibility_contract` with three classes:

- `safe_invariant`
- `conditionally_safe`
- `unsafe_cross_dataset`

Default policy:

- `safe_invariant`:
  - per-cell voltage statistics
  - normalized imbalance
  - normalized resistance proxy
  - mean probe temperature
  - SOC-relative shape descriptors
- `conditionally_safe`:
  - current magnitude
  - SOC endpoints
  - charge duration
  - charge acceptance features
- `unsafe_cross_dataset`:
  - unvalidated odometer units
  - pack-level voltage across different cell counts
  - dataset-specific compensated voltage features
  - any feature with `z > 3` and no physical normalization

The predictor should train on all useful source features, but the external-transfer path should apply:

- unit validation
- cell-count normalization
- per-feature shift gating
- optional down-weighting rather than binary dropping for moderate shift

### 4. Standardize external adaptation before prediction

The cross-dataset adapter must normalize target inputs into the source-compatible space before they ever reach the model.

Required adapter logic:

- validate odometer unit
- normalize voltage to per-cell scale
- normalize current to `C-rate` or capacity-relative current
- represent charge progression in `SOC-relative` coordinates
- resample charging curves to a fixed normalized grid
- log all adapter assumptions into the evidence package

Without this layer, you will continue to see:

- SVR/GPR collapse
- DL boundary clipping
- misleading spread comparisons

### 5. Keep SVR/GPR as baselines, not primary A2A models

Based on the current code and results:

- `SVR/GPR` are useful diagnostic baselines
- they are not the right primary external-transfer A2A models

New default roles:

- `RF (A2A-hybrid)` = primary production A2A predictor
- `GB (A2A-hybrid)` = secondary production A2A predictor
- `SVR/GPR` = fragility / collapse baselines
- `CNN/LSTM` = experimental sequence residual heads

This aligns the architecture with your actual empirical signal instead of forcing all model families into the same story.

### 6. Expand criterion cards to include predictor reliability

The audit side is already strong, but to support a stronger predictor story it must expose why the predictor should be trusted.

Add new criterion cards for:

- `predictor_head_agreement`
- `mechanistic_prior_vs_residual_gap`
- `transfer_shift_severity`
- `adapter_confidence`
- `calibration_adequacy`
- `collapse_risk`
- `prediction_support_density`

These become the bridge between “better predictor” and “honest audit”.

### 7. Change the benchmark protocol so the claim can be defended

You cannot support the stronger-predictor claim with the current benchmark story alone.

The upgraded evaluation must include:

#### 7.1 Source benchmark
- vehicle-disjoint only
- train-only normalization
- same split across all models
- same target formula across all models

#### 7.2 External transfer evaluation
- multi-vehicle external dataset if possible
- no “better/worse accuracy” claims when no target labels exist
- use:
  - collapse rate
  - prediction spread
  - feature shift severity
  - head agreement
  - report completeness

#### 7.3 Predictor ablations
Run these against the same split:

- prior only
- tabular residual only
- sequence residual only
- prior + tabular
- prior + sequence
- tabular + sequence
- prior + tabular + sequence
- audit wrapper on / off

This is the experiment that would justify both claims simultaneously.

---

## Interfaces and Artifact Changes

### Predictor bundle output
Introduce a structured predictor artifact containing:

- `prior_soh`
- `tabular_residual_soh`
- `sequence_residual_soh`
- `final_soh`
- `head_agreement`
- `ensemble_uncertainty`
- `adapter_flags`
- `shift_severity`

### Feature compatibility artifact
Add a machine-readable artifact for each experiment:

- `feature_name`
- `unit_contract`
- `source_importance`
- `target_shift_z`
- `transfer_status`

### Audit evidence additions
The evidence package must now include:

- predictor bundle
- transfer adapter summary
- shift severity summary
- model-family tag
- collapse diagnostic status

---

## Test Plan

### Predictor quality
The upgraded A2A main predictor must satisfy all of these before you claim it is stronger:

- beat the best standalone baseline on `RMSE`
- match or beat the best standalone on `MAPE`
- avoid catastrophic `Max AE` inflation
- remain non-collapsed on external transfer

### Transfer robustness
The primary A2A external models must satisfy:

- `collapse_flag = false`
- better or equal spread behavior than standalone RF
- no invalid unit expansion
- no unsafe cross-dataset feature leakage

### Audit preservation
The upgraded prediction core must not degrade the audit core:

- claim trace still deterministic
- evidence traceability preserved
- meta-cognitive declarations preserved
- downgrade / refusal behavior preserved

### Internal consistency
The same experiment must generate:

- predictor metrics
- transfer diagnostics
- criterion cards
- final report

without mixing old and new A2A paths.

---

## Assumptions and Defaults

- Primary A2A production predictor family:
  - `RF (A2A-hybrid)` first
  - `GB (A2A-hybrid)` second
- `SVR/GPR` remain comparison baselines, not the main architecture target.
- The current audit core is already good enough and should be preserved with minimal changes.
- The most practical route to “stronger predictor + stronger wrapper” is:
  - `mechanistic prior + tabular residual + optional sequence residual + deterministic audit`
- Recommended implementation targets:
  - unify the predictor path in [a2a_vs_standalone.py](/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/scripts/a2a_vs_standalone.py)
  - unify the external-transfer path in [cross_dataset_eval.py](/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/scripts/cross_dataset_eval.py)
  - extend predictor evidence and reliability outputs in [model.py](/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/src/batteryclaw/model.py)

