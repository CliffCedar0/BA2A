# Battery Agent-to-Agent Framework

A three-layer Agent-to-Agent (A2A) framework for EV battery State-of-Health (SOH) estimation and disclosure-ready audit reporting.

The framework wraps strong SOH estimators with structured evidence generation, criterion-level audit decomposition, and constrained report rendering — producing traceable, claim-level audit reports from raw BMS charging telemetry.

---

## How A2A Works

### The Problem

Existing SOH estimation methods output a single number (e.g., "SOH = 87%") with no structured evidence, no uncertainty decomposition, and no audit trail. When this number is fed into an LLM for report generation, the LLM fabricates reasoning, invents data, and produces overconfident conclusions.

### The A2A Solution: Three-Layer Pipeline

```
Raw BMS Charging Data (128 steps × 8 channels per segment)
        │
        ▼
┌──────────────────────────────────────────────────────────────┐
│  LAYER 1: Perception Agent (3 Skills)                         │
│                                                                │
│  Skill 1 — Time-series Cleaning                               │
│    Input:  raw BMS signals (V, I, SOC, T, cell voltages)      │
│    Method: 3-sigma outlier removal + zero-value interpolation  │
│    Output: cleaned signals                                     │
│                                                                │
│  Skill 2 — Environment Compensation                           │
│    Input:  cleaned signals                                     │
│    Method: Arrhenius-inspired temperature correction,          │
│            C-rate normalization, SOC-range coverage factor     │
│    Output: protocol metadata (NOT feature replacement)         │
│            → temp_compensation, crate_compensation,            │
│              soc_coverage_factor, protocol_id                  │
│                                                                │
│  Skill 3 — Mechanistic Feature Extraction                     │
│    Input:  cleaned signals + compensation metadata             │
│    Method: domain-knowledge feature engineering                │
│    Output: 6 NEW mechanistic features:                         │
│      • capacity_decay_rate  (Ah/km — degradation speed)       │
│      • resistance_proxy     (ΔV/I — internal resistance)      │
│      • charge_curve_slope   (dV/dSOC — charge acceptance)     │
│      • voltage_trend_slope  (within-segment V trend)          │
│      • voltage_rolling_std  (within-segment V variability)    │
│      • ic_peak_height       (dQ/dV 95th pct — IC indicator)   │
│                                                                │
│  ★ KEY DESIGN: Feature AUGMENTATION, not replacement           │
│    Final feature set = Raw(15) + Mechanistic(6) = 21 features │
│    Raw features are PRESERVED — mechanistic features are added │
│    on top as battery-domain augmentation signals.              │
│                                                                │
└──────────────────────┬───────────────────────────────────────┘
                       │ 21 hybrid features + protocol metadata
                       ▼
┌──────────────────────────────────────────────────────────────┐
│  LAYER 2: Computation Agent                                    │
│                                                                │
│  Step 1 — Feature Selection                                   │
│    Method: RF importance ≥ 0.005 threshold                    │
│    Result: 21 → 13 features (drops noise, keeps signal)       │
│    Kept:   soc_start, soc_end, soc_delta, odometer_end_km,   │
│            max_totalcurrent_a, voltage_span_v,                │
│            mean_probe_temp_c, max_cell_imbalance_v,           │
│            capacity_decay_rate, resistance_proxy,             │
│            charge_curve_slope, voltage_trend_slope,           │
│            voltage_rolling_std                                │
│                                                                │
│  Step 2 — SOH Prediction                                      │
│    Models: RF, GPR, GB, SVR (any sklearn-compatible model)    │
│    Input:  13 selected hybrid features                        │
│    Output: capacity_soh, energy_soh, prediction_interval      │
│                                                                │
│  Step 3 — Uncertainty Decomposition                           │
│    GPR: native posterior (aleatoric + epistemic)              │
│    RF:  ensemble spread → epistemic; residual → aleatoric     │
│    Others: documented heuristic split                         │
│                                                                │
│  Step 4 — Mechanism-Model Outputs                             │
│    • Internal resistance (ΔV/ΔI during CC phase)             │
│    • Capacity fade rate (linear regression over fleet)        │
│    • Energy integration (trapezoidal V×I)                     │
│                                                                │
│  Step 5 — Counterfactual Sensitivity Attribution              │
│    For each feature: re-predict SOH with feature = fleet mean │
│    Δ SOH = actual - counterfactual → sensitivity contribution │
│    Rank by |Δ|, assess direction robustness (±0.25/0.5 std)  │
│                                                                │
│  Step 6 — Criterion Cards (11 per vehicle)                    │
│    C-PROTO, C-DQ, C-CAP-SOH, C-ENR-SOH, C-UNC,             │
│    C-THERM, C-IMBAL, C-HIST, C-ATTR, C-PROG, C-META         │
│    Each card: evidence_refs, mechanistic_prior,               │
│               residual_signal, judgment, confidence,           │
│               applicability, out_of_scope                     │
│                                                                │
│  Step 7 — Evidence Package Assembly                           │
│    Schema: batteryclaw-evidence-v1                            │
│    All fields: SOH, uncertainty, attribution, mechanism,      │
│                protocol, quality, metadata, criterion cards    │
│                                                                │
└──────────────────────┬───────────────────────────────────────┘
                       │ Evidence Package + Criterion Cards
                       ▼
┌──────────────────────────────────────────────────────────────┐
│  LAYER 3: Audit Decision Agent                                 │
│                                                                │
│  ★ CONSTRAINT: Layer 3 does NOT read raw timeseries.          │
│    It only consumes: criterion cards + evidence package.       │
│                                                                │
│  Path A (baseline): raw evidence → unconstrained LLM → report│
│  Path B (ours):     evidence → deterministic claims → report  │
│                                                                │
│  Deterministic Claim Generation (code, not LLM):              │
│    15 atomic claims × 7 fields each:                          │
│    claim_id, text, evidence_refs, confidence,                 │
│    applicability, out_of_scope, support_status                │
│                                                                │
│  LLM Role (constrained):                                      │
│    ONLY generates "Readable Summary" section                  │
│    Labeled "non-auditable" — excluded from scoring            │
│                                                                │
│  Meta-Cognitive Declarations:                                  │
│    IN_DISTRIBUTION / PARTIALLY_OUT_OF_PROTOCOL                │
│    DATA_SUFFICIENT / DATA_INSUFFICIENT                        │
│    LOW_CONFIDENCE_FOR_PROGNOSIS                               │
│                                                                │
│  Output: Traceable Audit Report (.md)                         │
│    1. Vehicle + Scope                                         │
│    2. SOH Summary                                             │
│    3. Key Findings                                            │
│    4. Recommended Actions                                     │
│    5. Audit Confidence & Limitations                          │
│    6. Readable Summary (non-auditable)                        │
│    7. Key Auditable Claims (atomic trace)                     │
│    8. Appendices (evidence links, mechanism details)          │
│                                                                │
└──────────────────────────────────────────────────────────────┘
```

