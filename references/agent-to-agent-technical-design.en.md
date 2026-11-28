# SABER Retired-Battery Audit System Technical Design

## 1. Purpose

This document defines an `Agent-to-Agent (A2A)` audit system for **retired-battery screening and intelligent audit under fragmented evidence**. The system is not designed as a monolithic model that takes raw telemetry and directly outputs a SOH number or a simple health class. Instead, it decomposes the audit workflow into three specialized agents:

1. `Perception Agent`
2. `Computation Agent`
3. `Audit Decision Agent`

The output of agent `N` is the only formal input of agent `N+1`. The goal is to transform raw EV telemetry into:

- standardized and comparable SOH estimates
- structured evidence packages consumable by downstream processes
- evidence-traceable, action-oriented five-tier sorting decision cards (`high-confidence reuse` / `conditional reuse` / `further test` / `recycle` / `audit failed`)

## 2. Problem Statement

Current retired-battery evaluation workflows break at three distinct layers.

- `RQ1`: BMS-reported SOH is typically a single-dimensional point estimate without protocol binding or uncertainty quantification, making cross-vehicle comparison weak and rapid retired-battery screening risky.
- `RQ2`: Existing diagnostic models may produce residuals, risk indicators, and mechanism-related features, but these outputs usually remain opaque and are not exposed through a structured evidence interface with standard fields, decomposed uncertainty, and data-quality indicators that support actionable sorting decisions.
- `RQ3`: Existing methods rarely produce audit-ready outputs with provenance, confidence labeling, explicit applicability boundaries, conservative refusal behavior, and follow-up actions; unconstrained LLM generation further introduces fabricated reasoning and hallucination risk.

In a second-life screening context, the system must be not only accurate, but also comparable, auditable, action-oriented, and operationally defensible.

## 3. Design Principles

The system follows the principles below.

- `Serial specialization`: each agent solves one research limitation and performs one transformation step.
- `Contract-first exchange`: inter-agent communication uses schema-bound JSON or Markdown rather than informal prompt text.
- `Evidence before narrative`: the reporting layer is not allowed to bypass the evidence layer.
- `Explicit capability boundaries`: insufficient evidence must trigger constrained downgrade or refusal rather than soft speculation.
- `Safety first`: safety gating precedes SOH, confidence, and reuse scoring; overheat, overcharge, thermal-runaway, overvoltage, and overcurrent indicators must intercept the battery before any reuse decision.
- `Algorithm pluggability`: the evidence schema remains stable even if the underlying SOH estimator changes.
- `Traceability by construction`: provenance, applicability boundaries, and meta-cognitive declarations are part of the artifact design.
- `Action after judgment`: the audit layer should terminate in routing and next-step recommendations rather than explanation-only prose.

The key constraint is therefore embedded in the dataflow itself, not merely in prompts. The Perception Agent solves incomparability, the Computation Agent solves opacity, and the Audit Decision Agent solves auditable sorting.

## 4. Reference Alignment

## 4.1 Liu-Style Open EV Setting

The experimental setting is aligned with a Lu-style open EV field-data scenario characterized by:

- large-scale historical charging and driving telemetry
- strong cross-vehicle and cross-condition heterogeneity
- partial charging segments instead of laboratory full-cycle tests
- downstream disclosure and audit consumption rather than prediction-only benchmarking

Two related public references should be distinguished.

- The GitHub repository you provided, `BatICM/battery-charging-data-of-on-road-electric-vehicles`, exposes a public charging dataset for `20` commercial EVs over roughly `29` months.
- The later Lu et al. 2025 Nature Communications paper describes a larger-scale open field-data setting with `300` EVs monitored over `3` years.

Accordingly, this design uses two levels of alignment:

- a Liu-scale target setting for the research narrative and experimental scope
- the public GitHub repository as a reproducible open benchmark for prototyping

Your working assumption of `300 vehicles` and `~72 GB` can therefore be treated as the target deployment-scale configuration of the project.

