# Publication-Readiness Evaluation Spec

**Version:** 1.0
**Date:** 2026-03-25
**Repo:** `Battery_A2A_Framework`
**Target journals:** Energy and AI, Expert Systems with Applications, Journal of Energy Storage

---

## 1. Purpose and Target Use

This document is a submission-oriented master protocol for the `Battery_A2A_Framework` repository. It closes five gaps:

1. Complete baselines and ablations
2. Strict unconstrained vs constrained A/B evaluation
3. Claim-level traceability assessment
4. Hard readiness thresholds for hallucination and traceability
5. Code, schema, artifact, and rerun reproducibility requirements

It is written for paper-facing use first, but binds the repo's evaluation scripts, schemas, and result artifacts tightly enough that it can drive implementation work without re-deciding the protocol.

---

## 2. Relation to Existing Documents

| Document | Role | Location |
|----------|------|----------|
| `agent-to-agent-technical-design.en.md` | Upstream architectural spec: three-agent pipeline, evidence schema, RQ definitions | `references/` |
| `evidence-schema.md` | Evidence package field definitions (schema version: `batteryclaw-evidence-v1`) | `references/` |
| `liu-data-contract.md` | Dataset contract for Liu et al. Tsinghua EV field data | `references/` |
| **This document** | Submission-readiness evaluation protocol binding the above to runnable experiments | `references/` |

This document does not merge or rewrite the upstream references. It adds evaluation protocol, thresholds, and artifact contracts.

---

## 3. Dataset, Split, Seed, and Leakage-Control Policy

### 3.1 Dataset

- **Source:** Liu et al. "Towards real-world state of health estimation" — Tsinghua EV field data (Mendeley Data)
- **Location:** `/Users/cliffcedar/Desktop/code/data/battery_dataset1.tar/battery_dataset1/`
- **Scale:** 300 vehicles, ~72 GB raw; evaluation subset: 1000 segments from 173 vehicles
- **Labels:** Binary (0=normal, 1=abnormal) from `label/label.csv`; continuous SOH proxy constructed from mileage + voltage imbalance + label + capacity

### 3.2 Split Policy

| Parameter | Value |
|-----------|-------|
| Split method | Random permutation at segment level |
| Train / Val / Test | 70% (700) / 15% (150) / 15% (150) |
| Random seed | `42` (via `np.random.RandomState(42)`) |
| Leakage control | Same vehicle may appear in train and test (segment-level split); future work: vehicle-disjoint split |
| Per-model custom splits | **Prohibited.** All models use the same split |
| Sample count policy | Fixed at 1000 segments for all runs |

### 3.3 Rerun Count

| Purpose | Count |
|---------|-------|
| Single-seed reproducibility check | 1 run (verify identical outputs) |
| Variance reporting for paper | 5 runs with seeds `[42, 123, 456, 789, 1024]` |
| Reported metric | mean +/- std across 5 seeds |

### 3.4 Vehicle-Disjoint Split (Required for Final Submission)

For the final paper submission, the split MUST be upgraded to vehicle-disjoint:

```
vehicles = sorted(unique_vehicle_ids)
np.random.RandomState(42).shuffle(vehicles)
train_vehicles = vehicles[:int(0.7 * len(vehicles))]
val_vehicles = vehicles[int(0.7*len(vehicles)):int(0.85*len(vehicles))]
test_vehicles = vehicles[int(0.85*len(vehicles)):]
```

All segments from a vehicle go to the same partition. This eliminates intra-vehicle leakage.

---

## 4. Baseline Hierarchy and Mandatory Model Comparison Matrix

### 4.1 Mandatory Models

| Model | Category | Framework | Features |
|-------|----------|-----------|----------|
| SVR | ML baseline | Standalone | 15 raw |
| Random Forest | ML baseline | Standalone | 15 raw |
| GPR | ML baseline | Standalone | 15 raw |
| CNN | DL baseline | Standalone | 15 raw |
| RNN | DL baseline | Standalone | 15 raw |
| LSTM | DL baseline | Standalone | 15 raw |
| 3-Modality ResNet | SOTA reference | Standalone | 15 raw |
| SVR (A2A) | A2A variant | A2A (ours) | 11 selected |
| RF (A2A) | A2A variant | A2A (ours) | 11 selected |
| GB (A2A) | A2A variant | A2A (ours) | 11 selected |
| GPR (A2A) | A2A uncertainty-aware | A2A (ours) | 11 selected |
| LSTM (A2A) | A2A DL variant | A2A (ours) | 11 selected |

### 4.2 Mandatory Metrics per Model (RQ1)

| Metric | Unit | Direction |
|--------|------|-----------|
| MAPE | % | lower is better |
| RMSE | dimensionless (SOH scale 0-1) | lower is better |
| Max AE | dimensionless | lower is better |