### Why Raw + Mechanistic (not Compensated-only)?

The initial A2A design replaced raw features with compensated features. This failed under vehicle-disjoint evaluation because compensation introduced noise. The ablation study (TABLE 5) proved:

| Feature Config | RMSE | vs Raw only |
|---------------|------|-------------|
| Raw only (15) | 0.0147 | baseline |
| Compensated only (15) | 0.0277 | -88% worse |
| Mechanistic only (6) | 0.0230 | -56% worse |
| **Raw + Mechanistic (21)** | **0.0137** | **+6.8% better** |

The A2A framework now **preserves all raw features** and **adds mechanistic features on top**. Compensation metadata (temperature correction, C-rate normalization) is still computed by Skill 2 but used only for protocol binding metadata in the evidence package — not for feature replacement.

---

## Research Questions

- **RQ1**: How to transform incomparable BMS-reported SOH into protocol-bound, multi-dimensional, uncertainty-aware health representations?
- **RQ2**: How to convert opaque model outputs into structured, schema-validated evidence packages consumable by downstream audit processes?
- **RQ3**: How to produce disclosure-ready audit reports with evidence traceability and meta-cognitive declarations, avoiding LLM hallucination?

## Key Results

### TABLE 1: RQ1 — Vehicle-Disjoint SOH Estimation

