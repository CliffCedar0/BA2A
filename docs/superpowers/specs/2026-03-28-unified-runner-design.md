# Unified Experiment Runner Design

## Goal

Add a single top-level runner that executes the Battery_A2A/SABER experiment suite with one command while preserving the existing experiment logic and result semantics.

## Scope

The new runner must support:

- optional source sample limit via `--n`
- source benchmark with LLM audit
- cross-dataset transfer with LLM audit
- SABER ablation outputs
- robustness evaluation
- per-model timing collection
- one consolidated Markdown report plus JSON/CSV outputs

## Design

The implementation keeps the current experiment scripts as the source of truth and adds a thin orchestration layer rather than rewriting experiment internals.

### Parameterization

Existing scripts are updated to respect environment variables for:

- sample count: `BATTERYCLAW_N_SAMPLES`
- source output directory: `BATTERYCLAW_SOURCE_RESULTS_DIR` / `BATTERYCLAW_SOURCE_OUTPUT_DIR`
- cross output directory: `BATTERYCLAW_CROSS_OUTPUT_DIR`
- robustness output directory: `BATTERYCLAW_ROBUSTNESS_OUTPUT_DIR`
- LLM model: `BATTERYCLAW_LLM_MODEL`

### Unified runner

A new top-level script `test.py`:

- builds a clean run directory
- sets environment variables
- executes source, cross, robustness, timing, and report steps in sequence
- writes logs per stage
- writes a run manifest

### Reporting

The report builder is generalized to accept explicit input/output paths so the unified runner can generate:

- one main report
- one appendix report
- one summary CSV directory

### Cross-dataset audit scoring

Cross-dataset target-side audit quality remains `N/A` for hallucination, traceability, and meta coverage when no target-side ground truth exists.