## 4.2 BioClaw as an Architectural Reference

BioClaw is not a battery-health system, but it offers a useful architectural pattern:

- separation between orchestrator and execution environment
- skill-oriented task decomposition
- structured artifacts exchanged across stages
- domain tools encapsulated behind agent interfaces

BatteryClaw should borrow BioClaw's system organization, not its biomedical logic. In practical terms, this means preserving:

- agent-specific skill packs
- explicit stage artifacts
- a traceable serial execution chain

while replacing the bioinformatics toolbox with battery-domain sensing, computation, and audit skills.

## 5. Scope

## 5.1 In Scope

- `RQ1` to `RQ3` as the main experimental chain
- explicit input/output contracts for each stage
- standardized SOH, evidence package, and audit report artifacts
- unconstrained vs constrained reporting comparison

## 5.2 Out of Scope for v1

- blockchain anchoring and marketplace-scale trust infrastructure
- real-time edge-cloud production deployment
- full legal and compliance workflow integration

`RQ4` is better treated as a cross-cutting evaluation layer, and `RQ5` as a future trust extension.

## 6. High-Level Architecture

```mermaid
flowchart LR
    A["Lu-style EV raw telemetry<br/>charging and driving data"] --> T["Data Triage Gate<br/>format and segment validation"]
    T --> P["Perception Agent<br/>RQ1: comparable, multi-dimensional, uncertainty-aware SOH"]
    P --> S["standardized_soh.json"]
    S --> C["Computation Agent<br/>RQ2: structured evidence package"]
    C --> E["evidence_package.json"]
    E --> D["Audit Decision Agent<br/>RQ3: qualification + risk-to-action audit"]
    D --> R["audit_report.md / audit_metrics.json"]
```

The `Data Triage Gate` is an engineering guardrail rather than a research layer. Its function is to reject malformed inputs or non-disclosure-grade charging segments before the main chain begins.

## 7. Runtime Architecture

The recommended implementation contains five planes.

## 7.1 Orchestration Plane

- accepts single-vehicle or fleet-level tasks
- resolves the active model family and reporting template
- invokes the three agents in sequence
- manages artifact directories and run state

## 7.2 Skill Plane

Each agent may call only its own specialized skills.

- `Perception Agent skills`: protocol binding, feature extraction, SOH estimation, uncertainty estimation
- `Computation Agent skills`: evidence packaging, uncertainty decomposition, attribution translation, data-quality scoring
- `Audit Agent skills`: claim tracing, constrained report generation, meta-cognitive declaration, hallucination comparison

## 7.3 Artifact Plane

Each stage must persist immutable artifacts. A recommended layout is:

```text
artifacts/<vehicle_id>/<segment_id>/
  perception.standardized_soh.json
  computation.evidence_package.json
  audit.constrained_report.md
  audit.unconstrained_report.md
  audit.metrics.json
```

## 7.4 Schema Plane

The system is coupled by four explicit contracts:

- input data contract
- standardized SOH contract
- evidence package contract
- audit report contract

## 7.5 Evaluation Plane

The evaluation layer is responsible for:

- predictive accuracy metrics
- schema completeness
- attribution quality
- audit traceability
- hallucination and meta-cognition metrics

## 8. Input Data Contract

The minimum Lu-style input contract should include:

- `terminaltime`
- `soc`
- `speed`
- `totalodometer`
- `chargestatus`
- `totalvoltage`
- `totalcurrent`
- `minvoltagebattery`
- `maxvoltagebattery`
- `mintemperaturevalue`
- `maxtemperaturevalue`
- `batteryvoltage`
- `probetemperatures`

Here:

- `batteryvoltage` is the per-cell voltage sequence
- `probetemperatures` is the temperature-probe sequence

Optional exogenous context such as weather, battery type, and geolocation may be attached when available.

## 8.1 Segment Eligibility

A charging segment should satisfy the following minimum conditions to enter the disclosure-grade path:

