# Battery SABER Framework

A three-layer SABER (Structured Agent-Based Evidence Reasoning) framework for EV battery State-of-Health (SOH) estimation and disclosure-ready audit reporting. SABER uses an Agent-to-Agent architecture with three specialized layers.

The framework wraps strong SOH estimators with structured evidence generation, criterion-level audit decomposition, and constrained report rendering — producing traceable, claim-level audit reports from raw BMS charging telemetry.

---

## How SABER Works

### The Problem

Existing SOH estimation methods output a single number (e.g., "SOH = 87%") with no structured evidence, no uncertainty decomposition, and no audit trail. When this number is fed into an LLM for report generation, the LLM fabricates reasoning, invents data, and produces overconfident conclusions.

### The SABER Solution: Three-Layer Pipeline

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
│  Step 2 — 3-Head SOH Prediction (Ensemble)                    │
│                                                                │
│    Head A: Mechanistic Prior                                  │
│      Model:  Ridge regression on 6 mechanistic features       │
│      Role:   physics-grounded baseline estimate               │
│      Output: prior_soh                                        │
│                                                                │
│    Head B: Tabular Residual                                   │
│      Model:  RF/GPR/GB/SVR on 13 selected hybrid features    │
│      Role:   data-driven correction on top of prior           │
│      Output: tabular_soh                                      │
│                                                                │
│    Head C: Sequence Residual                                  │
│      Model:  1D-CNN on raw 15 features (normalized)           │
│      Role:   capture temporal patterns missed by tabular      │
│      Output: sequence_soh                                     │
│                                                                │
│    Blender: Ridge meta-learner                                │
│      Trained on VALIDATION set predictions only (no leakage)  │
│      Input:  [prior_soh, tabular_soh, sequence_soh]           │
│      Output: final capacity_soh, energy_soh,                  │
│              prediction_interval                               │
│                                                                │
│  Step 3 — Uncertainty Decomposition                           │
│    Ensemble disagreement → epistemic uncertainty              │
│    Residual variance → aleatoric uncertainty                  │
│    GPR: also provides native posterior                        │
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
│  ★ 4 Internal Skills (orchestrated sequentially):              │
│                                                                │
│  Skill 1 — Retrieval Support                                  │
│    Input:  evidence package + vehicle ID + retrieval index    │
│    Method: pplx-embed-context-v1-0.6b semantic search         │
│    Output: retrieval_context (same-vehicle + cross-vehicle)   │
│                                                                │
│  Skill 2 — Policy Constraint                                  │
│    Input:  evidence package + local policy corpus             │
│    Method: semantic search over 61 Australian legal chunks    │
│    Output: policy_context + compliance_gaps                   │
│    Sources: ACL 2010, RVSA 2018, WHS Act/Reg, ACCC, etc.    │
│                                                                │
│  Skill 3 — Claim Construction (deterministic, NOT LLM)        │
│    19 atomic claims × 7 fields each:                          │
│    claim_id, claim_type, text, evidence_refs, confidence,    │
│    applicability, out_of_scope, support_status                │
│    Types: direct_observation, model_inference,                │
│           inferential_caveat, unresolved_hypothesis,          │
│           retrieval_supported_inference,                       │
│           external_constraint_inference                        │
│                                                                │
│  Skill 4 — Report Rendering                                   │
│    Dual-layer output:                                         │
│    Main body: human-readable with resolved evidence values    │
│    Appendices: machine-readable technical details             │
│                                                                │
│  Path A (baseline): raw evidence → unconstrained LLM → report│
│  Path B (ours):     evidence → 4 skills → traceable report   │
│                                                                │
│  LLM Role (constrained):                                      │
│    ONLY generates "Readable Summary" section                  │
│    Labeled "non-auditable" — excluded from scoring            │
│                                                                │
│  Output: Traceable Audit Report (.md)                         │
│    1. Case Status + Vehicle + Scope                           │
│    2. SOH Summary (with grade/risk mapping rules)             │
│    3. Key Conclusions (with Evidence Snapshots)               │
│    4. Recommended Actions (decision-oriented)                 │
│    5. Audit Confidence & Limitations                          │
│    6. Readable Summary (non-auditable)                        │
│    7. Key Auditable Claims (atomic trace table)               │
│    Appendices:                                                │
│    A. Machine-Readable Evidence Links                         │
│    B. Mechanism-Model Details                                 │
│    C. Historical Evidence Window                              │
│    D. Retrieval Context                                       │
│    E. Policy Context (citation-grade)                         │
│    F. Compliance Gaps                                         │
│                                                                │
└──────────────────────────────────────────────────────────────┘
```

### Why Raw + Mechanistic (not Compensated-only)?

The initial SABER design replaced raw features with compensated features. This failed under vehicle-disjoint evaluation because compensation introduced noise. The ablation study (TABLE 5) proved:

| Feature Config | RMSE | vs Raw only |
|---------------|------|-------------|
| Raw only (15) | 0.0160 | baseline |
| Compensated only (15) | 0.0278 | -74% worse |
| Mechanistic only (6) | 0.0234 | -46% worse |
| Raw + Mech (21) | 0.0146 | +9.6% better |
| **SABER selected (13)** | **0.0147** | **+8.1% better** |
| **SABER 3-head blended** | **0.0129** | **+19.4% better** |

The SABER framework now **preserves all raw features** and **adds mechanistic features on top**. Compensation metadata (temperature correction, C-rate normalization) is still computed by Skill 2 but used only for protocol binding metadata in the evidence package — not for feature replacement.

---

## Research Questions

- **RQ1**: How to transform incomparable BMS-reported SOH into protocol-bound, multi-dimensional, uncertainty-aware health representations?
- **RQ2**: How to convert opaque model outputs into structured, schema-validated evidence packages consumable by downstream audit processes?
- **RQ3**: How to produce disclosure-ready audit reports with evidence traceability and meta-cognitive declarations, avoiding LLM hallucination?

## Key Results

### TABLE 1: RQ1 — Vehicle-Disjoint SOH Estimation

121 train / 27 test vehicles, no vehicle overlap, train-only normalization.

SABER models use the 3-head ensemble (Prior + Tabular + Sequence → Ridge blender). The blender is trained on validation-set predictions only — no test leakage.

| Model | Framework | Features | MAPE(%)↓ | RMSE↓ | Max AE↓ |
|-------|-----------|----------|----------|-------|---------|
| SVR | Standalone | 15 raw | 0.968 | 0.0145 | 0.069 |
| Random Forest | Standalone | 15 raw | 1.123 | 0.0160 | 0.078 |
| GPR | Standalone | 15 raw | 1.059 | 0.0153 | 0.078 |
| 3-Modal ResNet | Standalone | 15 raw | 1.974 | 0.0273 | 0.155 |
| RNN | Standalone | 15 raw | 2.380 | 0.0282 | 0.064 |
| LSTM | Standalone | 15 raw | 3.047 | 0.0363 | 0.121 |
| CNN | Standalone | 15 raw | 4.633 | 0.0598 | 0.337 |
| **RF (SABER)** | **SABER (ours)** | **13 hybrid** | **0.826** | **0.0129** | 0.087 |
| GPR (SABER) | SABER (ours) | 13 hybrid | 0.977 | 0.0141 | **0.067** |
| GB (SABER) | SABER (ours) | 13 hybrid | 1.096 | 0.0168 | 0.092 |
| SVR (SABER) | SABER (ours) | 13 hybrid | 1.270 | 0.0319 | 0.289 |
| LSTM (SABER) | SABER (ours) | 13 hybrid | 2.937 | 0.0349 | 0.129 |

**Highlights:**
- **RF (SABER)** achieves best RMSE=0.0129, outperforming all 7 standalone baselines (best standalone SVR: RMSE=0.0145, improvement **10.7%**)
- **RF (SABER)** achieves best MAPE=0.826%
- **GPR (SABER)** achieves best Max AE=0.067 — critical for safety-relevant disclosure
- SABER improvement is model-dependent: RF benefits most; SVR gains little from augmentation

### TABLE 7: 3-Head Predictor Ablation (RF backbone)

Each SABER model internally uses three prediction heads. This ablation shows their individual and combined performance:

| Config | MAPE(%)↓ | RMSE↓ | Max AE↓ | Description |
|--------|----------|-------|---------|-------------|
| Prior only | 2.416 | 0.0290 | **0.070** | Ridge on 6 mechanistic features |
| Tabular only | 0.930 | 0.0146 | 0.082 | RF on 13 selected hybrid features |
| Sequence only | 6.673 | 0.0694 | 0.152 | Prior + 1D-CNN residual on raw 15 |
| Prior + Tabular | 1.458 | 0.0189 | 0.060 | Mean blend |
| **All three (blended)** | **0.826** | **0.0129** | 0.087 | **Ridge meta-learner on val preds** |

The 3-head ensemble is the default SABER behavior — not a separate "Hybrid" variant.

### TABLE 5: Feature Ablation (all models, vehicle-disjoint)

| Config | RF RMSE | GPR RMSE | GB RMSE | SVR RMSE |
|--------|---------|----------|---------|----------|
| Raw only (15) | 0.0147 | 0.0142 | 0.0188 | 0.0173 |
| Compensated only (15) | 0.0277 | 0.0214 | 0.0273 | 0.0211 |
| Mechanistic only (6) | 0.0230 | 0.0300 | 0.0264 | 0.0316 |
| **Raw + Mech (21)** | **0.0137** | 0.0146 | 0.0192 | 0.0265 |
| Comp + Mech (21) | 0.0250 | 0.0214 | 0.0252 | 0.0308 |

### TABLE 3: RQ3 — LLM Audit Report Quality (qwen3:8b)

| Metric | Path A (Unconstrained LLM) | **Path B (SABER ours)** | Δ |
|--------|---------------------------|----------------------|---|
| Hallucination Rate ↓ | 0.723 | **0.000** | **-0.723** |
| Evidence Traceability ↑ | 0.102 | **1.000** | **+0.898** |
| Meta-cognitive Coverage ↑ | 0.030 | **1.000** | **+0.970** |

Scoring unit: atomic claim | 15 reports | 225 claims | LLM summary excluded from scoring

### Cross-Dataset Transfer: Lu (744 train) → Liu vin93 (324 test)

No ground-truth SOH labels for Liu target. Results are **transfer analysis**, not benchmark.

| Model | Framework | SOH Mean | Spread | Collapse? |
|-------|-----------|----------|--------|-----------|
| SVR | Standalone | 0.801 | 0.000 | ⚠️ COLLAPSE |
| RF | Standalone | 0.769 | 0.277 | ✗ |
| GPR | Standalone | 0.500 | 0.000 | ⚠️ COLLAPSE |
| 3-Modal ResNet | Standalone | 1.000 | 0.000 | ⚠️ COLLAPSE |
| CNN | Standalone | 0.500 | 0.000 | ⚠️ COLLAPSE |
| RNN | Standalone | 0.588 | 0.389 | ✗ |
| LSTM | Standalone | 0.806 | 0.121 | ✗ |
| **RF (SABER)** | **SABER (ours)** | **0.781** | **0.250** | **✗** |
| GB (SABER) | SABER (ours) | 0.750 | 0.276 | ✗ |
| GPR (SABER) | SABER (ours) | 0.732 | 0.423 | ✗ |
| SVR (SABER) | SABER (ours) | 0.689 | 0.440 | ✗ |

- **4/7 standalone collapse, 0/4 SABER collapse**
- Shift-gated: 5 features auto-dropped (z>3.0), SABER retrained with 8 safe features
- RF (SABER) = most balanced transfer candidate (mean=0.78, spread=0.25, no collapse)

### TABLE 6: Criterion Card Summary (Layer 2 artifact)

11 criterion cards per vehicle: C-PROTO, C-DQ, C-CAP-SOH, C-ENR-SOH, C-UNC, C-THERM, C-IMBAL, C-HIST, C-ATTR, C-PROG, C-META

Typical result: 5-9 PASS / 2-6 DEGRADED / 0 FAIL / 0-1 OUT_OF_SCOPE

---

## Optimization Strategy

### Problem

Under vehicle-disjoint evaluation, SABER with compensated-only features underperformed standalone baselines because compensation introduced noise and aggressive feature selection discarded predictive signals.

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

SABER is an **audit-oriented wrapper with integrated 3-head ensemble**. Its value is:
- 3-head prediction (prior + tabular + sequence → blended, improves RF by **19.4%**)
- mechanistic feature augmentation (Raw + 6 battery-domain features)
- structured evidence generation (criterion cards, uncertainty decomposition)
- constrained audit reporting (zero hallucination, full traceability)
- honest behavior under domain shift (shift-gating, downgrade, not overconfident completion)
- **0/4 SABER models collapse on cross-dataset transfer** (vs 4/7 standalone)

---

## Dataset

- **Source**: Lu et al. "Towards real-world state of health estimation: Part 2" — Tsinghua EV field data (Mendeley Data)
- **Scale**: 300 vehicles, ~72GB raw data
- **Evaluation subset**: 1000 segments from 173 vehicles
- **Split**: Vehicle-disjoint — 121 train / 25 val / 27 test vehicles
- **Leakage prevention**: `max_mileage` from train vehicles only; manifests in `results/split_manifest.json`
- **Cross-dataset**: Liu et al. vin93.csv (1 vehicle, 96 cells, 1.2M rows) for external transfer analysis

## Environment Setup

### Option 1: Conda (Recommended)

```bash
# Create dedicated conda environment
conda create -n BatteryA2A python=3.10 -y
conda activate BatteryA2A

