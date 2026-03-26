# Dual-Track Upgrade Plan: Stronger SOH Prediction and Stronger Audit

## Summary

To make both sides strong, the governing rule is:

**upgrade the predictor, freeze the audit contract.**

That means:

- the `Predictor Core` is responsible for SOH accuracy
- the `Audit Core` is responsible for evidence, criterion cards, traceability, and downgrade/refusal behavior
- both are connected through a stable `evidence_package` and a new `predictor_bundle`
- predictor upgrades must not silently break the semantics of audit-layer fields

Target outcome:

1. the main A2A predictor beats the best standalone baseline under `vehicle-disjoint` evaluation
2. the main A2A predictor remains non-collapsed under `cross-dataset transfer`
3. the audit path still preserves:
   - deterministic claim trace
   - high traceability
   - explicit downgrade / refusal behavior

## Key Changes

### 1. Split the framework into two explicit subsystems

Treat A2A as two separately evaluated parts:

- `Predictor Core`
  - outputs `final_soh`
  - outputs uncertainty, reliability, and attribution-ready signals
- `Audit Core`
  - consumes only structured evidence
  - does not depend on a specific backbone architecture
  - does not read raw predictor internals directly

Implementation rule:

- predictor training and inference may change
- computation-layer evidence mapping may change
- criterion-card enrichment may change
- the report renderer should not be the place where predictor decisions are encoded

### 2. Freeze the audit input contract

Treat the current audit-facing fields as a public interface and keep their semantics stable.

These fields must remain available and well-defined:

- `capacity_soh`
- `energy_soh`
- `aleatoric_uncertainty`
- `epistemic_uncertainty`
- `quality_flags`
- `protocol_binding`
- `metadata_availability`
- `mechanism_model_outputs`
- `physical_attribution`
- `future_band`

Rule:

- the predictor may evolve
- the report template may evolve later
- but these evidence fields must not become semantically ambiguous during predictor upgrades

### 3. Promote one predictor path to the production mainline

Do not keep multiple competing “main” A2A predictors.

Adopt a single production predictor path:

- `Mechanistic Prior Head`
- `Tabular Residual Head`
- `Sequence Residual Head`
- `Validation Blender`

Fixed roles:

- `prior head`
  - interpretable and conservative
- `tabular head`
  - main accuracy contributor
- `sequence head`
  - auxiliary correction signal
- `blender`
  - final fusion layer trained on validation vehicles only

Default production candidates:

- `RF (A2A-Hybrid)` first
- `GB (A2A-Hybrid)` second

`SVR` and `GPR` should remain comparison baselines, not the main A2A target path.

### 4. Require a predictor_bundle before audit mapping

Do not expose predictor internals directly to the audit layer.

Require the new predictor to first produce a structured `predictor_bundle`:

- `prior_soh`
- `tabular_residual_soh`
- `sequence_residual_soh`
- `final_soh`
- `ensemble_uncertainty`
- `head_agreement`
- `collapse_flag`
- `shift_severity`
- `adapter_flags`
- `attribution_source`

Then map that bundle into the existing audit-facing evidence fields:

- `capacity_soh = final_soh`
- uncertainty must be decomposed into `aleatoric` and `epistemic`
- attribution must map into `physical_attribution`
- reliability must map into confidence, risk, and criterion-card signals

This is the main protection against “better predictor, weaker audit”.

### 5. Make attribution a hard requirement

If the framework is expected to be both more accurate and auditable, attribution cannot be optional.

Each main predictor component must support some form of interpretable contribution signal:

- `tabular tree head`
  - feature importance or ranked drivers
- `mechanistic prior head`
  - decomposed prior terms
- `sequence head`
  - optional secondary evidence only
- `blender`
  - head-level contribution weights or learned influence

Disallowed outcome:

- predictor improves
- audit still claims a dominant driver
- but the model no longer supports any defensible attribution source

### 6. Redefine uncertainty decomposition for the ensemble