- identifiable charging interval
- positive charging current
- near-full-charge termination
- fixed voltage-window coverage
- parseable cell-voltage and probe-temperature sequences

Protocol binding must explicitly record:

- temperature band
- SOC window
- charging power band
- segment identifier
- data-quality flags

## 9. Agent Specifications

## 9.1 Perception Agent

### Objective

The Perception Agent answers `RQ1`. Its job is to convert protocol-free, single-dimensional, uncertainty-free BMS-style health signals into protocol-bound, multi-dimensional, uncertainty-aware standardized SOH.

### Input

- raw Lu-style telemetry for one vehicle
- optional model checkpoint
- optional OCV lookup or calibration asset

### Core Functions

1. charging-segment detection and validity checking
2. protocol binding
3. multi-modal feature extraction
4. capacity SOH estimation
5. energy SOH estimation
6. uncertainty quantification

### Output Contract

The Perception Agent outputs `standardized_soh.json`.

```json
{
  "vehicle_id": "ev-001",
  "segment_id": "segment-1024-1188",
  "protocol_id": "liu-bound-window-v1",
  "capacity_soh": 0.82,
  "energy_soh": 0.78,
  "predictive_mean": 0.82,
  "confidence_interval": [0.80, 0.84],
  "protocol_context": {
    "temperature_band_c": [18.0, 26.0],
    "soc_window": [0.31, 0.92],
    "power_band_kw": 21.4
  },
  "quality_flags": []
}
```

### Why This Matters

This layer removes three deficiencies at once:

- `protocol binding`: the SOH value is no longer detached from measurement conditions
- `multi-dimensionality`: both capacity SOH and energy SOH are reported
- `uncertainty quantification`: the result is no longer a bare point estimate

### Failure Behavior

If the input segment does not satisfy the minimum protocol requirements, the agent must emit:

- `status = insufficient_evidence`
- null-valued core SOH fields
- explicit insufficiency reasons
- a refusal-ready payload for downstream agents

## 9.2 Computation Agent

### Objective

The Computation Agent answers `RQ2`. Its role is to transform numerical SOH outputs into a structured evidence package that can be stably consumed, validated, and reused by downstream audit logic.

### Input

- `standardized_soh.json`
- feature summaries or model diagnostics
- segment-level metadata

### Core Functions

1. schema normalization
2. uncertainty decomposition
3. data-quality scoring
4. physically grounded attribution translation
5. evidence package assembly

### Output Contract

The Computation Agent outputs `evidence_package.json`.

```json
{
  "schema_version": "batteryclaw-evidence-v1",
  "algorithm_family": "gpr",
  "capacity_soh": 0.82,
  "energy_soh": 0.78,
  "aleatoric_uncertainty": 0.03,
  "epistemic_uncertainty": 0.04,
  "data_quality_score": 0.91,
  "input_segment_metadata": {
    "vehicle_id": "ev-001",
    "segment_id": "segment-1024-1188",
    "protocol_id": "liu-bound-window-v1"
  },
  "physical_attribution": [
    "High-rate charging stress is present and may accelerate degradation.",
    "Elevated probe temperature suggests additional thermal burden."
  ],
  "quality_flags": []
}
```

### Mandatory Fields

Every evidence package must include:

- `capacity_soh`
- `energy_soh`
- `aleatoric_uncertainty`
- `epistemic_uncertainty`
- `data_quality_score`
- `input_segment_metadata`
- `physical_attribution`
- `quality_flags`
- `algorithm_family`
- `schema_version`

### Why This Matters

This layer solves the downstream-consumption problem. The Audit Agent should not need to know whether the underlying estimator is `GPR`, `Random Forest`, or `LSTM`. As long as the schema is stable, the upper layer remains stable.

## 9.3 Audit Decision Agent

### Objective

The Audit Decision Agent answers `RQ3`. It converts schema-bound evidence into a qualification-centered, action-oriented report while suppressing unsupported reasoning and enforcing provenance, confidence labels, explicit out-of-scope declarations, and deterministic routing outputs.

### Input

