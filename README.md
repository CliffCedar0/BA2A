# Battery Agent-to-Agent Framework

An Agent-to-Agent (A2A) framework for EV battery State-of-Health (SOH) estimation and disclosure-ready audit reporting. Three specialized agents — Perception, Computation, and Audit Decision — form a sequential pipeline that transforms raw charging telemetry into traceable, claim-level audit reports.

## Key Results

| Metric | Path A (Unconstrained LLM) | Path B (A2A Ours) |
|--------|---------------------------|-------------------|
| Hallucination Rate ↓ | 0.763 | **0.000** |
| Evidence Traceability ↑ | 0.101 | **1.000** |
| Meta-cognitive Coverage ↑ | 0.025 | **1.000** |

SOH prediction: GB (A2A) achieves RMSE=0.0244, outperforming all 7 standalone baselines including the 3-Modality ResNet SOTA (RMSE=0.0311).

## Architecture

```
Liu EV Field Data (1000 segments, 173 vehicles)
        │
        ▼
┌─────────────────────┐
│  Perception Agent    │  RQ1: protocol binding, environment compensation,
│  (3 Skill Agents)    │       multi-dimensional SOH, uncertainty quantification
└─────────┬───────────┘
          │ Standardized Health Record
          ▼
┌─────────────────────┐
│  Computation Agent   │  RQ2: structured evidence package, counterfactual
│                      │       sensitivity attribution, mechanism-model outputs
└─────────┬───────────┘
          │ Evidence Package (batteryclaw-evidence-v1)
          ▼
┌─────────────────────┐
│  Audit Decision Agent│  RQ3: deterministic atomic claim-trace report,
│                      │       Path A vs Path B comparison
└─────────────────────┘
          │
          ▼
    Traceable Audit Report (15 claims, 7 fields each)
```

## Research Questions

- **RQ1**: How to transform incomparable BMS-reported SOH into protocol-bound, multi-dimensional, uncertainty-aware health representations?
- **RQ2**: How to convert opaque model outputs into structured, schema-validated evidence packages consumable by downstream audit processes?
- **RQ3**: How to produce disclosure-ready audit reports with evidence traceability and meta-cognitive declarations, avoiding LLM hallucination?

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
- TABLE 1: RQ1 — 12 models (7 standalone + 5 A2A), MAPE/RMSE/Max AE
- TABLE 1b: RQ1-a — Heterogeneous effect of protocol binding
- TABLE 2: RQ2 — Evidence schema fill rate and consistency
- TABLE 3: RQ3 — Hallucination/traceability/meta-cognitive (Path A vs B)
- TABLE 4: Ablation — Source of traceability=1.0
- 30 individual audit reports in `results/audit_reports/`

## Repository Layout

```
Battery_A2A_Framework/
├── src/batteryclaw/              # Core A2A agent source code
│   ├── perception_agent.py       #   Perception Agent (RQ1)
│   ├── perception_skills.py      #   Three Perception Skills
│   ├── computation_agent.py      #   Computation Agent (RQ2)
│   ├── audit_agent.py            #   Audit Decision Agent (RQ3, v7)
│   ├── model.py                  #   SOH models (RF, SVR, GPR, CNN, RNN, LSTM, ResNet)
│   ├── evidence.py               #   Evidence schema definition
│   └── ...
├── scripts/
│   ├── a2a_vs_standalone.py      #   Main evaluation script (one-click)
│   └── train_and_evaluate.py     #   Standalone baseline training
├── results/
│   ├── a2a_vs_standalone.json    #   All evaluation data (RQ1/2/3)
│   └── audit_reports/            #   30 individual .md reports
├── references/
│   ├── agent-to-agent-technical-design.en.md
│   ├── publication-readiness-evaluation-spec.en.md
│   ├── evidence-schema.md
│   └── liu-data-contract.md
└── tests/
```

## Audit Report Structure (v7)

Reports follow a human-friendly layered format:

1. **Vehicle and Scope** — identification, protocol, applicability
2. **SOH Summary** — capacity/energy SOH, grade, risk, confidence tiers
3. **Key Findings** — observations, caveats (⚠️), inferences, unresolved (❓)
4. **Recommended Actions** — actionable next steps
5. **Audit Confidence and Limitations** — meta-cognitive boundary declarations
6. **Readable Summary** — LLM-generated narrative (non-auditable)
7. **Detailed Claim Trace** — atomic claims with `claim_id`, `evidence_refs`, `confidence`, `applicability`, `out_of_scope`, `support_status`
8. **Appendices** — evidence links, mechanism-model details, historical window

## Models

| Category | Models |
|----------|--------|
| ML Baselines | SVR, Random Forest, GPR |
| DL Baselines | CNN, RNN, LSTM |
| SOTA Reference | 3-Modality ResNet |
| A2A (Ours) | SVR+A2A, RF+A2A, GB+A2A, GPR+A2A, LSTM+A2A |

## Dataset

- **Source**: Liu et al. "Towards real-world state of health estimation" — Tsinghua EV field data (Mendeley Data)
- **Scale**: 300 vehicles, ~72GB raw; evaluation subset: 1000 segments
- **Split**: 70/15/15 train/val/test, seed=42

## Publication Readiness

See `references/publication-readiness-evaluation-spec.en.md` for the full evaluation protocol, including:
- Hard submission-readiness thresholds (all 8/8 met)
- Ablation study matrix (9 switches)
- Claim-level annotation protocol
- Reproducibility requirements