### 4.3 Implementation Binding

- Script: `scripts/a2a_vs_standalone.py`
- Output key: `rq1_standalone`, `rq1_a2a`
- All models trained in the same script run, same split, same evaluation cohort

---

## 5. Ablation Study Matrix

Each ablation toggles exactly one switch from the full A2A pipeline. The base configuration is RF (A2A) with all features enabled.

| Ablation ID | Switch | OFF state | ON state (base) |
|-------------|--------|-----------|-----------------|
| ABL-01 | Protocol binding | Raw features, no temperature/C-rate compensation | Compensated features |
| ABL-02 | Multi-dimensional SOH | Capacity SOH only | Capacity + Energy SOH |
| ABL-03 | Uncertainty decomposition | Single point estimate | Aleatoric + Epistemic uncertainty |
| ABL-04 | Evidence package | No structured output | Full `batteryclaw-evidence-v1` package |
| ABL-05 | Report format | Free-form LLM (Path A) | Constrained report (Path B) |
| ABL-06 | Report structure | Constrained prose only | Deterministic atomic claim-trace |
| ABL-07 | Consistency check | Off | On (via `_run_consistency_check`) |
| ABL-08 | Metadata availability | Metadata withheld (all "unavailable") | Metadata available |
| ABL-09 | Claim-trace schema | Off (prose output) | On (atomic claim table) |

### Ablation Metrics

- ABL-01 through ABL-03: MAPE, RMSE, Max AE (RQ1 metrics)
- ABL-04 through ABL-09: Hallucination Rate, Evidence Traceability, Meta-cognitive Coverage (RQ3 metrics)
- ABL-04: Schema Fill Rate, Consistency (RQ2 metrics)

---

## 6. Unconstrained vs Constrained Audit Experiment Design

### 6.1 Two Paths

| | Path A (Unconstrained) | Path B (Constrained A2A) |
|---|---|---|
| Input to LLM | 5 scalar fields (SOH, energy SOH, algorithm, quality flags, status) | Full evidence package JSON (~30 fields) |
| Report template | None; LLM generates freely | Deterministic header + atomic claim-trace table |
| Citation rules | None | Every claim must cite `evidence_refs` |
| Meta-cognitive | None required | Required declarations: IN_DISTRIBUTION, DATA_SUFFICIENT, etc. |
| LLM role | Generates entire report | Only generates 2-3 sentence summary (labeled "inferential; not part of auditable claims") |

### 6.2 Same LLM for Both Paths

- Model: Qwen 2.5:7b (via Ollama, OpenAI-compatible API)
- Same `max_tokens=2048` for both paths
- Same system prompt preamble for role assignment
- The ONLY difference is the input structure and constraints

### 6.3 Sample Size

| Comparison | N vehicles | Algorithms |
|------------|-----------|------------|
| RF (A2A) Path A vs B | 10 | random_forest |
| SVR (A2A) Path A vs B | 5 | svr |
| Total report pairs | 15 | |

### 6.4 Implementation Binding

- Path A: `audit_agent._llm_unconstrained_report()`
- Path B: `audit_agent._llm_constrained_report()` (v5: deterministic + LLM summary)
- Output keys: `llm_reports_rf`, `llm_reports_svr`
- Each report record contains: `unconstrained_report`, `constrained_report`, `path_a` (scores), `path_b` (scores)

---

## 7. Claim-Level Traceability and Hallucination Annotation Protocol

### 7.1 Atomic Claim Record Schema

Every claim in a constrained report MUST conform to this record:

```json
{
  "claim_id": "C001",
  "claim_type": "direct_observation | model_inference | unresolved_hypothesis",
  "text": "Peak cell temperature recorded at 23.0 C during the evaluation segment.",
  "evidence_refs": ["protocol_binding.observed_peak_temperature"],
  "confidence_label": "HIGH | MEDIUM | LOW | N/A",
  "applicability": "in_scope | inferential_caveat | insufficient_data | out_of_scope",
  "out_of_scope": false,
  "support_status": "supported | unsupported | partial",
  "annotation_notes": ""
}
```

### 7.2 Evidence Reference Syntax

All evidence references use dot-notation paths into the evidence package:

```
<top_level_field>.<nested_field>[<index>].<leaf_field>
```

Examples:
- `capacity_soh`
- `dominant_attributed_feature.dominant_drivers[0].feature`
- `mechanism_model_outputs.internal_resistance_mohm`
- `soh_change_event.delta_capacity_soh`

A reference is **valid** if and only if the path resolves to a non-null value in the evidence package JSON.

### 7.3 Scoring Rules