- `evidence_package.json`
- chain-level metadata
- report template and claim-trace schema

### Core Functions

1. constrained qualification report generation
2. claim-to-evidence binding
3. meta-cognitive declaration
4. refusal under insufficient evidence
5. constrained vs unconstrained comparison
6. deterministic qualification and next-step routing

### Output Artifacts

- `audit.constrained_report.md`
- `audit.unconstrained_report.md`
- `audit.metrics.json`

### Report Constraints

Every qualification report should include:

- a conclusion sentence
- at least one evidence reference
- a confidence label
- an applicability-boundary statement when relevant
- an explicit `out_of_scope` declaration when evidence is insufficient
- a deterministic routing output or further-testing action

### Example Claim Trace

```json
{
  "claim_id": "soh-estimate",
  "text": "Capacity SOH is estimated at 0.82 with guarded confidence.",
  "evidence_refs": [
    "capacity_soh",
    "aleatoric_uncertainty",
    "epistemic_uncertainty",
    "data_quality_score"
  ],
  "confidence_label": "guarded"
}
```

### Why This Matters

In the production path, the Audit Agent must not read raw time-series data directly. It is only allowed to consume structured evidence. This prevents the reporting layer from drifting away from the evidence layer, and it keeps qualification decisions tied to auditable evidence rather than free-form narrative.

## 10. Research Question Mapping

| Research Question | Core limitation | Responsible agent | Primary output | Validation target |
| --- | --- | --- | --- | --- |
| `RQ1` | protocol-free, single-dimensional, uncertainty-free SOH | Perception Agent | `standardized_soh.json` | comparable, complete, trustworthy SOH |
| `RQ2` | opaque outputs that downstream audit workflows cannot consume | Computation Agent | `evidence_package.json` | complete, explainable, auditable evidence |
| `RQ3` | no qualification-ready reports and hallucination-prone unconstrained generation | Audit Decision Agent | constrained qualification report | traceable, action-oriented, conservatively governed reporting |

## 11. Experimental Design

## 11.1 RQ1: Perception-Layer Experiments

### Experiment RQ1-A: Protocol Binding

#### Goal

Test whether protocol binding reduces SOH instability across heterogeneous charging conditions.

#### Design

- select the same vehicles across multiple charging segments
- vary temperature, SOC window, and charging power
- estimate SOH before and after protocol binding

#### Independent Variable

- `unbound SOH`
- `protocol-bound SOH`

#### Dependent Metrics

- within-vehicle SOH variance
- standard-deviation reduction
- `Protocol Binding Rate`
- `MAPE / RMSE / Max AE` when labels are available

#### Expected Result

Protocol-bound SOH should show materially lower within-vehicle fluctuation than unbound SOH.

### Experiment RQ1-B: Multi-Dimensional SOH Representation

#### Goal

Test whether a single capacity-based metric hides cases that become visible once energy SOH is introduced.

#### Design

- compute both `capacity SOH` and `energy SOH` for all valid vehicles
- define a `capacity-energy separation` indicator
- count vehicles whose capacity SOH appears acceptable while energy SOH already indicates degradation

#### Suggested Rule

An initial hidden-risk threshold can be defined as:

- `capacity_soh - energy_soh >= 0.03`

and later tested through sensitivity analysis.

#### Dependent Metrics

- `Health Dimension Coverage`
- hidden-risk vehicle ratio
- distribution of capacity-energy gaps

#### Expected Result

The fleet should contain non-trivial cases where capacity SOH looks acceptable but energy SOH indicates operational degradation risk.

### Experiment RQ1-C: Uncertainty Quantification

#### Goal

Show that two vehicles with the same predictive mean can still carry very different information value because their confidence intervals differ.

#### Design

- use `GPR` as the primary uncertainty-aware baseline
- output predictive mean and confidence interval for each estimate
- compare vehicles with the same mean but different interval widths

#### Example

- Vehicle A: `82%`, interval `[80%, 84%]`
- Vehicle B: `82%`, interval `[72%, 92%]`