The current uncertainty decomposition in [computation_agent.py](/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/src/batteryclaw/computation_agent.py#L76) is specialized for `gpr` and `random_forest`.

Once the predictor becomes a blended ensemble, Claude must define:

- `aleatoric uncertainty`
- `epistemic uncertainty`
- `total uncertainty`
- `confidence label mapping`

Recommended interpretation:

- `aleatoric`
  - derived from residual noise / calibration residual
- `epistemic`
  - derived from head disagreement, ensemble spread, and shift severity
- `total`
  - explicit combination of the two

Without this, these audit outputs become unreliable:

- `Risk Label`
- `Present-State Confidence`
- `Criterion C-UNC`

### 7. Move the transfer adapter in front of the predictor

If the framework is expected to be both accurate and auditable under external transfer, target data must be adapted before prediction.

Required adapter responsibilities:

- validate odometer unit
- normalize pack voltage to per-cell scale
- normalize current to a comparable scale
- express progression in SOC-relative coordinates
- validate feature compatibility
- compute shift severity

Rules:

- the predictor consumes only adapter-processed features
- the audit report must be able to reference adapter decisions
- severe shift should trigger downgrade rather than silent overconfidence

### 8. Extend criterion cards without replacing them

The current criterion-card structure is already adequate.
Do not rewrite it; enrich it.

Add predictor-reliability cards such as:

- `C-PRED-AGREE`
- `C-SHIFT`
- `C-CAL`
- `C-COLLAPSE`
- `C-ADAPT`

This strengthens the audit side while preserving current report structure.

### 9. Separate the three evaluation stories

Future claims must be separated into three experiment classes:

- `Source Benchmark`
  - answers: is the predictor more accurate?
- `Transfer Analysis`
  - answers: does it collapse or degrade under shift?
- `Audit Evaluation`
  - answers: is the reporting traceable, bounded, and reliable?

Do not mix:

- source-domain accuracy
- transfer spread
- audit traceability

into a single success claim.

### 10. Define the success gate for “both are strong”

Only claim that the framework is both a stronger predictor and a stronger audit wrapper if all of the following hold.

Prediction-side gate:

- main A2A predictor beats the best standalone baseline on repeated `RMSE`
- main A2A predictor matches or beats the best standalone on `MAPE`
- `Max AE` does not materially worsen
- `collapse_flag = false` under external transfer

Audit-side gate:

- deterministic claim trace is preserved
- evidence traceability does not regress
- criterion-card completeness does not regress
- downgrade / refusal logic is preserved
- new predictor signals are visible in the evidence package

## Interfaces / Artifact Changes

### Predictor bundle
Add a new structured artifact with at least:

- `prior_soh`
- `tabular_residual_soh`
- `sequence_residual_soh`
- `final_soh`
- `ensemble_uncertainty`
- `head_agreement`
- `collapse_flag`
- `shift_severity`
- `adapter_flags`
- `attribution_source`

### Evidence mapping
Keep the current evidence schema stable, but derive its values from the new bundle.

### Criterion cards
Add predictor-reliability criterion cards without removing existing protocol, uncertainty, mechanism, and metadata cards.

## Test Plan

### Predictor tests
- run repeated `vehicle-disjoint` benchmarks
- compare best standalone vs main A2A predictor
- verify runtime predictions match benchmark-artifact predictions

Acceptance:

- the hybrid A2A predictor is best or tied-best on average `RMSE`
- the hybrid A2A predictor is competitive on `MAPE`
- no major `Max AE` regression

### Transfer tests
- run external transfer first on single-vehicle target, then multi-vehicle target
- evaluate collapse, spread, head agreement, and shift severity
- verify the adapter blocks unsafe feature usage

Acceptance:

- main A2A predictor does not collapse
- tree-based A2A remains usable under shift
- unsafe external features do not pass through the adaptation layer

### Audit preservation tests
- the same evidence package still renders a valid constrained audit report
- claim trace remains deterministic
- confidence labels remain coherent under new uncertainty rules
- criterion cards incorporate new predictor signals without dropping old behavior

### Consistency tests
For one sample, the system must produce all of the following in one coherent path:

- predictor bundle
- evidence package
- criterion cards
- final report

No hidden duplicate predictor path should remain between benchmark and runtime.

## Assumptions and Defaults

- Claude is responsible for implementation; this plan defines architecture, constraints, and acceptance criteria only.
- `RF (A2A-Hybrid)` is the default production predictor unless another ensemble consistently beats it.
- `GB (A2A-Hybrid)` is the secondary candidate.
- `SVR` and `GPR` remain baselines and fragility comparators.
- the current audit renderer should be preserved; the main implementation focus should be:
  - [model.py](/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/src/batteryclaw/model.py)
  - [computation_agent.py](/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/src/batteryclaw/computation_agent.py)
  - [criterion_cards.py](/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/src/batteryclaw/criterion_cards.py)