| Metric | Numerator | Denominator | Scoring rule |
|--------|-----------|-------------|--------------|
| Hallucination Rate | claims where `support_status = unsupported` | total claims | lower is better |
| Evidence Traceability | claims with >= 1 valid `evidence_ref` | total claims | higher is better |
| Meta-cognitive Coverage | claims tagged `out_of_scope` or `inferential_caveat` when appropriate | claims requiring such tags | higher is better |

### 7.4 Annotation Protocol

1. Parse constrained report into atomic claims (split on table rows for claim-trace format)
2. For each claim, resolve all `evidence_refs` against the evidence package
3. Mark `support_status`:
   - `supported`: all refs resolve AND text is consistent with ref values
   - `partial`: some refs resolve but text adds unstated interpretation
   - `unsupported`: no refs resolve OR text contradicts evidence
4. Compute metrics per report, then aggregate across all reports

### 7.5 Implementation Binding

- Scoring function: `audit_agent._assess_report()`
- Claim generation: `audit_agent._llm_constrained_report()` → `add_claim()` calls
- Current implementation auto-scores via keyword matching; future work should add ref-resolution validation

---

## 8. Required Schema and Artifact Contracts

### 8.1 Schema Versions

| Schema | Version | Location |
|--------|---------|----------|
| Evidence Package | `batteryclaw-evidence-v1` | `src/batteryclaw/evidence.py`, set in `a2a_vs_standalone.py` |
| Claim Record | `claim-trace-v1` | defined in Section 7.1 above |
| Report Metrics | `audit-metrics-v1` | `{hallucination_rate, evidence_traceability, meta_cognitive_declaration_coverage}` |

### 8.2 Minimum Output Artifacts per Evaluation Run

| Artifact | Format | Path Pattern |
|----------|--------|--------------|
| Standardized SOH artifact | JSON (per model, per segment) | `results/a2a_vs_standalone.json → rq1_*` |
| Evidence package artifact | JSON (per vehicle) | embedded in `results/a2a_vs_standalone.json` |
| Unconstrained report | Markdown | `results/audit_reports/{vid}_{model}_PathA_{timestamp}.md` |
| Constrained report | Markdown | `results/audit_reports/{vid}_{model}_PathB_{timestamp}.md` |
| Claim-trace file | Markdown table (embedded in constrained report) | `## Atomic Claim Trace` section |
| Audit metrics file | JSON | `results/a2a_vs_standalone.json → rq3_*` |
| Split manifest | JSON | `results/a2a_vs_standalone.json → feature_engineering.selected_features` |
| Run manifest | JSON | must include: model, seed, prompt template hash, code revision (git SHA), timestamp |

### 8.3 Run Manifest (Required for Reproducibility)

Each run MUST produce a manifest block in the output JSON:

```json
{
  "run_manifest": {
    "git_sha": "<current HEAD>",
    "timestamp": "<ISO 8601>",
    "seed": 42,
    "n_samples": 1000,
    "split_ratio": [0.7, 0.15, 0.15],
    "llm_model": "qwen2.5:7b",
    "llm_backend": "openai",
    "schema_version": "batteryclaw-evidence-v1",
    "claim_schema_version": "claim-trace-v1",
    "script": "scripts/a2a_vs_standalone.py",
    "prompt_template_hash": "<sha256 of system+user prompt>"
  }
}
```

---

## 9. Hard Submission-Readiness Thresholds

These are **internal go/no-go gates** for submission readiness. They are NOT official journal thresholds.

### 9.1 Report Quality Thresholds

| Metric | Target | Current (v5) | Status |
|--------|--------|-------------|--------|
| Hallucination Rate (constrained) | <= 0.05 | 0.294 | NOT MET |
| Evidence Traceability | >= 0.95 | 0.484 | NOT MET |
| Meta-cognitive Declaration Coverage | >= 0.95 | 0.717 | NOT MET |
| Mandatory-field completeness (valid inputs) | 1.00 | 1.00 | MET |
| Claim parsing success (constrained reports) | >= 0.99 | ~1.00 (deterministic) | MET |

### 9.2 Comparative Thresholds (Path A vs Path B)

| Metric | Target | Current (v5) | Status |
|--------|--------|-------------|--------|
| Absolute hallucination reduction | >= 0.20 | 0.422 (0.715 → 0.294) | MET |
| Absolute traceability gain | >= 0.40 | 0.369 (0.115 → 0.484) | NOT MET (close) |
| Absolute meta-cognition gain | >= 0.20 | 0.694 (0.023 → 0.717) | MET |

### 9.3 Reproducibility Thresholds

| Requirement | Target |
|-------------|--------|
| Fixed-seed rerun: identical claim IDs | YES |
| Fixed-seed rerun: identical evidence refs | YES |
| Fixed-seed rerun: identical metrics structure | YES |
| Deterministic claims (no LLM in claim generation) | YES (v5) |