#### Dependent Metrics

- average interval width
- calibration quality
- uncertainty-stratified error

#### Expected Result

Interval-aware outputs should separate well-supported estimates from weakly supported ones.

## 11.2 RQ2: Computation-Layer Experiments

### Experiment RQ2-A: Field Completeness Validation

#### Goal

Test whether the evidence package consistently exposes a stable set of standard fields for downstream consumption.

#### Design

- generate evidence packages for all valid vehicle segments
- compute the fill rate of each mandatory field
- compute the complete-package rate across the whole schema

#### Dependent Metrics

- `Evidence Field Completeness`
- mandatory-field fill rate
- package validity rate

#### Expected Result

For valid inputs, the standard evidence schema should have near-complete population; for invalid inputs, explicit downgrade behavior should occur instead of silent omission.

### Experiment RQ2-B: Attribution Interpretability

#### Goal

Test whether model-level importance signals can be translated into physically meaningful human-readable evidence.

#### Design

- derive feature importance from `Random Forest`
- translate those signals into human-readable physical attributions through an attribution skill
- ask domain experts to review `20-30` attribution statements

#### Suggested Review Rubric

- physically plausible
- weakly supported but acceptable
- implausible or misleading

Inter-rater agreement should also be recorded.

#### Dependent Metrics

- `Attribution Interpretability`
- expert acceptance rate
- inter-rater agreement

#### Expected Result

Most attribution statements should be judged physically plausible or at least acceptable.

### Experiment RQ2-C: Algorithm Pluggability

#### Goal

Test whether the upper audit chain remains stable when the underlying SOH estimator changes.

#### Design

- generate evidence packages using `GPR`, `Random Forest`, and `LSTM`
- force all three paths to emit the same schema
- feed all three evidence streams into the same Audit Agent

#### Dependent Metrics

- evidence schema compliance rate
- audit-agent ingestion success rate
- report generation success rate
- downstream metric stability

#### Expected Result

As long as the schema remains fixed, the upper audit layer should consume all three algorithm families without interface changes.

## 11.3 RQ3: Audit-Layer Experiments

### Experiment RQ3-A: Unconstrained LLM vs Constrained LLM

#### Goal

Quantify the advantage of schema-constrained report generation over free-form LLM generation in audit settings.

#### Design

The same case set is evaluated through two paths.

- `Path A`: raw data or weakly structured inputs are directly given to the LLM for free-form report generation
- `Path B`: only the structured evidence package is given to the LLM, with strict requirements to cite fields, label confidence, and declare out-of-scope conditions

#### Annotation Unit

The recommended scoring unit is the `atomic claim sentence`.

#### Dependent Metrics

- `Hallucination Rate`
- `Evidence Traceability`
- `Meta-cognitive Declaration Coverage`

#### Metric Definitions

- `Hallucination Rate`: proportion of report claims unsupported by any evidence field
- `Evidence Traceability`: proportion of report claims linked to a valid schema field
- `Meta-cognitive Declaration Coverage`: proportion of uncertain or unsupported claims explicitly labeled as inferential, low-confidence, or out-of-scope

#### Expected Result

The constrained path should materially reduce hallucination and increase both traceability and meta-cognitive coverage.

## 12. Baselines

The baseline hierarchy should follow the slide-defined structure.

| Level | Model |
| --- | --- |
| SOTA | 3-Modality ResNet |
| ML Baseline | SVR |
| ML Baseline | Random Forest |
| ML Baseline | GPR |
| DL Baseline | CNN |
| DL Baseline | RNN |
| DL Baseline | LSTM |

### Baseline Roles

- `3-Modality ResNet`: strong reference aligned with the Liu multi-modal setting
- `SVR / RF / GPR`: classical machine-learning baselines
- `CNN / RNN / LSTM`: deep-learning structure ablations

## 13. Evaluation Metrics

The core metrics should remain aligned with the slide definitions.

