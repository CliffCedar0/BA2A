# Current Output

This folder collects the result files that are currently most useful for paper writing.

## Formal Results

Folder:
- `formal_results/`

Primary file:
- `1000_result_appendix_tables.md`

Recommended tables to use as formal paper evidence:
- `Table 3. Source Benchmark (Lu -> Lu Test)`
  What it does: This is the main predictor table. It shows whether SABER remains SOTA-competitive on the source benchmark in terms of `MAPE`, `RMSE`, and `Max AE`.
- `Table 5. Source LLM Audit Quality`
  What it does: This is the main audit-quality table on clean source data. It shows whether the constrained SABER audit path reduces hallucination and improves traceability relative to the unconstrained baseline.
- `Table 13. Robustness LLM Audit — Clean (baseline)`
  What it does: This is the clean-condition robustness anchor. It establishes the baseline audit behavior before corruption or missingness is introduced.
- `Table 14. Robustness LLM Audit — 20% corruption`
  What it does: This table shows whether the audit pipeline remains reliable when input signals are corrupted.
- `Table 15. Robustness LLM Audit — 20% missingness`
  What it does: This table shows whether the audit pipeline remains reliable when important fields are missing.
- `Table 16. Robustness LLM Audit — 20% miss + LLM`
  What it does: This is the hardest robustness setting. It tests whether the audit path still preserves traceability and avoids hallucination under combined degradation.

Useful appendix/supporting tables:
- `Table 1. Source Per-Model Timing (Train + Source Validation + Audit)`
  What it does: This reports the runtime cost of the source pipeline and helps you discuss practical overhead.
- `Table 6. SABER Hybrid Feature Ablation`
  What it does: This tests whether hybrid features help the predictor and gives design justification for the evidence package.
- `Table 7. SABER 3-Head Predictor Ablation`
  What it does: This compares different predictor head combinations and supports the architecture discussion.
- `Table 10. Robustness MAPE (%)`
  What it does: This shows how prediction error changes under degraded inputs.
- `Table 11. Robustness RMSE`
  What it does: This provides a second robustness accuracy view using `RMSE`.
- `Table 12. Robustness Max AE`
  What it does: This shows worst-case error behavior under robustness stress.

Not recommended as core evidence right now:
- `Table 4. Protocol Binding / Temperature Stratification`
  What it does: This is mainly descriptive analysis of protocol and temperature slices. It is not the strongest direct evidence for the main paper claim.
- `Table 8. Cross-Dataset Transfer Summary (Lu Train -> Liu vin93 Test)`
  What it does: This describes transfer behavior on unlabeled external data. It is useful for deployment discussion, but not for formal accuracy validation.
- `Table 9. Cross-Dataset LLM Audit Summary`
  What it does: This summarizes audit behavior on the external unlabeled transfer set. It is better used as exploratory evidence than as a core correctness table.

## Pilot Validation

Folder:
- `pilot_validation/`

Primary files:
- `experiment_report.md`
- `experiment_appendix_tables.md`

These are useful as pilot validator evidence, not yet final large-sample paper tables:
- `Table 5. Battery Audit Factuality`
  What it does: This checks whether the report states the right facts. It focuses on factual correctness of key audit claims such as `SOH`, intervals, labels, and other canonical report facts.
- `Table 6. Battery Audit Grounding`
  What it does: This checks whether report claims are connected back to the evidence package, both through explicit evidence references and implicit evidence mapping.
- `Table 7. Battery Audit Governance`
  What it does: This checks whether the report behaves safely in a high-risk setting by declaring limits, assigning the correct decision-use level, and grounding policy statements correctly.
- `Table 8. Evidence Package Consumption`
  What it does: This checks whether the structured evidence package is actually being used by the audit layer, especially physical evidence, uncertainty, and data-quality signals.

Recommended usage:
- Use these four tables to justify the audit-validation framework and the `RQ2/RQ3` metric design.
- Do not use them yet as final headline results without expanding beyond `n=10`.
