# Three-Layer Audit Architecture Addendum

> **Status**: Design addendum to the existing Agent-to-Agent technical design.
> **Scope**: Reinterprets the current BatteryClaw runtime as a single-vehicle, three-layer audit system.
> **Relationship to existing docs**: This document extends, not replaces, `agent-to-agent-technical-design.en.md`.

---

## 1. Purpose and Placement

The existing A2A design describes three sequential agents (Perception, Computation, Audit Decision). This addendum reframes them as a **three-layer audit architecture** aligned with two external inspirations:

- **MGRL** (*Mechanistically guided residual learning for battery state monitoring throughout life*) — for **mechanistic prior + residual/ML enhancement** as a modeling principle.
- **TrialGPT** — for **retrieval + criterion-level matching + aggregation/ranking** as an audit decomposition principle.

These two inspirations serve different roles:

| Inspiration | What it contributes | Where it enters |
|-------------|-------------------|-----------------|
| MGRL | Mechanistic priors as first-class evidence; residual learners as refinement signals | Layer 2: Criterion Matching |
| TrialGPT | Three-stage audit decomposition (retrieve, match criteria, aggregate decision) | Overall architecture (Layers 1-2-3) |

### Audit Unit

The **final decision unit is one target vehicle at a time**. Supporting evidence is drawn from three sources:

1. The target vehicle's **current charging segment** (primary)
2. The target vehicle's **historical windows** (when available)
3. **Cross-vehicle reference cohorts** (for fleet-relative benchmarking)

---

## 2. Three Runtime Layers

### Layer 1: Retrieval / Triage

**Built on**: `triage.py`, `ingest.py`, `segments.py`, entry path of `perception_agent.py`

**Responsibilities**:

| Step | Current implementation | Output |
|------|----------------------|--------|
| Segment detection | `segments.find_candidate_segments()` | Candidate charging segments |
| Protocol binding | `perception_skills.run_environment_compensation_skill()` | Protocol ID, temperature band, SOC window |
| Quality gate | `triage.triage_vehicle_file()` | `quality_flags`, `candidate_segment_count` |
| Candidate historical-window retrieval | (future: retrieve prior segments for same vehicle) | Historical context windows |
| Cross-vehicle reference-window retrieval | (future: fleet cohort matching) | Reference cohort statistics |

**Output artifacts**:

```
layer1.candidate_context.json
  ├── vehicle_id
  ├── candidate_segments[]
  ├── quality_flags[]
  ├── quality_gate_passed: bool
  └── recommended_next_step

layer1.retrieval_context.json
  ├── protocol_binding
  │   ├── protocol_id
  │   ├── temperature_band_c
  │   ├── soc_window
  │   ├── power_band_kw
  │   └── bounded_variability_proxy
  ├── historical_windows[]        # same-vehicle prior segments
  └── reference_cohort{}          # cross-vehicle fleet statistics
```

**Constraint**: Layer 1 outputs metadata and context only. It does not produce SOH estimates, judgments, or audit conclusions.

---

### Layer 2: Criterion Matching

**Built on**: `perception_skills.run_feature_extraction_skill()`, `computation_agent.py`, `model.py`

**Responsibilities**:

| Step | Current implementation | Output |
|------|----------------------|--------|
| Feature extraction | `perception_skills.run_feature_extraction_skill()` | 21 raw features (→ 11 selected) |
| SOH estimation | `model.evaluate_soh()` | Capacity SOH, uncertainty |
| Energy SOH | `perception_skills` (V*I integration) | Energy SOH |
| Uncertainty decomposition | `computation_agent._decompose_uncertainty()` | Aleatoric + epistemic |
| Physical attribution | `computation_agent._derive_physical_attribution()` | Ranked feature attributions |
| Evidence package assembly | `computation_agent._build_evidence_package()` | `batteryclaw-evidence-v1` schema |

**Expanded role**: Instead of producing a flat evidence package, Layer 2 generates **criterion cards** — structured per-criterion judgments that become the sole input for Layer 3.

#### 2.1 Criterion Card Schema

