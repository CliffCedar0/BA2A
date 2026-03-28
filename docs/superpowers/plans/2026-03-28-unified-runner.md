# Unified Runner Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a single `test.py` entrypoint that runs the full experiment suite with configurable sample size and emits one consolidated report.

**Architecture:** Keep the existing experiment scripts intact, parameterize them through environment variables, and orchestrate them from a top-level runner. Reuse the report builder for unified output instead of duplicating result-format logic.

**Tech Stack:** Python, subprocess orchestration, existing experiment scripts, JSON/CSV/Markdown reporting

---

### Task 1: Add failing tests for unified runner plumbing

**Files:**
- Create: `tests/test_unified_runner.py`
- Test: `tests/test_unified_runner.py`

- [ ] Write tests for deterministic sample selection and runner configuration.
- [ ] Run `pytest tests/test_unified_runner.py -q` and confirm failure.

### Task 2: Parameterize existing scripts

**Files:**
- Modify: `scripts/a2a_vs_standalone.py`
- Modify: `scripts/cross_dataset_eval.py`
- Modify: `scripts/robustness_eval.py`
- Modify: `scripts/timed_full_benchmark.py`
- Modify: `scripts/collect_per_model_timing.py`

- [ ] Add configurable sample-size support.
- [ ] Add configurable output directories.
- [ ] Ensure LLM model comes from environment defaults instead of hard overrides.
- [ ] Run syntax checks.

### Task 3: Generalize the report builder

**Files:**
- Modify: `scripts/build_1000_result_report.py`

- [ ] Add CLI arguments for input JSON paths and output locations.
- [ ] Keep existing default behavior intact.
- [ ] Make cross-dataset metrics explicitly `N/A` in the summary table when ground truth is unavailable.

### Task 4: Add top-level runner

**Files:**
- Create: `test.py`

- [ ] Add CLI parsing.
- [ ] Create run directory structure.
- [ ] Execute source, cross, robustness, timing, and report stages.
- [ ] Write logs and a manifest.

### Task 5: Verify end-to-end plumbing

**Files:**
- Test: `tests/test_unified_runner.py`
- Test: `tests/test_saber_blending.py`
- Test: `tests/test_robustness_eval.py`

- [ ] Run targeted pytest coverage.
- [ ] Run `python test.py --help`.
- [ ] Run `python scripts/build_1000_result_report.py --help`.
