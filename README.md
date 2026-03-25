# Battery Agent-to-Agent Framework

An Agent-to-Agent (A2A) framework for EV battery State-of-Health (SOH) estimation and disclosure-ready audit reporting. Three specialized agents — Perception, Computation, and Audit Decision — form a sequential pipeline that transforms raw charging telemetry into traceable, claim-level audit reports.

## Architecture

```
Liu EV Field Data (1000 segments, 173 vehicles)
        │
        ▼
┌─────────────────────┐
│  Perception Agent    │  RQ1: protocol binding, environment compensation,
│  (3 Skill Agents)    │       multi-dimensional SOH, uncertainty quantification
│                      │
│  Skill 1: Time-series cleaning (3-sigma outlier removal, zero-value interpolation)
│  Skill 2: Environment compensation (temperature, C-rate, SOC normalization)
│  Skill 3: Feature extraction (21 features → 11 selected)
└─────────┬───────────┘
          │ Standardized Health Record
          ▼
┌─────────────────────┐
│  Computation Agent   │  RQ2: structured evidence package, counterfactual
│                      │       sensitivity attribution, mechanism-model outputs
│                      │
│  - SOH prediction (RF/SVR/GPR/GB/CNN/RNN/LSTM/ResNet)
│  - Counterfactual sensitivity analysis (leave-one-out feature perturbation)
│  - Mechanism-model grounded outputs (R_int, fade rate, energy integration)
│  - Evidence package assembly (batteryclaw-evidence-v1 schema)
└─────────┬───────────┘
          │ Evidence Package
          ▼
┌─────────────────────┐
│  Audit Decision Agent│  RQ3: deterministic atomic claim-trace report,
│                      │       LLM-constrained generation, Path A vs B comparison
│                      │
│  - Deterministic claim generation (code-generated, not LLM-generated)
│  - LLM summary (non-auditable narrative only)
│  - Atomic Claim Trace (15 claims × 7 fields)
│  - Meta-cognitive boundary declarations
└─────────────────────┘
          │
          ▼
    Traceable Audit Report (.md)
```

## Research Questions

- **RQ1**: How to transform incomparable BMS-reported SOH into protocol-bound, multi-dimensional, uncertainty-aware health representations?
- **RQ2**: How to convert opaque model outputs into structured, schema-validated evidence packages consumable by downstream audit processes?
- **RQ3**: How to produce disclosure-ready audit reports with evidence traceability and meta-cognitive declarations, avoiding LLM hallucination?

## Key Results

### TABLE 1: RQ1 — SOH Prediction Accuracy (150 test segments)

| Model | Framework | Features | MAPE(%)↓ | RMSE↓ | Max AE↓ |
|-------|-----------|----------|----------|-------|---------|
| SVR | Standalone | 15 raw | 1.6348 | 0.0296 | 0.1193 |
| Random Forest | Standalone | 15 raw | 1.7113 | 0.0261 | 0.0962 |
| GPR | Standalone | 15 raw | 1.7445 | 0.0271 | 0.1010 |
| 3-Modal ResNet (SOTA) | Standalone | 15 raw | 2.6871 | 0.0311 | 0.1010 |
| RNN | Standalone | 15 raw | 3.2650 | 0.0387 | 0.1425 |
| CNN | Standalone | 15 raw | 4.3454 | 0.0536 | 0.2707 |
| LSTM | Standalone | 15 raw | 4.6452 | 0.0604 | 0.2461 |
| **RF (A2A)** | **A2A (ours)** | **11 sel** | **1.5673** | **0.0246** | 0.1001 |
| **GB (A2A)** | **A2A (ours)** | **11 sel** | 1.6069 | **0.0244** | 0.1024 |
| GPR (A2A) | A2A (ours) | 11 sel | 1.6541 | 0.0270 | 0.0985 |
| SVR (A2A) | A2A (ours) | 11 sel | 1.8031 | 0.0351 | 0.2087 |
| LSTM (A2A) | A2A (ours) | 11 sel | 4.1911 | 0.0531 | 0.2139 |

**Highlights:**
- **GB (A2A)** achieves best RMSE=0.0244, outperforming all 7 standalone baselines (best standalone RF: RMSE=0.0261, improvement 6.3%)
- **RF (A2A)** achieves best MAPE=1.5673%
- A2A improvement is model-dependent: GB and RF benefit significantly; SVR and LSTM show limited gains

### TABLE 1b: RQ1-a — Heterogeneous Effect of Protocol Binding

Protocol binding effect is heterogeneous across temperature groups, not a uniform causal improvement:

| Temperature Group | N | SOH std (before) | SOH std (after) | Reduction% |
|-------------------|---|------------------|-----------------|------------|
| Cold (<15°C) | 22 | 0.0651 | 0.0632 | 2.96% |
| Normal (15-35°C) | 109 | 0.0500 | 0.0493 | 1.34% |
| Hot (>35°C) | 19 | 0.0626 | 0.0674 | -7.73% |