# Install dependencies
pip install -r requirements.txt

# Install project in editable mode
pip install -e .

# macOS only: XGBoost requires libomp
brew install libomp
```

### Option 2: pip only

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -e .
```

### LLM Setup (for audit reports)

The audit layer uses a local LLM via [Ollama](https://ollama.ai):

```bash
# Install Ollama, then pull the model
ollama pull qwen3:8b

# Set environment variables
export BATTERYCLAW_LLM_BACKEND=openai
export BATTERYCLAW_LLM_MODEL=qwen3:8b
export OPENAI_API_KEY=ollama
export OPENAI_BASE_URL=http://localhost:11434/v1
```

### Verify Installation

```bash
conda activate BatteryA2A
python -c "from batteryclaw.prediction_skill import ThreeHeadPredictionSkill; print('OK')"
```

## Quick Start

```bash
conda activate BatteryA2A

# Run full dataset, all stages (formal + pilot + assemble)
python run.py

# Specify dataset size
python run.py --n 100
python run.py --n 1000

# Run only a specific stage
python run.py --n 1000 --groups formal
python run.py --groups pilot

# Specify Ollama server URL (for remote server deployment)
python run.py --n 1000 --ollama-url http://gpu-server:11434/v1

# Use a larger LLM model
python run.py --n 1000 --llm-model qwen2.5:14b

# Preview execution plan without running
python run.py --n 100 --print-plan
```

### Individual Scripts (advanced)

```bash
# Full evaluation with LLM audit (1000 segments, ~20 min)
python scripts/a2a_vs_standalone.py

# Skip LLM audit (faster, ~3 min)
SKIP_LLM=1 python scripts/a2a_vs_standalone.py

# Cross-dataset transfer (Lu → Liu vin93)
python scripts/cross_dataset_eval.py

# Robustness evaluation (4 scenarios × 3 seeds, ~60 min with LLM)
python scripts/robustness_eval.py

# Jupyter notebook (interactive, all experiments)
cd notebooks && jupyter notebook SABER_Full_Pipeline.ipynb
```

## Repository Layout

### Core Source `src/batteryclaw/`

| File | Layer | Role |
|------|-------|------|
| `perception_agent.py` | **Layer 1** | Orchestrates 3 Perception Skills |
| `perception_skills.py` | Layer 1 | Skill 1: cleaning; Skill 2: compensation; Skill 3: mechanistic features |
| `computation_agent.py` | **Layer 2** | SOH prediction + evidence package assembly |
| `criterion_cards.py` | Layer 2 | 11 criterion cards + 5 predictor-reliability cards |
| `audit_agent.py` | **Layer 3** | 4-skill audit orchestrator: retrieval → policy → claims → render |
| `retrieval.py` | Layer 3 Skill | Semantic retrieval (same-vehicle + cross-vehicle) via pplx-embed |
| `policy_retrieval.py` | Layer 3 Skill | Policy constraint retrieval from local Australian corpus |
| `model.py` | Layer 2 | SOH models: RF, SVR, GPR, GB, CNN, RNN, LSTM, ResNet |
| `evidence.py` | Layer 2 | Evidence schema definition and validation |
| `features.py` | Layer 1 | Mechanistic feature engineering |
| `agent_chain.py` | All | Layer 1→2→3 sequential dispatch |
| `pipeline.py` | All | Full pipeline entry point |

### Policy Corpus `data/policy_corpus/`

| File | Role |
|------|------|
| `corpus.json` | 61 embedded legal chunks (ACL, RVSA, WHS, ACCC, etc.) |
| `manifest.json` | Build metadata: sources, timestamps, model version |
| `raw/` | Raw HTML/JSON snapshots from 12 government sources |

Built offline via `scripts/build_policy_corpus.py`. Runtime audit uses local corpus only — no network access.

### Scripts `scripts/`

| File | Role |
|------|------|
| **`a2a_vs_standalone.py`** | Main experiment: 7 standalone + 6 SABER + LLM audit + ablation |
| `cross_dataset_eval.py` | Cross-dataset: Lu train → Liu test |
| `build_policy_corpus.py` | One-time offline policy corpus builder (12 Australian sources) |
| `train_and_evaluate.py` | Early version (superseded) |

## Audit Report Structure (Latest)

Reports use a dual-layer design: **human-readable conclusions** backed by **resolved evidence values**.

**Main Body (human-facing):**
1. **Case Status** — case_type (standard/degraded), completeness, decision_use_level
2. **SOH Summary** — capacity/energy SOH, health grade (with mapping rule A≥0.95, B≥0.85...), risk label (with uncertainty source), 3-tier confidence
3. **Key Conclusions** — each with `Why` + `Evidence Snapshot` (resolved field values) + `What limits`
4. **Recommended Actions** — decision-oriented with time horizons
5. **Audit Confidence & Limitations** — meta-cognitive boundary declarations
6. **Readable Summary** — LLM-generated (non-auditable, clearly labeled)
7. **Key Auditable Claims** — atomic claim trace table (19 claims × 7 fields)

**Appendices (technical/machine-readable):**
- A: Machine-Readable Evidence Links (sorted, deduplicated)
- B: Mechanism-Model Details (R_int, fade rate, energy integration methods)
- C: Historical Evidence Window (attribution ranking criteria)
- D: Retrieval Context (pplx-embed, same/cross-vehicle hits)
- E: Policy Context (citation-grade: title, section, URL, version, accessed, excerpt per hit)
- F: Compliance Gaps (gap_id, required_field, blocks_decision_type, linked_policy_refs, next_step)

**Key design principles:**
- Every claim shows **resolved evidence values**, not just dot-path references
- Policy claims show **inline excerpts** with citation metadata
- Compliance gap claims use **linked policy refs** (not global top hit)
- `None` values never appear — rendered as `unavailable` or omitted
- Case classification is strict: `best_case` only if fully complete + no gaps + in-protocol
- LLM summary is advisory only — all auditable conclusions are deterministic

## LLM Configuration

The audit layer uses a local LLM via Ollama for the non-auditable summary only:

| Setting | Value |
|---------|-------|
| Model | `qwen3:8b` (via Ollama) |
| Backend | OpenAI-compatible API (`http://localhost:11434/v1`) |
| Role | Generates "Readable Summary" section only |
| Scoring | LLM output is **excluded** from hallucination/traceability metrics |
| Fallback | If LLM unavailable, summary says "LLM summary unavailable" |

All 19 auditable claims are generated deterministically by code — not by the LLM.

## Publication Readiness

| Threshold | Target | Actual | Status |
|-----------|--------|--------|--------|
| Hallucination Rate | ≤ 0.05 | 0.000 | ✅ |
| Evidence Traceability | ≥ 0.95 | 1.000 | ✅ |
| Meta-cognitive Coverage | ≥ 0.95 | 1.000 | ✅ |
| Schema Fill Rate | 1.00 | 1.000 | ✅ |
| Claim Parsing Success | ≥ 0.99 | 1.000 | ✅ |
| SABER beats best standalone RMSE | yes | 0.0129 < 0.0145 | ✅ |
| No cross-dataset collapse | yes | 0/4 SABER collapse | ✅ |
| 3-head ensemble integrated | yes | Prior+Tabular+Seq | ✅ |
| Policy corpus built | yes | 61 chunks, 12 sources | ✅ |
| Retrieval + policy skills | yes | 4-skill audit agent | ✅ |

## Version History

| Version | Date | Key Changes |
|---------|------|-------------|
| v1 | 2025-03-24 | Initial LLM prose reports |
| v3 | 2025-03-25 | 5 fixes (temp band, SOH direction, confidence tiers, Energy SOH) |
| v5 | 2025-03-25 | Atomic claim table, deterministic generation |
| v6 | 2025-03-25 | Claim-only scorer, single-fact atoms, layered output |
| v7 | 2025-03-25 | Human-friendly layout, boundary labeling |
| v8 | 2025-03-26 | Retrieval + policy skills, pplx-embed integration |
| v9 | 2025-03-26 | Australian policy corpus (61 chunks), compliance gaps |
| v10 | 2025-03-27 | Resolved evidence refs, citation-grade policy excerpts, case classification |
