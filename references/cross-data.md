# Battery_A2A_Framework Cross-Vehicle / Cross-Dataset Upgrade Plan

> Status: planning-only  
> Scope: evaluation protocol, external validation, auditable reporting architecture  
> Repo: `/Users/cliffcedar/Desktop/code/Battery_A2A_Framework`

## 1. Goal

Upgrade the current `1000-segment prototype` into a publishable evaluation stack that supports:

- clean `cross-vehicle` benchmarking
- defensible `cross-dataset` benchmarking or transfer analysis
- external-data `auditable battery health report` demonstration
- a three-layer audit runtime aligned with:
  - `mechanistically guided residual learning`
  - `retrieval → criterion matching → aggregation`

The final system should not only estimate SOH, but also produce traceable reports that explicitly separate:

- direct observations
- model-based inferences
- inferential caveats
- unresolved / out-of-scope hypotheses

---

## 2. Current State

The current repository already supports:

- a linear A2A runtime:
  - `triage -> perception -> computation -> audit`
- structured evidence generation
- deterministic constrained audit reports
- `Path A` vs `Path B` audit comparison
- prototype `cross_dataset` output artifacts

Relevant files:

- `src/batteryclaw/pipeline.py`
- `src/batteryclaw/agent_chain.py`
- `src/batteryclaw/perception_agent.py`
- `src/batteryclaw/computation_agent.py`
- `src/batteryclaw/audit_agent.py`
- `scripts/train_and_evaluate.py`
- `scripts/a2a_vs_standalone.py`
- `scripts/full_a2a_evaluation.py`

---

## 3. Current Technical Gaps

### 3.1 Evaluation leakage

Current benchmark scripts still use segment-random splits rather than vehicle-disjoint splits.

Affected scripts:

- `scripts/train_and_evaluate.py`
- `scripts/a2a_vs_standalone.py`
- `scripts/full_a2a_evaluation.py`

This means the same vehicle can appear in both train and test through different charging segments.

### 3.2 Target-construction leakage

`max_mileage` is currently computed before dataset splitting and then used to build `soh_proxy`.

This leaks test-vehicle information into label construction.

### 3.3 Cross-dataset result is only a transfer case study

Current `results/cross_dataset/` is not yet a full cross-dataset benchmark because:

- target data is only one vehicle (`vin93`)
- no external target ground-truth SOH is available
- result only shows prediction distribution, not accuracy
- several external reports still lose metadata and show `N/A`

### 3.4 Report architecture is still flat

The current runtime emits a flat `evidence_package`, but does not yet expose an intermediate `criterion-level audit layer`.

This weakens the claim that the system is truly three-layered.

### 3.5 External reports are not fully enriched

Cross-dataset audit reports currently lose fields such as:

- `vehicle_id`
- `assessment_timestamp`
- `voltage_window`
- `temperature_band`
- `prediction_interval`
- `health_grade`
- `risk_label`

This is acceptable for prototype transfer demos, but not for paper-level external audit showcase.

---

## 4. Target End State

The upgraded system should support four validated outputs.

### 4.1 Cross-vehicle benchmark

Train on a source dataset with `vehicle-disjoint` split and report:

- `MAPE`
- `RMSE`
- `Max AE`
- calibration / uncertainty behavior
- model ranking under vehicle-held-out evaluation

### 4.2 Cross-dataset benchmark

Train on source dataset and evaluate on an external dataset.

Two valid modes:

- `Cross-dataset benchmark`
  - only if target labels exist
- `Cross-dataset transfer analysis`
  - if target labels do not exist

### 4.3 Cross-dataset audit showcase

Produce external-data reports that remain:

- structurally complete
- evidence-linked
- boundary-aware
- capable of downgrade / refusal under insufficient evidence

### 4.4 Three-layer runtime

Refactor the runtime conceptually into:

- `Layer 1: Retrieval / Triage`
- `Layer 2: Criterion Matching`
- `Layer 3: Aggregation / Audit Decision`

---

## 5. Three-Layer Architecture

## 5.1 Layer 1: Retrieval / Triage

Purpose:

- identify candidate charging segments
- bind protocol context
- reject insufficient evidence early
- retrieve supporting context for downstream audit

Responsibilities:

- segment detection
- protocol binding
- quality gate
- current-segment metadata extraction
- same-vehicle historical window retrieval
- optional cross-vehicle reference cohort retrieval

