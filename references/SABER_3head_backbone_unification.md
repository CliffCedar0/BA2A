# SABER 3-Head Backbone Unification

## Purpose

This document records the update that unifies all SABER predictor backbones under the same 3-head predictor path.

Before this update, only `Random Forest (SABER)` and `GB (SABER)` were upgraded to the full blended predictor. Other SABER variants such as `SVR (SABER)`, `GPR (SABER)`, `LSTM (SABER)`, and `XGB (SABER)` were still reported using their single tabular-head outputs.

After this update, all SABER backbones are evaluated under the same predictor architecture:

- mechanistic prior head
- tabular backbone head
- sequence residual head
- validation-trained ridge blender

This makes the SABER comparison internally consistent and aligns the predictor implementation with the intended framework description.

## New Default Predictor Definition

The SABER predictor should now be understood as:

`Prior Head + Tabular Backbone Head + Sequence Residual Head -> Ridge Blender -> Final SOH`

The tabular backbone is now only one component of the final predictor, not the final predictor by itself.

Supported SABER backbone instantiations after this change:

- `SVR (SABER)`
- `Random Forest (SABER)`
- `GB (SABER)`
- `GPR (SABER)`
- `LSTM (SABER)`
- `XGB (SABER)`

## What Was Wrong Before

The previous implementation mixed two evaluation regimes inside the same SABER table:

- `Random Forest (SABER)` and `GB (SABER)` used 3-head blended final predictions
- `SVR (SABER)`, `GPR (SABER)`, `LSTM (SABER)`, and `XGB (SABER)` used single-head tabular predictions

This created two problems:

1. SABER variants were not comparable to each other under a single predictor definition.
2. Some SABER evidence packages and downstream audit artifacts were still built from single-head outputs instead of the unified 3-head final SOH.

## Code Changes

### 1. Added a generic multi-backbone blending helper

File:

- `/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/scripts/a2a_vs_standalone.py`

New helper:

- `blend_saber_backbones(...)`

Its role is to:

- accept multiple tabular backbone variants
- train a separate validation-set ridge blender for each backbone
- produce final blended SOH for every SABER variant
- generate per-backbone predictor bundles

### 2. Extended predictor bundles to carry true blended final SOH

File:

- `/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/scripts/a2a_vs_standalone.py`

Updated helper:

- `build_predictor_bundle(...)`

Change:

- added `final_soh` support
- the bundle no longer assumes that the tabular head output is the final SOH
- the final SOH can now be the actual 3-head blended prediction

### 3. Switched all SABER backbone metrics to 3-head outputs

The following backbone variants now compute:

- validation predictions for their tabular head
- blended final predictions through `train_blender(...)` and `predict_blended(...)`

Affected variants:

- `SVR (SABER)`
- `Random Forest (SABER)`
- `GB (SABER)`
- `GPR (SABER)`
- `LSTM (SABER)`
- `XGB (SABER)`

### 4. Switched all SABER evidence packages to blended outputs

Previously, several evidence packages still used single-head tabular predictions.

After this update, the evidence packages for:

- `SVR (SABER)`
- `Random Forest (SABER)`
- `GB (SABER)`
- `GPR (SABER)`
- `LSTM (SABER)`
- `XGB (SABER)`

all consume:

- blended final prediction
- corresponding predictor bundle

This keeps the predictor path and the audit path consistent.

## Files Affected

Updated:

- `/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/scripts/a2a_vs_standalone.py`

Added:

- `/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/tests/test_saber_blending.py`

## Validation

The update was validated with the following checks:

### Syntax check

```bash
python -m py_compile /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/scripts/a2a_vs_standalone.py
```

### Tests

```bash
pytest /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/tests/test_agent_chain.py \
       /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/tests/test_pipeline.py \
       /Users/cliffcedar/Desktop/code/Battery_A2A_Framework/tests/test_saber_blending.py -q
```

Observed result:

- `8 passed`

### New regression test

The new test:

- `/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/tests/test_saber_blending.py`

checks that:

- multiple SABER backbones can all produce blended outputs
- each backbone gets its own predictor bundles
- the final blended predictions are not just unchanged copies of the tabular-head predictions

## Research and Reporting Impact

This change improves the experimental validity of SABER in three ways.

### 1. Internal consistency

All SABER variants now follow one predictor definition instead of a mixed single-head / three-head regime.

### 2. Fairer backbone comparison inside SABER

When comparing `SVR (SABER)`, `GPR (SABER)`, `LSTM (SABER)`, `XGB (SABER)`, `RF (SABER)`, and `GB (SABER)`, the comparison is now performed at the same architectural level.

### 3. Predictor-audit alignment

The final SOH used in SABER evidence packages now matches the actual predictor architecture, which is important for:

- uncertainty reporting
- predictor-head agreement
- evidence package construction
- downstream audit consistency

## Recommended Interpretation in the Paper

After this change, the paper should describe SABER predictor variants as:

- backbone-specific instantiations of a shared 3-head predictor architecture

Rather than:

- a mix of standalone tabular SABER models and a separate blended SABER variant

The recommended wording is:

> SABER adopts a unified 3-head predictor consisting of a mechanistic prior head, a backbone-specific tabular head, and a sequence residual head, followed by a validation-trained ridge blender for final SOH estimation.

## Next Step

The next recommended step is to rerun the main SABER benchmark and regenerate the source-domain comparison tables, because the source metrics for:

- `SVR (SABER)`
- `GPR (SABER)`
- `LSTM (SABER)`
- `XGB (SABER)`

may shift after their upgrade to the unified 3-head predictor path.