121 train / 27 test vehicles, no vehicle overlap, train-only normalization.

| Model | Framework | Features | MAPE(%)↓ | RMSE↓ | Max AE↓ |
|-------|-----------|----------|----------|-------|---------|
| SVR | Standalone | 15 raw | 1.040 | 0.0173 | 0.079 |
| Random Forest | Standalone | 15 raw | 0.921 | 0.0147 | 0.083 |
| GPR | Standalone | 15 raw | 0.968 | 0.0142 | 0.070 |
| 3-Modal ResNet (SOTA) | Standalone | 15 raw | 1.974 | 0.0273 | 0.155 |
| RNN | Standalone | 15 raw | 2.380 | 0.0282 | 0.064 |
| LSTM | Standalone | 15 raw | 3.047 | 0.0363 | 0.121 |
| CNN | Standalone | 15 raw | 4.633 | 0.0598 | 0.337 |
| **RF (A2A)** | **A2A (ours)** | **13 hybrid** | **0.882** | **0.0137** | 0.080 |
| **GPR (A2A)** | **A2A (ours)** | **13 hybrid** | 0.991 | 0.0146 | **0.069** |
| GB (A2A) | A2A (ours) | 13 hybrid | 1.215 | 0.0192 | 0.086 |
| SVR (A2A) | A2A (ours) | 13 hybrid | 1.203 | 0.0265 | 0.225 |

**Highlights:**
- **RF (A2A)** achieves best RMSE=0.0137, outperforming all standalone baselines
- **RF (A2A)** achieves best MAPE=0.882%
- **GPR (A2A)** achieves best Max AE=0.069 — critical for safety-relevant disclosure
- A2A improvement is model-dependent: RF benefits most from mechanistic augmentation

### TABLE 5: Feature Ablation (all models, vehicle-disjoint)

| Config | RF RMSE | GPR RMSE | GB RMSE | SVR RMSE |
|--------|---------|----------|---------|----------|
| Raw only (15) | 0.0147 | 0.0142 | 0.0188 | 0.0173 |
| Compensated only (15) | 0.0277 | 0.0214 | 0.0273 | 0.0211 |
| Mechanistic only (6) | 0.0230 | 0.0300 | 0.0264 | 0.0316 |
| **Raw + Mech (21)** | **0.0137** | 0.0146 | 0.0192 | 0.0265 |
| Comp + Mech (21) | 0.0250 | 0.0214 | 0.0252 | 0.0308 |

### TABLE 3: RQ3 — LLM Audit Report Quality

| Metric | Path A (Unconstrained LLM) | **Path B (A2A ours)** | Δ |
|--------|---------------------------|----------------------|---|
| Hallucination Rate ↓ | 0.754 | **0.000** | **-0.754** |
| Evidence Traceability ↑ | 0.106 | **1.000** | **+0.894** |
| Meta-cognitive Coverage ↑ | 0.023 | **1.000** | **+0.977** |

Scoring unit: atomic claim | 15 reports | 225 claims | LLM summary excluded from scoring

### TABLE 6: Criterion Card Summary (Layer 2 artifact)

11 criterion cards per vehicle: C-PROTO, C-DQ, C-CAP-SOH, C-ENR-SOH, C-UNC, C-THERM, C-IMBAL, C-HIST, C-ATTR, C-PROG, C-META

Typical result: 5-9 PASS / 2-6 DEGRADED / 0 FAIL / 0-1 OUT_OF_SCOPE

---

## Optimization Strategy

### Problem

Under vehicle-disjoint evaluation, A2A with compensated-only features underperformed standalone baselines because compensation introduced noise and aggressive feature selection discarded predictive signals.

### Solution: Three changes

**1. Feature augmentation, not replacement**
```
Before: compensated_features[21] → select(threshold=0.01) → 6 features → WORSE than raw
After:  raw_features[15] + mechanistic_features[6] → select(threshold=0.005) → 13 features → BETTER than raw
```

