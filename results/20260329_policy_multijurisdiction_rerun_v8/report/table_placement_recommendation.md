# Table Placement Recommendation

This note recommends which tables should go into the **main text** and which should be moved to the **appendix**, based on the current paper goal:

- `SABER` is **SOTA-competitive** on SOH prediction.
- The **main novelty** is reliable, traceable **LLM battery audit**.
- Cross-dataset `Liu vin93` remains an **unlabeled deployment/transfer study**, not a ground-truth external benchmark.

The recommendation below is based on the current results in:

- `experiment_report.md`
- `experiment_appendix_tables.md`

within:

- `/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/results/20260329_policy_multijurisdiction_rerun_v8/report/`

## Main Text

### Core tables that should stay in the main paper

#### Table 3. Source Benchmark (Lu -> Lu Test)
Reason:
- This is the primary evidence that `SABER` is at least `SOTA-competitive` on SOH prediction.
- It directly supports the claim that the framework does not sacrifice prediction quality.

Use it to say:
- `Random Forest (SABER)` achieves the best `MAPE`.
- `GPR (SABER)` achieves the best `RMSE`.
- Therefore, the framework remains competitive with or better than the strongest baselines.

#### Table 5. Source LLM Audit Quality
Reason:
- This is the strongest table in the paper.
- It directly shows the gap between unconstrained `Path A` and constrained `Path B`.
- It is the clearest evidence for the core audit claim.

Use it to say:
- `Path B` reduces hallucination to `0.0000`.
- `Path B` increases traceability and meta coverage to `1.0000`.

#### Table 7. Source Audit Path Ablation
Reason:
- This is the most useful ablation for the current paper framing.
- It shows that the gain is not "LLM by itself", but comes from the constrained audit path.

Important interpretation:
- The key contrast is `Path A` versus constrained `Path B`.
- The `Path B-no-policy` vs `Path B-full` sub-comparison should be mentioned cautiously, not overclaimed.

Use it to say:
- The major gain comes from the evidence-constrained audit design.

#### Table 14. Robustness MAPE (%)
Reason:
- If the paper still wants to show the framework is not fragile under degraded inputs, keep one compact numeric robustness table in the main text.
- `MAPE` is enough for the main text; `RMSE` and `Max AE` can move to the appendix.

Use it to say:
- `SABER` remains numerically stable under corruption and missingness.
- `RF(SABER)` is the most robust overall.

#### Table 17. Robustness LLM Audit — Clean (baseline)
#### Table 18. Robustness LLM Audit — 20% corruption
#### Table 19. Robustness LLM Audit — 20% missingness
#### Table 20. Robustness LLM Audit — 20% miss + LLM
Reason:
- These four tables are central to the audit-first story.
- They show that the audit benefit is not only for clean input, but also survives degraded scenarios.

Use them to say:
- `Path B` remains at `0.0000` hallucination and `1.0000` traceability across all four robustness settings.

### Main-text optional tables

These can stay in the main text if space permits, but can also be moved to the appendix without hurting the central paper argument.

#### Table 6. Source Uncertainty Calibration
Reason:
- Useful supporting evidence that uncertainty outputs are operational rather than decorative.
- Not the strongest novelty, but it helps RQ2-style support.

Recommendation:
- Keep in the main text only if you want a short subsection on calibrated uncertainty.
- Otherwise move to appendix and summarize in one sentence.

#### Table 12. Cross-Dataset Transfer Summary (Lu Train -> Liu vin93 Test)
Reason:
- This table is useful only if the paper explicitly frames `Liu vin93` as an unlabeled deployment/transfer study.
- It should not be framed as external accuracy validation.

Recommendation:
- Keep in the main text if you want one deployment-feasibility section.
- Otherwise move to appendix and mention the no-collapse behavior briefly in Discussion.

## Appendix

### Tables that should go to the appendix

#### Table 1. Source Per-Model Timing (Train + Source Validation + Audit)
#### Table 2. Cross-Dataset Per-Model Timing (Train + Cross Validation + Audit)
Reason:
- Useful for completeness and reproducibility.
- Not essential for the paper's main scientific claim.

#### Table 4. Protocol Binding / Temperature Stratification
Reason:
- Current evidence is descriptive rather than decisive.
- It does not strongly support the main audit-first narrative.