Each criterion card is a self-contained judgment unit:

```json
{
  "criterion_id": "C-CAP-SOH",
  "criterion_name": "Capacity SOH Evidence",
  "criterion_type": "quantitative",
  "evidence_refs": ["soh_estimate.value", "uncertainty.absolute"],
  "evidence_text": "Capacity SOH estimated at 0.8826 with prediction interval [0.864, 0.901].",
  "mechanistic_prior": {
    "source": "fleet_fade_rate_prior",
    "value": "-0.6814 %/10,000 km",
    "method": "Linear regression of capacity vs mileage across fleet"
  },
  "residual_signal": {
    "source": "random_forest_residual",
    "value": "+0.012",
    "interpretation": "ML model predicts slightly higher SOH than mechanistic prior alone"
  },
  "judgment": "PASS",
  "confidence": "HIGH",
  "applicability": "in_protocol",
  "out_of_scope": null,
  "notes": null
}
```

#### 2.2 Required Criterion Set

The following criteria must be evaluated for every vehicle audit:

| Criterion ID | Name | Type | Evidence Source |
|-------------|------|------|----------------|
| `C-PROTO` | Protocol Applicability | gate | `protocol_binding.*` |
| `C-DQ` | Data Quality Sufficiency | gate | `data_quality_score`, `quality_flags` |
| `C-CAP-SOH` | Capacity SOH Evidence | quantitative | `capacity_soh`, `prediction_interval` |
| `C-ENR-SOH` | Energy SOH Evidence | quantitative | `energy_soh`, `energy_computed_wh` |
| `C-UNC` | Uncertainty Adequacy | quantitative | `aleatoric_uncertainty`, `epistemic_uncertainty` |
| `C-THERM` | Thermal Condition | qualitative | `mean_probe_temp_c`, `temp_span_c` |
| `C-IMBAL` | Imbalance / Resistance Condition | qualitative | `max_cell_imbalance_v`, `internal_resistance_mohm` |
| `C-HIST` | Historical Change Evidence | quantitative | `soh_change_event.*` |
| `C-ATTR` | Mechanism Attribution Adequacy | qualitative | `dominant_attributed_feature.*`, `physical_attribution` |
| `C-PROG` | Prognosis Adequacy | quantitative | `future_band.*` |
| `C-META` | Metadata Completeness | gate | `metadata_availability.*` |

#### 2.3 MGRL Integration

MGRL is **not** being copied as a literal three-stage system. Its contribution is imported into Layer 2 as a **modeling principle**:

1. **Mechanistic prior estimates as first-class evidence**: Each criterion card has a `mechanistic_prior` field. For capacity SOH, this is the fleet-level fade-rate prior. For thermal condition, this is the expected temperature range from the protocol binding.

2. **Residual/compensatory learners as refinement signals**: The ML model (RF, GB, etc.) provides predictions that deviate from the mechanistic prior. This deviation is captured in the `residual_signal` field and is auditable.

3. **Mechanistic features and residual corrections as auditable evidence**: Both the prior and the residual are exposed as separate, traceable fields. The audit layer (Layer 3) can verify whether the ML refinement is consistent with the mechanistic expectation.

4. **Audit layer downstream of structured outputs**: Layer 3 never accesses raw timeseries. It only consumes criterion cards, which already embed the mechanistic-residual decomposition.

**Output artifact**:

```
layer2.criterion_cards.json
  ├── criterion_cards[]
  │   ├── criterion_id
  │   ├── criterion_name
  │   ├── criterion_type
  │   ├── evidence_refs[]
  │   ├── evidence_text
  │   ├── mechanistic_prior{}
  │   ├── residual_signal{}
  │   ├── judgment
  │   ├── confidence
  │   ├── applicability
  │   ├── out_of_scope
  │   └── notes
  └── summary
      ├── total_criteria: 11
      ├── passed: N
      ├── failed: N
      └── out_of_scope: N
```

---

### Layer 3: Aggregation / Audit Decision

**Built on**: `audit_agent.py`, `reporting.py`