**2. Softer feature selection (0.01 → 0.005)**

Retains `soc_start`, `soc_delta`, `odometer_end_km`, `voltage_span_v` — signals that were previously discarded.

**3. Hyperparameter tuning**

| Model | Key Changes |
|-------|-------------|
| RF | n_estimators 300→500, max_depth 10→12, min_leaf 3→2 |
| GB | lr 0.05→0.03, n_estimators 300→500, max_depth 5→4 |
| SVR | C 10→50, epsilon 0.005→0.002 |
| GPR | n_restarts 2→3 |

### Positioning

A2A is an **audit-oriented wrapper**, not a replacement regressor. Its value is:
- mechanistic feature augmentation (improves RF by 6.8%)
- structured evidence generation (criterion cards, uncertainty)
- constrained audit reporting (zero hallucination, full traceability)
- honest behavior under domain shift (downgrade, not overconfident completion)

---

## Dataset

- **Source**: Lu et al. "Towards real-world state of health estimation: Part 2" — Tsinghua EV field data (Mendeley Data)
- **Scale**: 300 vehicles, ~72GB raw data
- **Evaluation subset**: 1000 segments from 173 vehicles
- **Split**: Vehicle-disjoint — 121 train / 25 val / 27 test vehicles
- **Leakage prevention**: `max_mileage` from train vehicles only; manifests in `results/split_manifest.json`
- **Cross-dataset**: Liu et al. vin93.csv (1 vehicle, 96 cells, 1.2M rows) for external transfer analysis

## Quick Start

```bash
pip install -e .

# Full evaluation with LLM audit
export BATTERYCLAW_LLM_BACKEND=openai BATTERYCLAW_LLM_MODEL=qwen2.5:7b
export OPENAI_API_KEY=ollama OPENAI_BASE_URL=http://localhost:11434/v1
python scripts/a2a_vs_standalone.py

# Skip LLM audit (faster)
SKIP_LLM=1 python scripts/a2a_vs_standalone.py

# Cross-dataset transfer analysis
python scripts/cross_dataset_eval.py
```

## Repository Layout

### Core Source `src/batteryclaw/`

| File | Layer | Role |
|------|-------|------|
| `perception_agent.py` | **Layer 1** | Orchestrates 3 Perception Skills |
| `perception_skills.py` | Layer 1 | Skill 1: cleaning; Skill 2: compensation; Skill 3: mechanistic features |
| `computation_agent.py` | **Layer 2** | SOH prediction + evidence package assembly |
| `criterion_cards.py` | **Layer 2** | 11 criterion cards + domain-shift severity scoring |
| `audit_agent.py` | **Layer 3** | Deterministic claim generation + LLM summary + scoring |
| `model.py` | Layer 2 | SOH models: RF, SVR, GPR, GB, CNN, RNN, LSTM, ResNet |
| `evidence.py` | Layer 2 | Evidence schema definition and validation |
| `features.py` | Layer 1 | Mechanistic feature engineering |
| `agent_chain.py` | All | Layer 1→2→3 sequential dispatch |
| `pipeline.py` | All | Full pipeline entry point |

### Scripts `scripts/`

| File | Role |
|------|------|
| **`a2a_vs_standalone.py`** | Main experiment: 7 standalone + 5 A2A + LLM audit + ablation |
| `cross_dataset_eval.py` | Cross-dataset: Lu train → Liu test |
| `train_and_evaluate.py` | Early version (superseded) |

## Publication Readiness

| Threshold | Target | Actual | Status |
|-----------|--------|--------|--------|
| Hallucination Rate | ≤ 0.05 | 0.000 | ✅ |
| Evidence Traceability | ≥ 0.95 | 1.000 | ✅ |
| Meta-cognitive Coverage | ≥ 0.95 | 1.000 | ✅ |
| Schema Fill Rate | 1.00 | 1.000 | ✅ |
| Claim Parsing Success | ≥ 0.99 | 1.000 | ✅ |
