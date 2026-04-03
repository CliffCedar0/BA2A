# Current Output

This folder collects the result files that are currently most useful for paper writing.

## Recommended Paper Story

The paper now reads best as **two linked contributions**:

1. `A2A LLM battery audit`
   What to prove: the framework converts structured battery evidence into traceable, policy-aware, boundary-aware audit output.
2. `A transferable audit framework with shift-aware admissibility and credibility governance`
   What to prove: the same audit core can be reused across battery domains, and it degrades conservatively under distribution shift instead of producing overconfident audit output.

Use the tables below with that framing. Do **not** present the second contribution as an isolated trust module. Present it as a governance layer inside a reusable audit framework.

## Formal Results

Folder:
- `formal_results/`

Primary file:
- `1000_result_appendix_tables.md`

### Core headline tables

- `Table 3. Source Benchmark`
  What it does: establishes that the predictor/evidence backbone remains competitive on the source benchmark.
- `Table 5. Source LLM Audit Quality`
  What it does: establishes the main audit contribution by showing that constrained Path B reporting reduces hallucination and improves traceability relative to unconstrained generation.
- `Table 4. Cross-Dataset Benchmark`
  What it does: should be read as **cross-dataset transfer behavior**, not cross-dataset accuracy. It supports the claim that the audit framework is reusable across domains because the same evidence interface and audit core remain operational under shift, with `RF(SABER)` as the most balanced transfer candidate.
- `Table 18. Source Audit Admissibility`
  What it does: shows that benchmark windows are not automatically audit-admissible evidence. This is part of the second contribution: transferability is governed, not assumed.
- `Table 19. Source Conditional Process Credibility`
  What it does: shows that once source samples are admissible, the remaining bottleneck is mainly in `computation` rather than `audit` generation.
- `Table 20. Cross-Dataset Audit Admissibility`
  What it does: shows conservative blocking on the external domain under the same audit core. This is evidence for shift-aware governance, not a system failure.
- `Table 21. Cross-Dataset Conditional Process Credibility`
  What it does: formalizes that `0` evaluable target samples is itself a meaningful audit result under current evidence requirements.

### Secondary support tables

- `Table 1. Source Timing`
  What it does: reports practical overhead of the source pipeline.
- `Table 2. Cross-Dataset Timing`
  What it does: reports practical overhead of external transfer analysis under the same evaluation setup.
- `Table 6–9. Robustness Benchmark`
  What they do: summarize predictive robustness under clean/corruption/missingness settings. Use as support, not as the main second innovation.
- `Table 10–13. Robustness LLM Audit`
  What they do: show that Path B retains traceability under degraded conditions. Useful as supporting audit reliability evidence.
- `Table 14–17. Battery Audit Validation`
  What they do: justify the audit validation metrics themselves, especially factuality, grounding, governance, and evidence consumption.
- `Table 22. Credibility vs Audit Validity`
  What it does: acts as a small supporting check that conditional process credibility does not conflict with audit validity on evaluable cases.

### Interpretation rules

- Do not write `cross-dataset accuracy` for `Table 4`; write `cross-dataset transfer behavior` or `transfer stability`.
- Do not write `all data are trustworthy`; write that the framework **separates admissible from non-admissible audit inputs**.
- Do not write `a trust module` as the second contribution; write `shift-aware admissibility and credibility governance` inside a transferable audit framework.

## Pilot Validation

Folder:
- `pilot_validation/`

Primary files:
- `experiment_report.md`
- `experiment_appendix_tables.md`

These remain useful as small-sample validator evidence rather than final headline tables:
- `Battery Audit Factuality`
- `Battery Audit Grounding`
- `Battery Audit Governance`
- `Evidence Package Consumption`

Recommended usage:
- Use them to justify the `RQ2/RQ3` validation design and the contract-first nature of Path B.
- Do not promote them to headline claims without larger-sample expansion.