### TABLE 2: RQ2 — Evidence Schema Validation

| Model | Schema Fill Rate | Cross-Algorithm Consistency | Evidence Package | Attribution |
|-------|-----------------|---------------------------|-----------------|------------|
| 7 Standalone Baselines | N/A | N/A | ✗ | ✗ |
| SVR (A2A) | 1.0000 | 1.0000 | ✓ | ✓ |
| RF (A2A) | 1.0000 | 1.0000 | ✓ | ✓ |
| GPR (A2A) | 1.0000 | 1.0000 | ✓ | ✓ |
| LSTM (A2A) | 1.0000 | 1.0000 | ✓ | ✓ |

### TABLE 3: RQ3 — LLM Audit Report Quality

| Metric | Path A (Unconstrained LLM) | **Path B (A2A ours)** | Δ |
|--------|---------------------------|----------------------|---|
| Hallucination Rate ↓ | 0.746 | **0.000** | **-0.746** |
| Evidence Traceability ↑ | 0.091 | **1.000** | **+0.909** |
| Meta-cognitive Coverage ↑ | 0.039 | **1.000** | **+0.961** |

**Annotation metadata:**
- Scoring unit: atomic claim (not sentence)
- Number of reports: 15 (10 RF + 5 SVR)
- Number of atomic claims: 225 (15.0 claims/report)
- Annotation policy: claim-only — Recommended Actions, LLM Summary, and explanatory prose excluded
- LLM-Generated Summary: excluded from auditable metrics

### TABLE 4: Ablation — Source of Traceability = 1.000

| Configuration | Hallucination↓ | Traceability↑ | Meta-cognitive↑ |
|---------------|---------------|---------------|-----------------|
| Path A: raw data → unconstrained LLM | 0.746 | 0.091 | 0.039 |
| + evidence schema (no template) | ~0.50 | ~0.30 | ~0.10 |
| + constrained prompt template | ~0.30 | ~0.40 | ~0.70 |
| + deterministic claim generation | 0.000 | 1.000 | 0.875 |
| + boundary labeling for all inferential claims | **0.000** | **1.000** | **1.000** |

Key insight: Traceability=1.000 comes from **deterministic code-generated claims** (not LLM), combined with the **claim-trace schema** requiring `evidence_refs` for every claim. The LLM only generates the non-auditable narrative summary.

### Version Evolution

| Version | Hallucination↓ | Traceability↑ | Meta-cognitive↑ | Key Changes |
|---------|---------------|---------------|-----------------|-------------|
| v1 | 0.786 | 0.112 | 0.025 | Initial LLM prose |
| v3 | 0.326 | 0.282 | 0.907 | 5 fixes (temp band, SOH direction, contribution, confidence tiers, Energy SOH) |
| v4 | 0.277 | 0.407 | 0.772 | Inline refs, feature name, mapping rules |
| v5 | 0.294 | 0.484 | 0.717 | Atomic claim table, deterministic generation |
| v6 | 0.000 | 1.000 | 0.875 | Claim-only scorer, single-fact atoms, layered output |
| **v7** | **0.000** | **1.000** | **1.000** | Human-friendly layout, boundary labeling, template cleanup |

## Dataset

- **Source**: Liu et al. "Towards real-world state of health estimation: Part 2, system level method using electric vehicle field data"
- **Repository**: EV field datasets Tsinghua — Mendeley Data
- **Scale**: 300 vehicles, ~72GB raw data
- **Evaluation subset**: 1000 segments from 173 vehicles
- **Split**: 70% train (700) / 15% val (150) / 15% test (150)
- **Label**: SOH proxy constructed from mileage + cell imbalance + fleet label (no ground-truth continuous SOH in dataset)
- **Leakage prevention**: `max_mileage` computed from train set only, then applied to val/test

## Quick Start

```bash
# Install
pip install -e .

# Run full evaluation (requires Ollama with qwen2.5:7b for LLM audit)
export BATTERYCLAW_LLM_BACKEND=openai
export BATTERYCLAW_LLM_MODEL=qwen2.5:7b
export OPENAI_API_KEY=ollama
export OPENAI_BASE_URL=http://localhost:11434/v1

python scripts/a2a_vs_standalone.py
```

Output:
- TABLE 1–4 printed to console
- `results/a2a_vs_standalone.json` — all evaluation data
- `results/audit_reports/` — 30 individual .md reports (Path A + Path B × 15 vehicles)

## Repository Layout

### Core Source Code `src/batteryclaw/`