| Metric | Description | RQ |
| --- | --- | --- |
| MAPE | relative prediction accuracy | RQ1 |
| RMSE | sensitive to large errors; reflects estimation stability | RQ1 |
| Max AE | worst-case single prediction; defines a safety boundary | RQ1 |
| Protocol Binding Rate | proportion of SOH estimates with fully recorded measurement conditions | RQ1 |
| Health Dimension Coverage | whether both capacity SOH and energy SOH are reported | RQ1 |
| Evidence Field Completeness | fill rate of standardized fields in the evidence package | RQ2 |
| Attribution Interpretability | whether each SOH estimate can be traced back to physically meaningful feature signals | RQ2 |
| Hallucination Rate | proportion of LLM-generated claims unsupported by the evidence package | RQ3 |
| Evidence Traceability | whether each report conclusion links back to a specific data field | RQ3 |
| Meta-cognitive Declaration Coverage | whether the report labels conclusions as confident, inferential, or out-of-scope | RQ3 |

## 14. Cross-Cutting Evaluation and Future Extensions

## 14.1 RQ4 as a Cross-Layer Evaluation Framework

Although `RQ4` is not part of the main three-agent production chain, it should evaluate whether the system can measure:

- repeatability
- calibration quality
- reliability-boundary recognition

This is better implemented as a cross-agent evaluator than as a separate production agent.

## 14.2 RQ5 as a Trust Extension

`RQ5` can extend the pipeline into a tamper-evident architecture in v2 by:

- hashing every upstream artifact
- preserving parent-child artifact lineage
- optionally anchoring hashes to a tamper-evident ledger

Even if blockchain is not implemented in v1, the schema should still reserve:

- `source hash`
- `evidence hash`
- `report hash`

## 15. Recommended Implementation Constraints

To preserve the research logic, the runtime should enforce the following constraints:

- Only the `Perception Agent` may read raw telemetry in the production chain.
- The `Audit Agent` must consume structured evidence rather than raw time-series files.
- Downstream stages may append metadata but must not silently rewrite upstream factual fields.
- Invalid inputs must trigger explicit downgrade or refusal states rather than implicit fallback prose.
- All stage outputs must be persisted as first-class artifacts for later review and re-audit.

## 16. Expected Contributions

The system should now be framed around three linked contributions.

- `Contribution 1`: an agent-based audit framework for retired-battery rapid screening and intelligent audit, in which the audit stage consumes structured evidence rather than raw telemetry.
- `Contribution 2`: a `result + evidence + risk + responsibility boundary` audit layer that upgrades the output from SOH-only prediction or simple classification to actionable five-tier decision cards (`high-confidence reuse` / `conditional reuse` / `further test` / `recycle` / `audit failed`), missing-evidence disclosure, and required follow-up actions.
- `Contribution 3`: a transferable audit framework that reuses the same evidence interface and audit core across battery domains, while degrading conservatively through admissibility screening and conditional process credibility under distribution shift; workflow-level economic implications are discussed as a downstream systems implication.

## 17. Summary

The novelty of this design is not simply attaching an LLM to a battery diagnostic model. The novelty lies in turning retired-battery sorting into a reusable audit workflow with explicit handoff contracts, deterministic routing logic, and shift-aware governance:

- the `Perception Agent` standardizes what is measured
- the `Computation Agent` standardizes what counts as evidence
- the `Audit Decision Agent` standardizes what can ultimately be claimed and what action should follow
- the admissibility and conditional-credibility layers prevent distribution-shifted or incomplete evidence from being misrepresented as trustworthy audit output

The system should therefore be understood as a `transferable SABER retired-battery audit framework`, not as a single SOH model with a reporting wrapper.

## 18. References

- BatICM public charging dataset repository: <https://github.com/BatICM/battery-charging-data-of-on-road-electric-vehicles>
- Lu et al. 2025 Nature Communications paper: <https://www.nature.com/articles/s41467-025-56485-7>
- BioClaw repository: <https://github.com/Runchuan-BU/BioClaw>