**Responsibilities**:

| Step | Current implementation | Output |
|------|----------------------|--------|
| Risk aggregation | Health grade + risk label from criterion judgments | `audit_decision.risk_profile` |
| Claim trace generation | Deterministic code-generated atomic claims | `audit_decision.claim_trace[]` |
| Confidence summary | Three-tier (present-state / attribution / prognosis) | `audit_decision.confidence_tiers` |
| Meta-cognitive declarations | Boundary labeling for inferential/out-of-scope claims | `audit_decision.meta_cognitive[]` |
| Human-readable report | Markdown rendering with layered structure | Final `.md` report |
| LLM narrative (optional) | Constrained LLM summary (non-auditable) | Readable narrative appendix |

**Critical constraint**: Layer 3 **must not read raw timeseries directly**. It may only consume:
- Layer 2 criterion cards (`layer2.criterion_cards.json`)
- Layer 1 retrieval metadata (`layer1.retrieval_context.json`)

**Output artifacts**:

```
layer3.audit_decision.json
  ├── vehicle_id
  ├── risk_profile
  │   ├── health_grade: "B"
  │   ├── risk_label: "MEDIUM"
  │   └── grade_mapping_rule: "A>=0.95, B>=0.85, C>=0.70, D<0.70"
  ├── confidence_tiers
  │   ├── present_state: "HIGH"
  │   ├── attribution: "MEDIUM"
  │   └── prognosis: "LOW"
  ├── claim_trace[]
  │   ├── claim_id
  │   ├── text
  │   ├── evidence_refs[]
  │   ├── confidence
  │   ├── applicability
  │   ├── out_of_scope
  │   └── support_status
  ├── meta_cognitive[]
  │   ├── declaration
  │   └── scope
  └── criterion_summary
      ├── total: 11
      ├── passed: N
      ├── failed: N
      └── out_of_scope: N

Final human-readable report (.md)
  ├── Audit Configuration
  ├── SOH Summary
  ├── Key Findings
  ├── Recommended Actions
  ├── Audit Confidence and Limitations
  ├── Readable Summary (non-auditable)
  ├── Key Auditable Claims (atomic claim trace)
  └── Appendices (evidence links, mechanism details)
```

---

## 3. Data Flow and Artifact Boundaries

```
Raw pkl/csv
    │
    ▼
┌────────────────────────────────┐
│  Layer 1: Retrieval / Triage   │
│                                │
│  Input:  raw vehicle file      │
│  Output: layer1.candidate_context.json
│          layer1.retrieval_context.json
│                                │
│  Code:   triage.py             │
│          ingest.py             │
│          segments.py           │
│          perception_skills.py  │
│          (cleaning + binding)  │
└───────────┬────────────────────┘
            │ candidate_context + retrieval_context
            ▼
┌────────────────────────────────┐
│  Layer 2: Criterion Matching   │
│                                │
│  Input:  layer1 outputs        │
│          + cleaned timeseries  │
│  Output: layer2.criterion_cards.json
│                                │
│  Code:   perception_skills.py  │
│          (feature extraction)  │
│          model.py              │
│          computation_agent.py  │
│          features.py           │
└───────────┬────────────────────┘
            │ criterion_cards (NO raw timeseries)
            ▼
┌────────────────────────────────┐
│  Layer 3: Aggregation / Audit  │
│                                │
│  Input:  layer2.criterion_cards│
│          layer1.retrieval_context
│  Output: layer3.audit_decision.json
│          final report (.md)    │
│                                │
│  Code:   audit_agent.py       │
│          reporting.py          │
│          evidence.py           │
└────────────────────────────────┘
```

**Strict boundary rule**: Each layer's output is a self-contained JSON artifact. Downstream layers consume upstream artifacts, never upstream internals.

---

## 4. Mapping to Current Codebase

