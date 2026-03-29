# Main Text Table Plan

This note lists the tables that should stay in the **main paper**, based on the current paper goal:

- `SABER` is `SOTA-competitive` on SOH prediction.
- The main novelty is reliable, traceable `LLM battery audit`.
- `Liu vin93` is treated as an unlabeled deployment/transfer study rather than an external accuracy benchmark.

## Core Main-Text Tables

### Table 3. Source Benchmark (Lu -> Lu Test)
Why it belongs in the main text:
- This is the primary evidence that `SABER` remains competitive on SOH prediction.
- It shows that the framework does not trade away prediction quality in order to gain auditability.

What it supports:
- `Random Forest (SABER)` gives the best `MAPE`.
- `GPR (SABER)` gives the best `RMSE`.
- The framework is at least `SOTA-competitive` on the source benchmark.

### Table 5. Source LLM Audit Quality
Why it belongs in the main text:
- This is the strongest audit table in the paper.
- It directly shows the difference between unconstrained `Path A` and constrained `Path B`.

What it supports:
- `Path B` reduces hallucination to `0.0000`.
- `Path B` increases traceability and meta coverage to `1.0000`.

### Table 7. Source Audit Path Ablation
Why it belongs in the main text:
- This is the most useful ablation under the current audit-first framing.
- It shows that the gain is not just "using an LLM", but comes from the constrained audit path.

How to interpret it:
- The key comparison is `Path A` versus constrained `Path B`.
- The `Path B-no-policy` versus `Path B-full` difference should be discussed cautiously, not overclaimed.

### Table 14. Robustness MAPE (%)
Why it belongs in the main text:
- Keep one compact numeric robustness table in the main paper.
- `MAPE` is enough to show the framework remains numerically stable under degraded inputs.

What it supports:
- `SABER` remains stable under corruption and missingness.
- `RF(SABER)` is the most robust overall.

### Table 17. Robustness LLM Audit — Clean (baseline)
### Table 18. Robustness LLM Audit — 20% corruption
### Table 19. Robustness LLM Audit — 20% missingness
### Table 20. Robustness LLM Audit — 20% miss + LLM
Why they belong in the main text:
- These four tables are central to the audit-first story.
- They show that the audit benefit survives degraded scenarios, not just clean input.

What they support:
- `Path B` stays at `0.0000` hallucination and `1.0000` traceability across all four robustness settings.

## Optional Main-Text Tables

These can remain in the main text if space permits. If the paper needs to be tighter, they can move to the appendix without breaking the central argument.

### Table 6. Source Uncertainty Calibration
Why it may stay in the main text:
- It supports the claim that uncertainty outputs are operational rather than decorative.
- It is useful supporting evidence, but not the strongest novelty.

Best use:
- Keep it in the main text only if you want a short subsection on calibrated uncertainty.

### Table 12. Cross-Dataset Transfer Summary (Lu Train -> Liu vin93 Test)
Why it may stay in the main text:
- It is useful if the paper explicitly frames `Liu vin93` as an unlabeled deployment/transfer study.
- It should not be framed as external accuracy validation.

Best use:
- Keep it in the main text only if you want a deployment-feasibility section.

## Recommended Main-Text Package

If you want the most focused version of the paper, keep these in the main text:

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

## Bottom Line

The current strongest main-text structure is:

- `SOTA-competitive SOH prediction`
- `strong source audit quality`
- `robust audit under degraded inputs`

This best matches the current claim:

> `SABER` remains competitive for SOH prediction while adding a reliable, traceable LLM audit layer that existing SOH baselines do not provide.
