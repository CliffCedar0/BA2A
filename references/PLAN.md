# Publication-Readiness Evaluation Spec for `Battery_A2A_Framework`

## Summary

Create one new English reference document at `references/publication-readiness-evaluation-spec.en.md`.

This document will be a submission-oriented master protocol for the current repo, complementary to the existing A2A technical design. It will close the five gaps you named in one place:

- complete baselines and ablations
- strict unconstrained vs constrained A/B evaluation
- claim-level traceability assessment
- hard readiness thresholds for lower hallucination and higher traceability
- code, schema, artifact, and rerun reproducibility requirements

The document will be written for paper-facing use first, but it will bind the current repo’s evaluation scripts, schemas, and result artifacts tightly enough that it can later drive implementation work without re-deciding the protocol.

## Key Changes

### 1. Add a new document with a fixed structure

The new doc should contain these sections in order:

1. Purpose and target use
2. Relation to the existing A2A technical design and evidence schema
3. Dataset, split, seed, and leakage-control policy
4. Baseline hierarchy and mandatory model comparison matrix
5. Ablation study matrix
6. Unconstrained vs constrained audit experiment design
7. Claim-level traceability and hallucination annotation protocol
8. Required schema and artifact contracts
9. Hard submission-readiness thresholds
10. Reproducibility package requirements
11. Required result tables and figures for paper writing
12. Failure modes, refusal rules, and excluded claims

### 2. Make the baseline and ablation protocol decision-complete

The document should define a mandatory comparison matrix covering:

- SOTA reference: 3-Modality ResNet
- ML baselines: SVR, Random Forest, GPR
- DL baselines: CNN, RNN, LSTM
- A2A path variants: SVR+A2A, RF+A2A, and any uncertainty-aware A2A path already supported by the repo

The document should define one fixed split policy:

- vehicle-disjoint train/val/test split
- fixed random seeds
- fixed sample count policy
- fixed rerun count for reporting mean and std
- no per-model custom splits
- same evaluation cohort for all report-level comparisons

The ablation matrix should include at least these switches:

- no protocol binding vs protocol binding
- capacity-only vs capacity+energy SOH
- no uncertainty decomposition vs aleatoric+epistemic uncertainty
- no evidence package vs full evidence package
- free-form report vs constrained report
- constrained prose only vs deterministic claim-trace report
- consistency check off vs on
- metadata available vs metadata withheld
- claim-trace schema off vs on

### 3. Define strict report-level evaluation and interfaces

The document should define the atomic claim as the scoring unit and standardize one claim record shape for all constrained reports:

- `claim_id`
- `claim_type`
- `text`
- `evidence_refs`
- `confidence_label`
- `applicability`
- `out_of_scope`
- `support_status`
- `annotation_notes`

It should also define a stable evidence-reference syntax and require schema-versioned report metrics artifacts. The document should specify the minimum output artifacts per evaluation run:

- standardized SOH artifact
- evidence package artifact
- unconstrained report
- constrained report
- claim-trace file
- audit metrics file
- split manifest
- run manifest with model, seed, prompt template, code revision, and timestamp

The document should explicitly bind these requirements to the current repo’s evaluation flow rather than inventing a separate pipeline.

### 4. Add hard readiness thresholds

The document should include internal go/no-go thresholds for submission readiness. Default thresholds:

- `Hallucination Rate` for constrained reports: `<= 0.05`
- `Evidence Traceability`: `>= 0.95`
- `Meta-cognitive Declaration Coverage`: `>= 0.95`
- mandatory-field completeness on valid inputs: `1.00`
- explicit downgrade/refusal rate on invalid inputs: `1.00`
- constrained vs unconstrained absolute hallucination reduction: `>= 0.20`
- constrained vs unconstrained absolute traceability gain: `>= 0.40`
- constrained vs unconstrained meta-cognition gain: `>= 0.20`
- claim parsing success on constrained reports: `>= 0.99`
- rerun reproducibility for fixed seed artifacts: identical claim IDs, evidence refs, and metrics structure

The doc should state clearly that these are internal submission gates, not official journal thresholds.

## Test Plan

The plan should require the future implementation to satisfy these verification scenarios:

- schema validation passes for every evidence package and claim-trace artifact on valid inputs
- invalid or incomplete evidence triggers `out_of_scope` or refusal claims instead of unsupported prose
- every constrained-report claim resolves to at least one valid schema field
- claim-level scorer produces the same metrics on repeated runs with fixed seed and fixed prompts
- baseline tables and ablation tables can be regenerated from saved manifests without manual edits
- a rerun from manifests reproduces the same split, same model selection, same report pair, and same metrics schema
- sample paper tables for RQ1, RQ2, and RQ3 can be built directly from saved result artifacts

## Assumptions and Defaults

- Repo to target: `/Users/cliffcedar/Desktop/code/Battery_A2A_Framework`
- Output format: one English Markdown technical document
- Placement: `references/`
- Focus: submission-oriented protocol, with enough engineering specificity to guide later code changes
- Existing technical design docs remain as upstream references rather than being merged or rewritten
- Thresholds are chosen for `Energy and AI`, `Expert Systems with Applications`, and `Journal of Energy Storage` readiness, not `Nature Communications`