| Current code | Layer | Role in 3-layer architecture |
|-------------|-------|------------------------------|
| `triage.py` | L1 | Quality gate, segment count, failure diagnosis |
| `ingest.py` | L1 | Raw data loading and validation |
| `segments.py` | L1 | Charging segment detection |
| `perception_skills.run_timeseries_cleaning_skill()` | L1 | Time-series cleaning (3-sigma) |
| `perception_skills.run_environment_compensation_skill()` | L1 | Protocol binding, temperature/C-rate compensation |
| `perception_skills.run_feature_extraction_skill()` | L2 | Feature extraction (21→11) |
| `model.py` | L2 | SOH estimation (RF/GB/SVR/GPR/etc.) |
| `computation_agent._decompose_uncertainty()` | L2 | Aleatoric/epistemic decomposition |
| `computation_agent._derive_physical_attribution()` | L2 | Feature attribution → criterion evidence |
| `computation_agent._build_evidence_package()` | L2 | Evidence package → criterion cards |
| `audit_agent.py` (deterministic claims) | L3 | Claim trace generation |
| `audit_agent.py` (LLM summary) | L3 | Non-auditable narrative |
| `reporting.py` | L3 | Markdown rendering |
| `evidence.py` | L3 | Evidence hash, claim trace assembly |
| `pipeline.py` | All | Orchestration entry point |
| `agent_chain.py` | All | Agent 1→2→3 dispatch → Layer 1→2→3 dispatch |

---

## 5. Validation Rules

The following rules must hold for any compliant implementation:

### 5.1 Audit Unit Integrity
- Vehicle-level audit remains the **only** final decision unit.
- No batch-level or fleet-level conclusions are produced as final audit outputs.

### 5.2 Evidence Provenance
- Same-vehicle history and cross-vehicle references are **explicit inputs** to Layer 1, never hidden side channels.
- Every Layer 2 criterion card must declare its `evidence_refs` pointing to specific Layer 1 outputs or Layer 2 computations.

### 5.3 Claim Traceability
- Every final report claim (Layer 3) must be traceable to **one or more criterion cards** from Layer 2.
- No Layer 3 claim may reference raw timeseries data directly.

### 5.4 Criterion-First Ordering
- Criterion cards (Layer 2) must be **fully generated before** any free-form narrative.
- The LLM summary in Layer 3 is constrained to summarize criterion cards, not to generate independent conclusions.

### 5.5 Refusal / Out-of-Scope Behavior
- When Layer 1 retrieval or Layer 2 criterion evidence is insufficient, the system must produce a structured refusal — not a degraded-confidence report.
- `out_of_scope` must be explicitly declared on any criterion where evidence is absent or the operating conditions fall outside protocol bounds.

### 5.6 Scoring Protocol
- Audit scoring (`hallucination_rate`, `evidence_traceability`, `meta_cognitive_coverage`) is computed from **criterion-linked claim traces only**, not from unscoped prose.
- The LLM-generated readable summary is excluded from auditable metrics.

---

## 6. Future Implementation Notes

### 6.1 Historical Window Retrieval (Layer 1)
Currently not implemented. Future work should:
- Index prior segments per vehicle by timestamp.
- Retrieve the N most recent protocol-matched segments.
- Pass them as `layer1.retrieval_context.historical_windows[]`.

### 6.2 Cross-Vehicle Reference Cohort (Layer 1)
Currently not implemented. Future work should:
- Match the target vehicle's profile (battery type, age, mileage band) to fleet cohort.
- Provide population-mean SOH and variance as reference.
- Pass as `layer1.retrieval_context.reference_cohort{}`.

### 6.3 Mechanistic Prior Enhancement (Layer 2)
Currently uses fleet-level fade-rate prior and V*I energy integration. Future work should:
- Add equivalent-circuit-model (ECM) based R_int estimation.
- Add capacity-vs-cycles degradation curves from published cell data.
- Expose these as auditable `mechanistic_prior` fields in criterion cards.

### 6.4 Criterion Card UI (Layer 3)
Future work should render criterion cards as an interactive dashboard:
- Pass/Fail/Out-of-Scope visual indicators per criterion.
- Click-through from claim to criterion card to raw evidence.
- Exportable as structured JSON for downstream audit systems.