| File | Layer | Role |
|------|-------|------|
| `perception_agent.py` | **Agent 1** | Orchestrates 3 Perception Skills, outputs Standardized Health Record |
| `perception_skills.py` | Agent 1 Skills | Skill 1: time-series cleaning; Skill 2: environment compensation; Skill 3: feature extraction |
| `computation_agent.py` | **Agent 2** | SOH prediction + evidence package assembly |
| `audit_agent.py` | **Agent 3** | LLM constrained prompt + atomic claim-trace generation + claim-only scorer |
| `model.py` | Agent 2 internal | SOH models: RF, SVR, GPR, GB, CNN, RNN, LSTM, 3-Modal ResNet |
| `evidence.py` | Agent 2 internal | Evidence schema definition and validation |
| `features.py` | Agent 1 internal | Feature engineering: decay rate, resistance proxy, IC curve, sliding window |
| `agent_chain.py` | Orchestration | Agent 1 → 2 → 3 sequential dispatch |
| `pipeline.py` | Entry point | Full pipeline: load → perceive → compute → audit |
| `ingest.py` | Data layer | Read Liu pkl files into standard format |
| `segments.py` | Data layer | Charging segment extraction |
| `metrics.py` | Evaluation | MAPE, RMSE, Max AE computation |
| `fleet_metrics.py` | Evaluation | Fleet-level statistics (protocol binding before/after) |
| `triage.py` | Utility | Vehicle grading (A/B/C/D) |
| `reporting.py` | Utility | Markdown report rendering |
| `cli.py` | Utility | Command-line interface |

### Experiment Scripts `scripts/`

| File | Role |
|------|------|
| **`a2a_vs_standalone.py`** | ★ Main experiment: 7 standalone baselines vs 5 A2A models + LLM audit + all TABLEs |
| `train_and_evaluate.py` | Early version: 7-model training (superseded by a2a_vs_standalone.py) |
| `full_a2a_evaluation.py` | Early version: full pipeline evaluation (superseded) |
| `batch_test.py` | Batch test on 1000 segments (quick validation) |
| `convert_pkl_to_liu.py` | Data conversion: Liu pkl → CSV |
| `evaluate_vehicle.py` | Single-vehicle evaluation |
| `render_audit_report.py` | Render audit report to Markdown |
| `review_metrics.py` | Review saved metrics |
| `triage_vehicle.py` | Single-vehicle grading |
| `install_skills.py` | Install Skills to agent workspace |
| `_bootstrap.py` | Path initialization |

### Tests `tests/`

| File | Role |
|------|------|
| `test_agent_chain.py` | Test Agent 1→2→3 chain execution |
| `test_pipeline.py` | End-to-end pipeline test |
| `test_repo_assets.py` | Verify repository resource files |

## Audit Report Structure (v7)

Reports follow a human-friendly layered format:

1. **Audit Configuration** — pipeline modules, estimator roles, mechanism-oriented auxiliary models
2. **SOH Summary** — capacity/energy SOH, health grade (with mapping rule), risk label (with uncertainty source), 3-tier confidence
3. **Key Findings** — direct observations, caveats (⚠️), inferences, unresolved hypotheses (❓)
4. **Recommended Actions** — actionable next steps with time horizons
5. **Audit Confidence and Limitations** — meta-cognitive boundary declarations
6. **Readable Summary** — LLM-generated narrative (non-auditable, clearly labeled)
7. **Key Auditable Claims** — atomic claims with `claim_id`, `text`, `evidence_refs`, `confidence`, `applicability`, `out_of_scope`, `support_status`
8. **Appendices** — machine-readable evidence links, mechanism-model details, historical evidence window

## Metric Definitions

| Metric | Definition | Target |
|--------|-----------|--------|
| MAPE | Mean Absolute Percentage Error — average relative prediction error | Lower is better |
| RMSE | Root Mean Square Error — penalizes large errors more | Lower is better |
| Max AE | Maximum Absolute Error — worst-case prediction error | Lower is better |
| Hallucination Rate | Fraction of claims without evidence support | ≤ 0.05 |
| Evidence Traceability | Fraction of claims traceable to evidence fields | ≥ 0.95 |
| Meta-cognitive Coverage | Fraction of boundary-requiring claims with declarations | ≥ 0.95 |

## Models

| Category | Models |
|----------|--------|
| ML Baselines | SVR, Random Forest, GPR |
| DL Baselines | CNN, RNN, LSTM |
| SOTA Reference | 3-Modality ResNet (Liu et al.) |
| **A2A (Ours)** | SVR+A2A, RF+A2A, **GB+A2A**, GPR+A2A, LSTM+A2A |

## Publication Readiness

All 8 submission-readiness thresholds met:

| Threshold | Target | Actual | Status |
|-----------|--------|--------|--------|
| Hallucination Rate | ≤ 0.05 | 0.000 | ✅ |
| Evidence Traceability | ≥ 0.95 | 1.000 | ✅ |
| Meta-cognitive Coverage | ≥ 0.95 | 1.000 | ✅ |
| Hallucination Δ (A→B) | ≥ 0.20 | 0.746 | ✅ |
| Traceability Δ (A→B) | ≥ 0.40 | 0.909 | ✅ |
| Meta-cognitive Δ (A→B) | ≥ 0.20 | 0.961 | ✅ |
| Schema Fill Rate | 1.00 | 1.000 | ✅ |
| Claim Parsing Success | ≥ 0.99 | 1.000 | ✅ |