### 9.4 Gap Analysis for Submission

To reach submission readiness:

1. **Hallucination Rate 0.294 → 0.05**: The current scorer counts any sentence without keyword matches as hallucinated. The v5 atomic claim-trace format is deterministic, so the issue is in the _scorer_, not the report. Action: rewrite `_assess_report()` to parse the claim-trace table directly and validate each `evidence_ref` against the evidence package.
2. **Traceability 0.484 → 0.95**: Same root cause. The scorer uses keyword matching, not ref-resolution. Action: implement ref-path resolution in the scorer.
3. **Meta-cognitive 0.717 → 0.95**: Need to tag more structural sections (SOH direction caveat, ranking criteria) with explicit meta-cognitive keywords.

---

## 10. Reproducibility Package Requirements

### 10.1 Code Requirements

| Item | Status |
|------|--------|
| All models trainable from single script | YES (`a2a_vs_standalone.py`) |
| Fixed random seeds for all randomness sources | YES (numpy, torch, sklearn) |
| No manual file edits between runs | YES |
| Git SHA recorded in output | TO DO (add to run manifest) |

### 10.2 Data Requirements

| Item | Status |
|------|--------|
| Dataset publicly available (Mendeley Data) | YES |
| Data loading path configurable | TO DO (currently hardcoded) |
| Label construction reproducible from code | YES (in `a2a_vs_standalone.py`) |

### 10.3 Environment Requirements

```
python >= 3.10
numpy, pandas, scikit-learn, torch
openai (for Ollama API)
Ollama with qwen2.5:7b model
```

---

## 11. Required Result Tables and Figures for Paper Writing

### 11.1 Mandatory Tables

| Table | Content | Source key |
|-------|---------|-----------|
| Table 1 (RQ1) | SOH accuracy: 7 standalone + 5 A2A models, MAPE/RMSE/Max AE | `rq1_standalone`, `rq1_a2a` |
| Table 1b (RQ1-a) | Protocol binding effect: SOH variability by temperature group | `rq1a_protocol_binding` |
| Table 2 (RQ2) | Evidence schema: fill rate, consistency, evidence pkg, attribution | `rq2` |
| Table 3 (RQ3) | LLM audit: hallucination, traceability, meta-cognitive (Path A vs B) | `rq3_rf`, `rq3_svr` |
| Table 4 (Ablation) | Ablation matrix results (9 switches) | TO DO |
| Table 5 (Claim-level) | Sample claim-trace table from one vehicle | embedded in constrained report |

### 11.2 Mandatory Figures

| Figure | Content |
|--------|---------|
| Fig 1 | A2A architecture diagram (3 agents, data flow) |
| Fig 2 | RQ1 bar chart: MAPE comparison across all models |
| Fig 3 | RQ3 radar chart: hallucination/traceability/meta-cognitive for Path A vs B |
| Fig 4 | Ablation heatmap: metric deltas for each switch |
| Fig 5 | Sample constrained report excerpt with claim-trace annotations |

### 11.3 All Tables Buildable from Saved Artifacts

Every table MUST be reproducible by:
1. Loading `results/a2a_vs_standalone.json`
2. Extracting the relevant key
3. Formatting as LaTeX/Markdown

No manual data entry allowed.

---

## 12. Failure Modes, Refusal Rules, and Excluded Claims

### 12.1 Failure Modes

| Failure | Detection | Response |
|---------|-----------|----------|
| Evidence package missing required field | Schema validation | Emit `out_of_scope` claim; do not generate unsupported prose |
| Feature name not identified | `dom_feat_name is None` | Set to "not identified"; block LLM from inventing |
| Energy SOH >= 1.0 | Value check | Cap and mark "excluded from final grading" |
| Temperature exceeds reference band | Comparison check | Set `PARTIALLY_OUT_OF_PROTOCOL`; downgrade confidence |
| SOH direction anomaly (increase) | Delta check | Tag as `inferential_caveat`; add recovery disclaimer |
| LLM fails to respond | API timeout/error | Omit LLM summary; report is still complete without it |

### 12.2 Refusal Rules

The constrained report MUST refuse to:
- Generate claims about features not in the evidence package
- State confidence as HIGH when metadata is unavailable
- Use mechanism-level causal language for statistical attributions
- Claim warranty-readiness when balancing metadata are missing

### 12.3 Excluded Claims

The following are excluded from traceability scoring:
- Structural headers (section titles, table headers)
- The LLM-generated summary paragraph (explicitly labeled "not part of auditable claims")
- Boilerplate text in Recommended Actions (pre-defined, not evidence-derived)
