# Appendix Table Plan

This note lists the tables that should move to the **appendix** or should currently be treated as **exploratory** rather than core evidence.

It is based on the current paper goal:

- `SABER` is `SOTA-competitive` on SOH prediction.
- The main novelty is reliable, traceable `LLM battery audit`.

## Appendix Tables

### Table 1. Source Per-Model Timing (Train + Source Validation + Audit)
### Table 2. Cross-Dataset Per-Model Timing (Train + Cross Validation + Audit)
Why appendix:
- Useful for completeness and reproducibility.
- Not essential for the main scientific claim.

### Table 4. Protocol Binding / Temperature Stratification
Why appendix:
- The current evidence is descriptive rather than decisive.
- It does not strongly support the audit-first narrative.

### Table 8. SABER Hybrid Feature Ablation
Why appendix:
- Useful supplementary evidence for feature design.
- Not necessary for the current main story.

### Table 9. SABER 3-Head Predictor Ablation
Why appendix:
- The current result does not strongly prove that the full 3-head blend is necessary.
- `Tabular only` and `All three (blended)` are effectively tied.

### Table 13. Cross-Dataset LLM Audit Summary
Why appendix:
- It is mostly a status table with `N/A` correctness fields.
- `Liu` has no target-side ground truth, so this is not strong main-text evidence.

### Table 15. Robustness RMSE
### Table 16. Robustness Max AE
Why appendix:
- Useful supporting metrics, but not needed in the main text if `MAPE` already carries the numeric robustness story.

### Table 21. Robustness Audit Path Ablation — Clean (baseline)
### Table 22. Robustness Audit Path Ablation — 20% corruption
### Table 23. Robustness Audit Path Ablation — 20% missingness
### Table 24. Robustness Audit Path Ablation — 20% miss + LLM
Why appendix:
- These are useful detailed ablation tables.
- But they repeat the same high-level conclusion already shown by `Table 7` and `Tables 17-20`.

## Optional Appendix Tables

These depend on whether they are already kept in the main text.

### Table 6. Source Uncertainty Calibration
Use in appendix if:
- you want only a short sentence in the main text about calibrated uncertainty.

### Table 12. Cross-Dataset Transfer Summary (Lu Train -> Liu vin93 Test)
Use in appendix if:
- you decide not to keep a deployment-feasibility section in the main paper.

## Exploratory / Not Recommended as Core Evidence Yet

These tables should not currently be used as main support for the paper's contribution claims.

### Table 10. Source Policy Support Evaluation
### Table 25. Robustness Policy Support — Clean (baseline)
### Table 26. Robustness Policy Support — 20% corruption
### Table 27. Robustness Policy Support — 20% missingness
### Table 28. Robustness Policy Support — 20% miss + LLM
Why they are not strong enough yet:
- These tables currently saturate at or near `1.0000`.
- They do not convincingly separate `Path B-no-policy` from `Path B-full`.
- They are not yet good evidence for the *independent* value of policy support.

Recommendation:
- Do not use these as core paper evidence.
- Keep them out of the appendix as well unless you explicitly label them as exploratory.

### Table 11. Mixed-Corpus Jurisdiction Stress Test
Why it is exploratory:
- It is the only policy-support-related table that currently shows a meaningful difference.
- It demonstrates that multi-jurisdiction routing matters.
- But it supports a narrower claim:
  - `jurisdiction-aware routing is necessary`
  - not yet:
  - `policy support has fully validated independent contribution`

Recommendation:
- Use only if you want a short Discussion or Extension paragraph on multi-jurisdiction governance.

## Recommended Appendix Package

Recommended appendix tables:

- `Table 1`
- `Table 2`
- `Table 4`
- `Table 6` if not kept in the main text
- `Table 8`
- `Table 9`
- `Table 12` if not kept in the main text
- `Table 13`
- `Table 15`
- `Table 16`
- `Table 21`
- `Table 22`
- `Table 23`
- `Table 24`

## Bottom Line

The appendix should carry:

- timing and reproducibility tables
- predictor-side supplementary analyses
- extra robustness metrics
- transfer-support tables

The current policy-support-specific tables should be treated as:

- exploratory
- or excluded from the current manuscript version

until the policy-support evaluation is made more discriminative.