#### Table 8. SABER Hybrid Feature Ablation
Reason:
- Useful supplementary evidence for feature design.
- Not necessary for an audit-centered main story.

#### Table 9. SABER 3-Head Predictor Ablation
Reason:
- The current result does not strongly prove that the full 3-head blend is necessary.
- `Tabular only` and `All three (blended)` are effectively tied.
- Better kept as supplementary analysis.

#### Table 13. Cross-Dataset LLM Audit Summary
Reason:
- It is mostly a status table with `N/A` correctness fields because `Liu` has no target-side ground truth.
- It is not a strong main-text result table.

#### Table 15. Robustness RMSE
#### Table 16. Robustness Max AE
Reason:
- These are useful supporting metrics but not needed in the main text if `MAPE` already represents the numeric robustness story.

#### Table 21. Robustness Audit Path Ablation — Clean (baseline)
#### Table 22. Robustness Audit Path Ablation — 20% corruption
#### Table 23. Robustness Audit Path Ablation — 20% missingness
#### Table 24. Robustness Audit Path Ablation — 20% miss + LLM
Reason:
- These are useful detailed ablation tables.
- But they repeat the same high-level conclusion already shown by Table 7 and Tables 17-20.
- Better placed in appendix unless you want a very ablation-heavy paper.

## Exploratory / Do Not Use as Main Evidence Yet

These tables should not be used as core support for the current paper version.

#### Table 10. Source Policy Support Evaluation
#### Table 25. Robustness Policy Support — Clean (baseline)
#### Table 26. Robustness Policy Support — 20% corruption
#### Table 27. Robustness Policy Support — 20% missingness
#### Table 28. Robustness Policy Support — 20% miss + LLM
Reason:
- These tables currently saturate at or near `1.0000`.
- They do not convincingly separate `Path B-no-policy` from `Path B-full`.
- They are not yet good evidence for the *independent* value of policy support.

Recommendation:
- Do not put these in the main paper.
- Keep them out of the appendix as well unless you explicitly label them as exploratory.

#### Table 11. Mixed-Corpus Jurisdiction Stress Test
Reason:
- This is the only policy-support-related table that currently shows a meaningful difference.
- It demonstrates that multi-jurisdiction routing matters.
- However, it still supports a narrower claim:
  - `jurisdiction-aware routing is necessary`
  - not yet:
  - `policy support has fully validated independent contribution`

Recommendation:
- Use only if you want a short Discussion/Extension paragraph on multi-jurisdiction governance.
- Otherwise keep it out of the main paper for now.

## Recommended Main-Text Package

If you want the most focused main paper, the recommended main-text table set is:

1. `Table 3. Source Benchmark (Lu -> Lu Test)`
2. `Table 5. Source LLM Audit Quality`
3. `Table 7. Source Audit Path Ablation`
4. `Table 14. Robustness MAPE (%)`
5. `Table 17. Robustness LLM Audit — Clean (baseline)`
6. `Table 18. Robustness LLM Audit — 20% corruption`
7. `Table 19. Robustness LLM Audit — 20% missingness`
8. `Table 20. Robustness LLM Audit — 20% miss + LLM`

If space allows, add:

9. `Table 6. Source Uncertainty Calibration`
10. `Table 12. Cross-Dataset Transfer Summary (Lu Train -> Liu vin93 Test)`

## Recommended Appendix Package

Recommended appendix tables:

- `Table 1`
- `Table 2`
- `Table 4`
- `Table 6` if not kept in main text
- `Table 8`
- `Table 9`
- `Table 12` if not kept in main text
- `Table 13`
- `Table 15`
- `Table 16`
- `Table 21`
- `Table 22`
- `Table 23`
- `Table 24`

## Current Bottom Line

With the current results, the cleanest paper structure is:

- **Main text**:
  - `SOTA-competitive SOH prediction`
  - `strong source audit quality`
  - `robust audit under degraded inputs`
- **Appendix**:
  - predictor-side ablations
  - extra robustness metrics
  - timing tables
  - transfer support tables
- **Not yet core evidence**:
  - current policy-support-specific tables

This structure best matches the current strongest claim:

> `SABER` remains competitive for SOH prediction while adding a reliable, traceable LLM audit layer that existing SOH baselines do not provide.