Current code mapping:

- `src/batteryclaw/triage.py`
- `src/batteryclaw/perception_agent.py`
- `src/batteryclaw/perception_skills.py`
- `src/batteryclaw/segments.py`
- `src/batteryclaw/ingest.py`

Required new artifact:

- `layer1.retrieval_context.json`

## 5.2 Layer 2: Criterion Matching

Purpose:

- evaluate battery-health evidence criterion by criterion rather than emitting a flat narrative directly

Each criterion should produce:

- evidence
- explanation
- confidence
- applicability
- out-of-scope status

Required criterion examples:

- protocol applicability
- segment sufficiency
- capacity SOH adequacy
- energy SOH adequacy
- uncertainty adequacy
- thermal condition
- imbalance / resistance condition
- metadata completeness
- attribution adequacy
- prognosis adequacy

Current code mapping:

- `src/batteryclaw/computation_agent.py`

Required new artifact:

- `layer2.criterion_cards.json`

Required data shape per card:

- `criterion_id`
- `criterion_name`
- `criterion_type`
- `evidence_refs`
- `evidence_text`
- `mechanistic_prior`
- `residual_signal`
- `judgment`
- `confidence`
- `applicability`
- `out_of_scope`
- `notes`

## 5.3 Layer 3: Aggregation / Audit Decision

Purpose:

- aggregate criterion-level judgments into:
  - final grade
  - risk
  - confidence
  - claim trace
  - human-readable report

Rules:

- this layer must not read raw timeseries directly
- this layer consumes:
  - `layer1.retrieval_context.json`
  - `layer2.criterion_cards.json`

Current code mapping:

- `src/batteryclaw/audit_agent.py`
- `src/batteryclaw/reporting.py`

Required new artifact:

- `layer3.audit_decision.json`

---

## 6. Data Protocol Changes

## 6.1 Split policy

All benchmark scripts must move to `vehicle-disjoint` splitting.

Required behavior:

- no vehicle overlap across train / val / test
- split manifests saved to disk
- clean and corrupted runs reuse identical split manifests

## 6.2 Label / proxy construction

Any normalization statistic used to construct labels or pseudo-labels must be computed from `train vehicles only`.

This includes:

- `max_mileage`
- any train-time global feature scaling summary tied to target definition

## 6.3 Cross-dataset rules

Source dataset:

- used for training and validation only

Target dataset:

- used for external testing only

If target has labels:

- report benchmark accuracy

If target has no labels:

- explicitly rename the experiment as:
  - `external transfer analysis`
  - not `accuracy benchmark`

---

## 7. Benchmark Display Strategy

## 7.1 Cross-vehicle benchmark display

Required table:

**Table 1. Vehicle-disjoint SOH estimation benchmark**

Columns:

- `Model`
- `Framework`
- `Train vehicles`
- `Test vehicles`
- `MAPE`
- `RMSE`
- `Max AE`
- `Calibration`
- `Notes`

Required figure:

**Figure 1. Vehicle-disjoint prediction error comparison**

Recommended variants:

- model-wise error bars
- per-vehicle error scatter
- uncertainty vs error

## 7.2 Cross-dataset benchmark display

Required table:

**Table 2. Cross-dataset evaluation setup**

Columns:

- `Source dataset`
- `Target dataset`
- `Source vehicles`
- `Target vehicles`
- `Source train segments`
- `Target test segments`
- `Label type`
- `Protocol overlap`
- `Result type`

Required table:

**Table 3. Cross-dataset performance / transfer summary**

If labels exist:

- `MAPE`
- `RMSE`
- `Max AE`
- `OOD degradation`

If labels do not exist:

- `SOH mean`
- `SOH std`
- `prediction spread`
- `uncertainty mean`
- `refusal rate`
- `report completeness`

Required figure:

**Figure 2. Source vs target distribution shift**

Suggested variables:

- mileage
- SOC range
- current
- voltage window
- temperature
- imbalance

Required figure:

**Figure 3. Target-dataset SOH distribution by model**

- boxplot
- violin plot
- per-vehicle grouped boxplot if multiple vehicles are available

---

## 8. Cross-Dataset Audit Report Showcase

## 8.1 External audit case selection

At least four external audit cases should be selected:

- `Case A`: in-protocol, high-quality
- `Case B`: mild domain shift
- `Case C`: severe domain shift
- `Case D`: insufficient evidence / refusal
- optional `Case E`: metadata missing but still partially auditable

## 8.2 External audit display format

Each audit case should include:

- vehicle identifier
- segment identifier
- why this case is representative
- protocol applicability
- key criterion cards
- final summary
- out-of-scope statements
- short comparison between:
  - `Path A`
  - `Path B`

## 8.3 Audit-quality summary table

Required table:

**Table 4. External audit quality**

Columns:

- `Metric`
- `Path A`
- `Path B`
- `Delta`

Metrics:

- `Hallucination`
- `Traceability`
- `Meta-cognitive coverage`
- `Refusal / out-of-scope rate`
- `Report completeness`

Important note:

- scoring unit must remain `atomic claim`
- `Readable Summary`, `Recommended Actions`, and appendices must be excluded from scoring

---

## 9. Missingness and Robustness Extension

The upgraded evaluation should also support robustness analysis on held-out vehicles.

Required branches:

- clean test set
- `20% error corruption`
- `20% missingness corruption`
- optional combined corruption

Required robustness outputs:

- accuracy degradation
- uncertainty inflation
- grade flip rate
- risk-label flip rate
- refusal / downgrade rate

Required dataset audit outputs:

- missingness by column
- missingness by vehicle
- missingness by segment
- sequence-length mismatch rate
- completion-eligible gap rate
- refusal-required gap rate

---

## 10. Concrete Repository Changes

## 10.1 Existing files to modify

- `scripts/train_and_evaluate.py`
- `scripts/a2a_vs_standalone.py`
- `scripts/full_a2a_evaluation.py`
- `src/batteryclaw/computation_agent.py`
- `src/batteryclaw/audit_agent.py`
- `src/batteryclaw/ingest.py`
- `src/batteryclaw/evidence.py`

## 10.2 New files to add

- `scripts/build_vehicle_splits.py`
- `scripts/evaluate_cross_vehicle.py`
- `scripts/evaluate_cross_dataset.py`
- `scripts/audit_missingness.py`
- `scripts/evaluate_robustness.py`
- `src/batteryclaw/criterion_cards.py`
- `src/batteryclaw/robustness.py`

## 10.3 Results directories to standardize

- `results/cross_vehicle/`
- `results/cross_dataset/`
- `results/robustness/`
- `results/audit_showcase/`

---

## 11. Acceptance Criteria

This upgrade is considered complete only when all of the following are true.

### 11.1 Cross-vehicle

- all main benchmarks use vehicle-disjoint split
- no leakage from test vehicles into label construction
- train / val / test manifests are saved and reproducible

### 11.2 Cross-dataset

- target evaluation includes multiple external vehicles
- target result type is correctly labeled as:
  - benchmark if labels exist
  - transfer analysis if labels do not exist
- target reports no longer lose core metadata

### 11.3 Audit architecture

- criterion cards exist as a first-class artifact
- final claims are traceable to criterion cards
- audit layer does not consume raw timeseries directly

### 11.4 Report showcase

- at least four representative external audit cases are displayed
- at least one case demonstrates explicit downgrade or refusal
- `Path B` remains structurally complete under domain shift

### 11.5 Robustness

- missingness audit is available
- 20% corruption analysis is available
- uncertainty and refusal behavior are reported, not just accuracy

---

## 12. Critical Non-Negotiable Rules

- Do not claim `cross-vehicle` results from segment-random splits.
- Do not claim `cross-dataset benchmark` from a single external vehicle without labels.
- Do not mix external transfer case studies with benchmark accuracy tables.
- Do not let Layer 3 consume raw data directly.
- Do not hide missing metadata behind fabricated narrative completion.
- Do not present `constant-output collapse` as model stability.

---

## 13. Recommended Narrative for the Paper

The upgraded paper should tell the story in this order:

1. `vehicle-disjoint source benchmark`
2. `cross-dataset external validation / transfer`
3. `three-layer criterion-level audit architecture`
4. `external auditable report showcase`
5. `robustness under corruption and missingness`
6. `limitations and refusal behavior`

The core contribution should be framed as:

- not merely a better SOH regressor
- but a `mechanistically guided, criterion-level, traceable battery audit framework`

---
