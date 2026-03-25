# BatteryA2A — Technical Design Document

**Standardised and Auditable Battery State-of-Health Assessment for Lifecycle Disclosure Using Structured Evidence Generation and Constrained Large Language Model Reporting**

---

**Document Version:** 0.1.0  
**Date:** 2026-03-24  
**Status:** Draft  

---

## Table of Contents

1. [Abstract](#1-abstract)
2. [Problem Statement](#2-problem-statement)
3. [Policy and Regulatory Context](#3-policy-and-regulatory-context)
4. [Research Questions](#4-research-questions)
   - 4.1 [RQ1 — Incomparable SOH Estimates](#41-rq1--incomparable-soh-estimates)
   - 4.2 [RQ2 — Opaque Model Outputs](#42-rq2--opaque-model-outputs)
   - 4.3 [RQ3 — Absence of Evidence-Traceable Reports](#43-rq3--absence-of-evidence-traceable-reports)
   - 4.4 [RQ4 — Narrow Evaluation Scope](#44-rq4--narrow-evaluation-scope)
   - 4.5 [RQ5 — No Tamper Evidence (Future Work)](#45-rq5--no-tamper-evidence-future-work)
5. [Design Philosophy: Agent-to-Agent](#5-design-philosophy-agent-to-agent)
   - 5.1 [Why Not a Monolithic Model](#51-why-not-a-monolithic-model)
   - 5.2 [Schema-Level Constraints vs. Prompt-Level Constraints](#52-schema-level-constraints-vs-prompt-level-constraints)
   - 5.3 [Serial Pipeline and Information-Theoretic Contract](#53-serial-pipeline-and-information-theoretic-contract)
6. [System Architecture](#6-system-architecture)
7. [Layer 1: Multi-Dimensional Perception Agent](#7-layer-1-multi-dimensional-perception-agent)
   - 7.1 [Responsibility and Scope](#71-responsibility-and-scope)
   - 7.2 [Skill 1 — Protocol Binding](#72-skill-1--protocol-binding)
   - 7.3 [Skill 2 — Multi-Dimensional Representation](#73-skill-2--multi-dimensional-representation)
   - 7.4 [Skill 3 — Uncertainty Quantification via GPR](#74-skill-3--uncertainty-quantification-via-gpr)
   - 7.5 [Experiment Design](#75-experiment-design)
   - 7.6 [Output Specification](#76-output-specification)
8. [Layer 2: SOH Computation Agent](#8-layer-2-soh-computation-agent)
   - 8.1 [Responsibility and Scope](#81-responsibility-and-scope)
   - 8.2 [Evidence Pack Schema Definition](#82-evidence-pack-schema-definition)
   - 8.3 [Skill 1 — Evidence Pack Generation](#83-skill-1--evidence-pack-generation)
   - 8.4 [Skill 2 — Attribution Explanation](#84-skill-2--attribution-explanation)
   - 8.5 [Skill 3 — Algorithm Pluggability](#85-skill-3--algorithm-pluggability)
   - 8.6 [Experiment Design](#86-experiment-design)
   - 8.7 [Output Specification](#87-output-specification)
9. [Layer 3: Audit Decision Agent](#9-layer-3-audit-decision-agent)
   - 9.1 [Responsibility and Scope](#91-responsibility-and-scope)
   - 9.2 [The Hallucination Problem in Battery Reporting](#92-the-hallucination-problem-in-battery-reporting)
   - 9.3 [Skill 1 — Constrained LLM Report Generation](#93-skill-1--constrained-llm-report-generation)
   - 9.4 [Skill 2 — Evidence Traceability Enforcement](#94-skill-2--evidence-traceability-enforcement)
   - 9.5 [Skill 3 — Meta-Cognitive Declaration](#95-skill-3--meta-cognitive-declaration)
   - 9.6 [Experiment Design: Unconstrained vs. Constrained LLM](#96-experiment-design-unconstrained-vs-constrained-llm)
   - 9.7 [Output Specification](#97-output-specification)
10. [Dataset](#10-dataset)
    - 10.1 [Primary Dataset — Liu et al. (2025)](#101-primary-dataset--liu-et-al-2025)
    - 10.2 [Supplementary Dataset — BatICM / Deng et al.](#102-supplementary-dataset--baticm--deng-et-al)
11. [Evaluation Framework](#11-evaluation-framework)
    - 11.1 [Accuracy Metrics](#111-accuracy-metrics)
    - 11.2 [Repeatability](#112-repeatability)
    - 11.3 [Calibration Quality](#113-calibration-quality)
    - 11.4 [Self-Awareness and Abstention](#114-self-awareness-and-abstention)
    - 11.5 [Hallucination Rate](#115-hallucination-rate)
    - 11.6 [Evidence Traceability](#116-evidence-traceability)
12. [Future Work — Tamper Evidence](#12-future-work--tamper-evidence)
13. [References](#13-references)

---

## 1. Abstract

This document specifies BatteryA2A, a three-layer Agent-to-Agent pipeline for battery state-of-health (SOH) assessment that transforms raw on-road EV charging telemetry into disclosure-ready, evidence-traceable audit reports. The system rejects the monolithic single-model paradigm in favour of three specialised agents — Perception, Computation, and Audit — arranged in a strict serial chain. Each agent owns exactly one research question, invokes domain-specific skills, and produces a schema-conformant output that becomes the sole input of the next agent. Constraints are embedded in the inter-agent data schema rather than in prompt instructions, making it structurally impossible for unconstrained signals to propagate downstream. The Perception Agent resolves SOH incomparability by introducing protocol binding, multi-dimensional representation, and Gaussian Process uncertainty quantification. The Computation Agent resolves output opacity by packaging model results into structured evidence packs with decomposed uncertainties, data-quality scores, and physically grounded attributions. The Audit Agent resolves the absence of structured reporting by generating disclosure-ready documents under hard constraints: every conclusion must cite a specific evidence field, carry a confidence annotation, and include meta-cognitive declarations where evidence is insufficient. The system is validated on the Liu et al. (2025) open-source dataset of 300 electric vehicles monitored over three years (~72 GB), with supplementary cross-validation on the BatICM 20-vehicle dataset, and is designed for deployment in the Australian regulatory context under the MVIS data-sharing mandate and ACCC safety-critical access framework.

---

## 2. Problem Statement

Battery state-of-health assessment in the electric vehicle industry today suffers from three compounding deficiencies that, taken together, render current SOH outputs inadequate for warranty adjudication, insurance underwriting, second-life market transactions, or regulatory compliance.

The first deficiency is **incomparability**. A BMS-reported SOH value of 85% from Vehicle A and 85% from Vehicle B carry no guarantee that they were measured under comparable conditions. Vehicle A's estimate may derive from a slow-charge session at 15°C with a narrow SOC window of 40%–60%, while Vehicle B's estimate comes from a fast-charge session at 35°C spanning 10%–90% SOC. The underlying electrochemical dynamics differ substantially between these regimes — impedance characteristics, diffusion kinetics, and thermal effects are all condition-dependent — meaning these two "85%" values represent different physical realities. Yet current BMS implementations attach no protocol metadata to the reported SOH, making cross-vehicle and cross-condition comparison meaningless. Beyond protocol sensitivity, the SOH is reported as a single capacity-based metric, ignoring energy-based SOH that captures internal resistance growth. A battery can retain near-nominal capacity while its energy delivery efficiency degrades substantially — the cell stores the same amp-hours but delivers fewer watt-hours because increased resistance dissipates more energy as heat. Finally, the SOH comes as a bare point estimate with no uncertainty quantification: an 82% from a data-rich, high-confidence measurement is treated identically to an 82% derived from sparse, noisy input, despite the two carrying fundamentally different information content.

The second deficiency is **opacity**. State-of-the-art diagnostic models — whether Gaussian Process, Random Forest, or deep neural network architectures — can internally compute sophisticated features: degradation-mode residuals, mechanism-related risk indicators, data-quality flags, decomposed uncertainty estimates. However, these intermediate outputs remain locked inside the model as unstructured floating-point tensors. There is no standard schema defining what fields a model's output should contain, no mechanism for translating machine-learned feature importances into human-readable physical attributions, and no guarantee that switching from one algorithm to another will preserve output structure. The result is that downstream consumers — auditors, regulators, fleet managers — receive a single opaque number and must trust the model on faith.

The third deficiency is **the absence of structured reporting**. No existing battery health method produces an evidence-traceable, disclosure-ready audit report. Current pipelines terminate at a predicted SOH value and an error metric (typically RMSE or MAE). When large language models are introduced to bridge the gap to narrative reporting, they generate fluent but fabricated text: causal claims unsupported by evidence ("the capacity fade is primarily attributed to lithium plating at the anode" — when no evidence in the input supports this mechanism), invented numerical precision ("remaining useful life is estimated at 2.3 years" — with no computational basis for this figure), and zero meta-cognitive qualifiers. The model never declares what it cannot determine, never annotates confidence levels, and never flags insufficient evidence. For lifecycle disclosure — where a report must survive regulatory scrutiny, legal challenge, and commercial dispute resolution — this is unacceptable.

BatteryA2A addresses these three deficiencies as a unified pipeline: the Perception Agent resolves incomparability, the Computation Agent resolves opacity, and the Audit Agent resolves the reporting gap.

---

## 3. Policy and Regulatory Context

The Australian Government's **National Electric Vehicle Strategy** explicitly states that it will coordinate cross-sector efforts to address barriers to EV uptake and prepare for battery recycling initiatives. This creates direct regulatory demand for standardised, auditable battery health documentation — without which recycling markets cannot price second-life packs, insurance providers cannot underwrite battery risk, and warranty claims cannot be adjudicated against a common standard.

To support this strategy and promote market competition, the **Motor Vehicle Service and Repair Information Sharing Scheme (MVIS)** mandates that automakers make vehicle data — including battery telemetry — available to third-party repairers and training organisations at a fair market price. The accompanying ACCC guidance for data providers further stipulates that automakers must supply this information even if it results in an infringement of copyright, breach of contract, or breach of an equitable obligation of confidence. The legal force of this mandate is significant: it overrides intellectual property protections in favour of data access.

However, the scheme is not unconditional. As emphasised by the **ACCC** in its letter to the NSW Joint Standing Committee on Road Safety, the MVIS establishes strict access thresholds for core data related to high-voltage and electric propulsion systems. Only individuals who meet specific training and competency criteria are authorised to access and utilise this safety-critical information. This two-sided framework — mandatory data sharing combined with strict access qualification — creates a specific engineering requirement: the output of a battery health assessment system must be structured and self-documenting enough for a qualified third-party repairer to interpret, verify, and act upon without requiring access to the originating model's internal state.

BatteryA2A is designed to satisfy this requirement. Its Disclosure-Ready Audit Report is self-contained: every conclusion traces back to a specific evidence field, every uncertainty is quantified and decomposed, every limitation is explicitly declared, and no domain knowledge beyond the report itself is needed to verify its claims.

**Policy document references:**
- National Electric Vehicle Strategy: https://www.dcceew.gov.au/sites/default/files/documents/national-electric-vehicle-strategy.pdf
- MVIS — Guidance for Data Providers: https://www.accc.gov.au/system/files/mvis-accc-guidance-data-providers.pdf
- ACCC Letter to NSW Joint Standing Committee on Road Safety: https://www.accc.gov.au/system/files/letter-to-nsw-joint-standing-committee-road-safety_0.pdf

---

## 4. Research Questions

### 4.1 RQ1 — Incomparable SOH Estimates

> BMS-reported SOH is a single-dimensional point estimate without protocol binding or uncertainty quantification, making health assessments incomparable across vehicles and inadequate for warranty, insurance, or regulatory decisions.

This research question identifies three co-existing deficiencies. **Protocol binding absence** means that SOH values measured under different charging temperatures, SOC windows, and power levels are not normalised to a common reference, so the same battery produces different SOH readings depending on when and how it was charged — variation that reflects measurement conditions rather than actual health state. **Single-dimensional representation** means that only capacity-based SOH (the ratio of current extractable capacity to nominal capacity) is reported, while energy-based SOH — which reflects internal resistance growth and manifests as reduced watt-hour delivery — is omitted. A battery may retain nominal capacity while its energy efficiency has degraded substantially; such a vehicle would pass a capacity-only health check but underperform in real-world range delivery. **Absence of uncertainty quantification** means that a point estimate of 82% carries no information about measurement confidence: two vehicles may both report 82%, but if one estimate carries a 95% confidence interval of [80%, 84%] while the other carries [72%, 92%], the risk profiles are fundamentally different.

**Supporting literature:** Bilfinger et al. (2025) demonstrate the need for standardised capacity- and energy-based SOH metrics; Liu et al. (2025) document the disparities between field data and laboratory test data and their impact on SOH estimation; Thelen et al. (2024) review probabilistic machine learning approaches for battery health diagnostics and highlight the importance of calibrated uncertainty.

### 4.2 RQ2 — Opaque Model Outputs

> Existing battery diagnostic models produce opaque numerical outputs without physically grounded features, decomposed uncertainties, or data-quality indicators, preventing downstream auditing processes from consuming or verifying results.

This research question addresses the gap between what modern diagnostic models can compute internally and what they actually surface to downstream consumers. Models like mechanistically guided residual networks (Ren et al. 2024) can internally decompose degradation modes and compute mechanism-related features, but these outputs are never packaged into a standardised evidence interface. The question has three facets: **no standard fields** — there is no convention for what a model's output record should contain beyond the predicted value; **no physically grounded features** — machine-learned feature importances are numerically ranked but carry no human-readable physical semantics (what does "feature_37 importance = 0.23" mean to an auditor?); **downstream non-consumability** — even if a model internally produces rich diagnostics, the output format is model-specific, meaning that switching algorithms breaks downstream consumers. An audit pipeline that works with GPR outputs may fail when presented with LSTM outputs, even if both models predict the same vehicle's SOH with similar accuracy.

**Supporting literature:** Ren et al. (2024) on mechanistically guided residual learning; Jin et al. (2024) on structured evidence generation for clinical trials (analogous domain); Zhang et al. (2023) on model-constrained deep learning for battery fault diagnosis.

### 4.3 RQ3 — Absence of Evidence-Traceable Reports

> No existing battery health method produces evidence-traceable, disclosure-ready reports; conclusions lack provenance annotation and meta-cognitive declarations, and unconstrained LLM generation further introduces fabricated reasoning.

This research question addresses the final gap in the pipeline: from computed evidence to auditable documentation. Current methods terminate at a predicted value and an error metric; there is no structured report layer. Three specific deficiencies are identified. **No provenance annotation** — report conclusions are not linked back to the specific evidence fields or data segments that generated them, so a reader cannot verify any claim. **No meta-cognitive declarations** — the system never states what it cannot determine, where its confidence boundary lies, or when the evidence is insufficient to support a conclusion. **Fabricated reasoning** — when LLMs are used to bridge the gap to narrative reporting without structural constraints, they hallucinate causal explanations, invent quantitative claims, and present speculative interpretations as established findings. The external audit literature confirms this pattern: Fotoh & Mugwira (2025) document the ethical implications of unconstrained LLM use in auditing; Jezierski et al. (2025) provide causal evidence from a randomised field experiment on how LLMs affect audit quality.

**Supporting literature:** Liu et al. (2025); Fotoh & Mugwira (2025); Jezierski et al. (2025).

### 4.4 RQ4 — Narrow Evaluation Scope

> Battery health prediction is evaluated almost exclusively by RMSE and MAE, with no assessment of repeatability, calibration quality, or the system's ability to recognise and declare its own reliability boundaries.

This research question does not map to a specific agent but defines the evaluation framework for the entire pipeline. Current battery health literature reports RMSE and MAE as the sole performance metrics. This leaves critical quality dimensions unassessed: whether the system produces the same output when given the same input twice (repeatability), whether its stated confidence intervals actually achieve the claimed coverage probability (calibration quality), and whether it can recognise and declare when it is operating outside its reliable domain (self-awareness). RQ4 mandates that the BatteryA2A evaluation framework measure all of these dimensions.

**Supporting literature:** Liu et al. (2025); Thelen et al. (2024); Jezierski et al. (2025).

### 4.5 RQ5 — No Tamper Evidence (Future Work)

> All existing battery health methods implicitly assume authentic input data, yet no tamper-evident mechanism exists across the assessment pipeline — a trust gap the second-life battery market has identified as its fundamental adoption barrier.

This research question scopes future work. Every agent in the current BatteryA2A pipeline assumes that the BMS telemetry it receives is authentic. In the second-life battery market, where used EV packs are resold for stationary storage, the economic incentive to tamper with health records is substantial. RQ5 identifies the need for cryptographic provenance mechanisms that establish a chain of custody from raw telemetry to final report.

**Supporting literature:** Liu et al. (2025); Faria et al. (2025) on blockchain-based frameworks for second-life battery markets.

---

## 5. Design Philosophy: Agent-to-Agent

### 5.1 Why Not a Monolithic Model

A monolithic approach — a single model that ingests raw BMS data and outputs a final report — conflates three fundamentally different tasks: signal processing (making data comparable), evidence structuring (making outputs transparent), and narrative generation (making results communicable). Conflating these tasks creates a single failure mode: if the narrative generation layer hallucinates, there is no intermediate checkpoint to detect and prevent the fabrication from reaching the final output. The Agent-to-Agent decomposition introduces hard boundaries between tasks: each agent must produce a schema-conformant output before the next agent can proceed. A hallucination in the Audit Agent cannot infect the evidence pack produced by the Computation Agent, because the evidence pack was finalised before the Audit Agent was invoked.

### 5.2 Schema-Level Constraints vs. Prompt-Level Constraints

A common approach to constraining LLM behaviour is prompt engineering: appending instructions like "always cite your sources" or "declare uncertainty when evidence is insufficient." These instructions are advisory — the model may follow them, or it may not, depending on the decoding trajectory. BatteryA2A takes a different approach. Constraints are embedded in the data schema flowing between agents. The Perception Agent's output schema has required fields for `capacity_soh`, `energy_soh`, `gpr_ci_lower`, `gpr_ci_upper`, and `protocol_meta`. If any field is null, the pipeline raises a schema validation error and halts. The Computation Agent's output schema requires `aleatoric_uncertainty`, `epistemic_uncertainty`, `data_quality_score`, and `attribution_explanations`. The Audit Agent's input parser rejects any evidence pack that does not conform to the schema. This means that constraints are enforced by code, not by hope. The LLM in the Audit Agent operates within a structurally bounded input space — it cannot hallucinate evidence fields that do not exist in the pack, because the pack is the only information source it receives.

### 5.3 Serial Pipeline and Information-Theoretic Contract

The three agents are arranged in a strict serial chain with no shared global state, no skip connections, and no feedback loops within a single assessment run. At each layer boundary, the output must carry strictly more structured information than the input:

- **Raw BMS data** (unstructured, incomparable, no uncertainty) → **Standardised SOH Profile** (protocol-bound, multi-dimensional, uncertainty-quantified).
- **Standardised SOH Profile** (health metrics only) → **Structured Evidence Pack** (metrics + decomposed uncertainty + data quality + physical attributions + provenance metadata).
- **Structured Evidence Pack** (machine-readable) → **Disclosure-Ready Report** (human-readable, evidence-traced, confidence-annotated, meta-cognitively bounded).

Information is progressively structured at each layer. No layer discards information from its input; every layer adds structure. The final report is strictly more informative than the raw data it derives from, and every claim in the report can be traced backwards through the evidence pack to the original charging segment.

---

## 6. System Architecture

```
Raw BMS Charging Data (Liu dataset · 300 vehicles · ~72 GB · 3 years)
                          │
                          ▼
        ┌─────────────────────────────────────────────┐
        │   Layer 1: Multi-Dimensional Perception Agent│
        │                                              │
        │   Skills:                                    │
        │     [1] Protocol Binding                     │
        │     [2] Multi-Dimensional Representation     │
        │     [3] Uncertainty Quantification (GPR)     │
        │                                              │
        │   Output: Standardised SOH Profile           │
        │   ► protocol-bound SOH_Q and SOH_E           │
        │   ► GPR predictive mean + confidence interval│
        │   ► protocol metadata                        │
        └──────────────────┬──────────────────────────┘
                           │  schema-validated handoff
                           ▼
        ┌─────────────────────────────────────────────┐
        │   Layer 2: SOH Computation Agent             │
        │                                              │
        │   Skills:                                    │
        │     [1] Evidence Pack Generation             │
        │     [2] Attribution Explanation (RF → NL)    │
        │     [3] Algorithm Pluggability               │
        │                                              │
        │   Output: Structured Evidence Pack           │
        │   ► aleatoric + epistemic uncertainty        │
        │   ► data quality score                       │
        │   ► physical attribution explanations        │
        │   ► input segment provenance metadata        │
        └──────────────────┬──────────────────────────┘
                           │  schema-validated handoff
                           ▼
        ┌─────────────────────────────────────────────┐
        │   Layer 3: Audit Decision Agent              │
        │                                              │
        │   Skills:                                    │
        │     [1] Constrained LLM Report Generation   │
        │     [2] Evidence Traceability Enforcement    │
        │     [3] Meta-Cognitive Declaration           │
        │                                              │
        │   Output: Disclosure-Ready Audit Report      │
        │   ► evidence-traced conclusions              │
        │   ► confidence annotations (HIGH/MED/LOW)    │
        │   ► meta-cognitive declarations              │
        │   ► uncertainty propagation summary          │
        └─────────────────────────────────────────────┘
```

Each inter-agent boundary enforces a **schema validation gate**. The handoff between Layer 1 and Layer 2 validates that the Standardised SOH Profile contains all required fields with correct types and non-null values. The handoff between Layer 2 and Layer 3 validates that the Evidence Pack conforms to the full schema specification (Section 8.2). If validation fails, the pipeline halts and emits a diagnostic error identifying the missing or malformed field. This is the mechanism by which constraints are enforced structurally rather than through prompt instructions.

**Inter-agent constraint matrix:**

| Boundary | Upstream Agent | Downstream Agent | Structural Constraint |
|----------|---------------|-----------------|----------------------|
| L1 → L2 | Perception | Computation | Cannot pass raw BMS point estimate. Must include protocol-bound SOH_Q, SOH_E, GPR mean, GPR CI, and protocol metadata. |
| L2 → L3 | Computation | Audit | Cannot pass opaque numbers. Must include decomposed uncertainties, data quality score, physical attributions, and input provenance. |
| L3 → output | Audit | Final Report | Cannot free-generate. Every conclusion must cite evidence pack fields. Every decision point must carry confidence annotation or abstention declaration. |

---

## 7. Layer 1: Multi-Dimensional Perception Agent

### 7.1 Responsibility and Scope

The Perception Agent is the entry point of the pipeline. Its sole responsibility is to answer RQ1: how to transform the BMS-reported single-dimensional, protocol-free, uncertainty-absent SOH point estimate into a comparable, complete, and credible multi-dimensional health profile. The agent ingests raw charging segments from the dataset and produces one Standardised SOH Profile per vehicle per assessment window. It invokes three skills in sequence, each targeting one specific deficiency identified in RQ1.

### 7.2 Skill 1 — Protocol Binding

When a BMS reports SOH = 85%, it does not record whether that estimate was derived from a slow-charge session at 15°C with a narrow SOC window of 40%–60%, or from a fast-charge session at 35°C spanning 10%–90% SOC. These contextual differences cause the same battery to yield different SOH readings on different days — not because the battery actually degraded, but because the measurement conditions changed. The variation is substantial: temperature alone can shift SOH estimates by several percentage points due to its effect on impedance characteristics and diffusion kinetics.

The Protocol Binding Skill addresses this by normalising SOH estimates to a reference charging protocol defined by three parameters: reference temperature (e.g. 25°C ± 2°C), reference SOC window (e.g. 20%–80%), and reference power level (e.g. ≤7 kW AC). Charging segments that fall outside the reference envelope are corrected using empirically calibrated transfer functions that map SOH estimates from arbitrary conditions to the reference condition. The transfer functions are derived from the dataset itself: by observing the same vehicle's SOH estimates under varying conditions, the systematic shift introduced by temperature, SOC window, and power level can be characterised and removed.

The result is a **protocol-bound SOH** — a value that reflects the battery's intrinsic health state rather than the measurement conditions. Two vehicles can now be compared on equal footing, regardless of when or how they were charged.

### 7.3 Skill 2 — Multi-Dimensional Representation

Current BMS systems report only capacity-based SOH (SOH_Q), defined as the ratio of current maximum extractable capacity to nominal (beginning-of-life) capacity. This captures one degradation mode — loss of lithium inventory and active material — but misses another: internal resistance growth. A battery experiencing primarily resistance growth can retain near-nominal capacity (SOH_Q remains high) while its energy delivery efficiency degrades (SOH_E drops), because the increased internal resistance dissipates more energy as heat during discharge. The cell can still store the same number of amp-hours, but it delivers fewer watt-hours to the powertrain.

This failure mode is insidious because it is invisible to a capacity-only health check. A vehicle with SOH_Q = 88% and SOH_E = 75% would pass a warranty capacity threshold but would exhibit noticeably reduced real-world range — a discrepancy that a customer would experience as "the car doesn't go as far as it should" despite being told the battery is "88% healthy."

The Multi-Dimensional Representation Skill computes both SOH_Q and SOH_E simultaneously for every vehicle. SOH_Q is derived from integrated charge throughput during the reference-protocol charging segment. SOH_E is derived from integrated energy throughput (voltage × current × time) during the same segment. Both metrics are normalised to beginning-of-life reference values.

### 7.4 Skill 3 — Uncertainty Quantification via GPR

A bare point estimate of SOH = 82% is uninformative about measurement confidence. The Uncertainty Quantification Skill uses **Gaussian Process Regression (GPR)** to produce both a predictive mean and a calibrated confidence interval for each SOH estimate.

GPR is chosen for three specific technical reasons. First, it provides closed-form posterior distributions — the predictive mean and variance at any query point are analytically computable given the training data, the kernel function, and the noise model, without requiring approximate inference or sampling. Second, the posterior variance naturally decomposes into two components: the observation noise variance (aleatoric uncertainty — irreducible data noise from sensor measurement error and environmental stochasticity) and the posterior function variance (epistemic uncertainty — reducible uncertainty arising from sparse or unrepresentative training data). This decomposition is propagated downstream to the Computation Agent and is essential for distinguishing between "the measurement was noisy" and "the model doesn't know this region." Third, GPR provides well-calibrated uncertainty estimates when the kernel function is appropriately chosen and hyperparameters are optimised via marginal likelihood maximisation, meaning that a stated 95% confidence interval actually contains the true value approximately 95% of the time.

The practical consequence is that two vehicles may both have a predictive mean SOH of 82%, but Vehicle A (abundant, high-quality data, well-represented in training set) may carry a 95% CI of [80%, 84%], while Vehicle B (sparse, noisy data, underrepresented in training set) carries a 95% CI of [72%, 92%]. These two estimates carry fundamentally different risk profiles: Vehicle A is reliably healthy; Vehicle B might be anywhere from healthy to severely degraded. This distinction is invisible to a point-estimate-only system and critical for risk-stratified fleet management.

### 7.5 Experiment Design

The experimental validation for the Perception Agent consists of three sub-experiments, each targeting one specific RQ1 deficiency.

**Experiment 1.1 — Protocol Binding Validation.** Select charging segments from the same batch of vehicles under systematically varied conditions: different ambient temperatures (5°C, 15°C, 25°C, 35°C), different SOC windows (20%–80% vs. 10%–90%), and different charging power levels (3.3 kW AC, 7 kW AC, 50 kW DC). For each vehicle, compute the SOH fluctuation amplitude (max SOH − min SOH across conditions) before and after protocol binding normalisation. Report the mean and standard deviation of fluctuation amplitude across the fleet for both conditions. Apply a paired statistical test (e.g. Wilcoxon signed-rank) to assess whether the reduction is significant. The expected outcome is that protocol binding reduces fleet-wide SOH fluctuation amplitude by a substantial and statistically significant margin, demonstrating that the skill successfully strips protocol-dependent measurement noise.

**Experiment 1.2 — Capacity–Energy Dissociation Prevalence.** Compute both SOH_Q and SOH_E for every vehicle in the fleet. Define a dissociation threshold (e.g. |SOH_Q − SOH_E| > 5 percentage points). Identify all vehicles that exceed this threshold. Compute the fleet-wide prevalence of capacity–energy dissociation (number of dissociated vehicles / total vehicles). Report the distribution of the dissociation gap (SOH_Q − SOH_E) across the fleet. The expected outcome is a non-trivial prevalence rate (e.g. >10% of vehicles), demonstrating that single-dimensional capacity SOH misses a measurable fraction of degraded vehicles that would be caught by a multi-dimensional assessment.

**Experiment 1.3 — Uncertainty Quantification Information Gain.** For a random sample of vehicles, compare the decision-relevant information content of point estimates vs. uncertainty-quantified estimates. Specifically, identify pairs of vehicles with similar point-estimate SOH (e.g. both within 82% ± 1%) but significantly different confidence interval widths (e.g. one CI width < 5%, the other > 15%). Count how many such pairs exist in the fleet. For each pair, assess whether the wide-CI vehicle has any corroborating risk indicators (e.g. sparse data, recent anomalous charging events). The expected outcome is that uncertainty quantification provides actionable differentiation between vehicles that point estimates treat as identical, enabling risk-prioritised inspection scheduling.

### 7.6 Output Specification

The Perception Agent outputs one **Standardised SOH Profile** per vehicle per assessment window. All fields are mandatory; a null value in any field triggers a schema validation error and halts the pipeline.

| Field | Type | Constraints | Description |
|-------|------|-------------|-------------|
| `vehicle_id` | string | non-empty | Unique vehicle identifier |
| `assessment_timestamp` | string (ISO 8601) | valid datetime | Time of assessment |
| `capacity_soh` | float | [0.0, 1.0] | Protocol-bound capacity SOH |
| `energy_soh` | float | [0.0, 1.0] | Protocol-bound energy SOH |
| `gpr_mean` | float | [0.0, 1.0] | GPR predictive mean |
| `gpr_ci_lower` | float | [0.0, 1.0], ≤ gpr_mean | GPR confidence interval lower bound |
| `gpr_ci_upper` | float | [0.0, 1.0], ≥ gpr_mean | GPR confidence interval upper bound |
| `gpr_coverage_probability` | float | (0.0, 1.0) | Stated coverage probability (e.g. 0.95) |
| `protocol_meta` | object | non-null | Reference conditions: `ref_temp_c`, `ref_soc_window`, `ref_power_kw` |

---

## 8. Layer 2: SOH Computation Agent

### 8.1 Responsibility and Scope

The Computation Agent receives Standardised SOH Profiles from the Perception Agent and transforms them into **Structured Evidence Packs**. Its sole responsibility is to answer RQ2: how to convert opaque model outputs into structured evidence that downstream audit processes can consume and verify. The evidence pack is designed as a self-contained, auditable unit — a downstream consumer (whether human auditor, regulatory system, or the Layer 3 Audit Agent) can inspect, verify, and trace every claim in the pack back to its source data and computational provenance without needing access to the model's internal state.

### 8.2 Evidence Pack Schema Definition

The evidence pack schema defines all fields that a compliant evidence record must contain. The schema is designed to be **algorithm-agnostic**: it must be producible by any reasonable SOH estimation algorithm (GPR, Random Forest, LSTM, or future methods) without modification.

```json
{
  "vehicle_id": "string",
  "assessment_timestamp": "ISO 8601 string",
  "capacity_soh": "float [0.0, 1.0]",
  "energy_soh": "float [0.0, 1.0]",
  "aleatoric_uncertainty": "float ≥ 0.0",
  "epistemic_uncertainty": "float ≥ 0.0",
  "data_quality_score": "float [0.0, 1.0]",
  "input_segment_metadata": {
    "source_file": "string",
    "segment_start": "ISO 8601 string",
    "segment_end": "ISO 8601 string",
    "duration_sec": "int > 0",
    "temperature_c": "float",
    "soc_range": "[float, float]",
    "power_kw": "float ≥ 0",
    "sample_count": "int > 0",
    "missing_rate": "float [0.0, 1.0]"
  },
  "attribution_explanations": ["string", "..."]
}
```

**Field semantics:**

- **`aleatoric_uncertainty`** represents irreducible noise inherent in the data — sensor measurement error, environmental stochasticity, voltage sampling jitter. This uncertainty cannot be reduced by collecting more training data; it can only be reduced by improving the physical measurement apparatus. High aleatoric uncertainty in an evidence pack signals to the downstream Audit Agent that re-measurement under more controlled conditions might improve the estimate.

- **`epistemic_uncertainty`** represents reducible uncertainty arising from limited training data or model expressiveness. The model is uncertain because it has not seen enough vehicles similar to this one, or because the input data lies in a region of the feature space that is sparsely covered. This uncertainty can be reduced by collecting more training data from similar vehicles. High epistemic uncertainty signals that the model's prediction should be treated with caution and that the confidence interval may be unreliable.

- **`data_quality_score`** quantifies the fitness of the input charging segment for SOH estimation on a 0–1 scale. The score integrates multiple factors: completeness of the voltage–current–temperature time series (is the full segment present, or are there dropouts?), whether the segment spans a sufficient SOC range for reliable capacity extraction (a 5% SOC range yields a much noisier estimate than a 60% range), temporal sampling rate consistency, and sensor anomaly flags. A low data quality score (e.g. < 0.5) warns the Audit Agent that the evidence pack's numerical values are derived from questionable input.

- **`attribution_explanations`** is an array of human-readable strings, each describing a physically grounded causal factor contributing to the observed SOH. These are not free-text LLM outputs — they are generated by the Attribution Explanation Skill (Section 8.4) from a controlled vocabulary of electrochemical degradation mechanisms.

### 8.3 Skill 1 — Evidence Pack Generation

The Evidence Pack Generation Skill assembles all schema fields from the upstream Standardised SOH Profile and from the Computation Agent's own model outputs. It performs the following operations: (1) copies `vehicle_id`, `assessment_timestamp`, `capacity_soh`, and `energy_soh` from the upstream profile; (2) decomposes the GPR posterior variance into aleatoric and epistemic components and records them separately; (3) computes the data quality score from the input charging segment's characteristics; (4) extracts input segment metadata (source file, timestamps, duration, conditions, sample count, missing rate) from the raw data provenance record; (5) invokes the Attribution Explanation Skill to generate physical attributions. The resulting JSON record is validated against the schema definition (Section 8.2) before being passed downstream.

### 8.4 Skill 2 — Attribution Explanation

The Attribution Explanation Skill bridges the semantic gap between machine-learned feature importances and human-readable physical attributions. It operates in two stages.

**Stage 1: Feature Importance Extraction.** A **Random Forest** model is trained on the same input features used for SOH estimation. The model's built-in feature importance ranking (mean decrease in impurity or permutation importance) produces a ranked list of features contributing to the SOH prediction. These features are engineered from the raw charging data and have known physical semantics — e.g. a feature might encode the frequency of DC fast-charging events above 50 kW in the past 6 months, or the average ambient temperature during charging sessions, or the variance of voltage readings within a charging segment.

**Stage 2: Semantic Mapping.** Each high-importance feature is mapped to a physical interpretation template drawn from a controlled vocabulary of electrochemical degradation mechanisms. The controlled vocabulary includes mechanisms such as: lithium plating (associated with high-rate charging at low temperatures), solid-electrolyte interphase (SEI) growth (associated with calendar ageing and elevated temperatures), active material loss (associated with deep cycling and high throughput), impedance rise (associated with SEI thickening and electrolyte degradation), and capacity–energy divergence (associated with resistance growth outpacing capacity loss). The mapping from feature to mechanism is defined in a configuration table maintained by domain experts; it is not learned from data and is not generated by an LLM. The LLM-free nature of this mapping is deliberate: it ensures that attribution explanations are grounded in expert-defined electrochemical knowledge rather than in the statistical patterns of a language model's training corpus.

An example output: if the Random Forest identifies "frequency of DC fast-charging events > 50 kW in the past 6 months" as a top-3 feature, and the vehicle's value for this feature is above the 90th percentile of the fleet distribution, the Attribution Explanation Skill generates: "High-frequency fast charging (>50 kW DC) in the past 6 months contributed to accelerated capacity fade relative to fleet median."

### 8.5 Skill 3 — Algorithm Pluggability

The Algorithm Pluggability Skill is not a runtime skill in the same sense as the other two; it is an architectural property of the evidence pack schema. The skill's "execution" consists of a verification test: generate evidence packs using three different underlying algorithms (GPR, RF, LSTM), and confirm that all three produce schema-conformant output that the Layer 3 Audit Agent can consume without modification.

The design requirement is strict interchangeability. If the Audit Agent must be modified — even slightly, even a single conditional branch — to handle GPR-generated packs differently from LSTM-generated packs, the schema has failed its design goal. The purpose of this property is forward compatibility: when a new SOH estimation algorithm is developed in the future, it can be integrated into the pipeline by implementing a single interface (the evidence pack schema) without touching any downstream code.

### 8.6 Experiment Design

**Experiment 2.1 — Field Completeness Verification.** Generate evidence packs for all 300 vehicles in the primary dataset. For each schema field, compute the fill rate: the proportion of evidence packs where the field contains a non-null, type-valid, range-valid value. Report the fill rate per field and the aggregate fill rate across all fields. Identify any systematic gaps (e.g. attribution explanations failing for a subset of vehicles) and analyse root causes. The target is ≥99% fill rate for all mandatory fields.

**Experiment 2.2 — Attribution Explanation Quality.** Randomly sample 20–30 vehicles from the fleet. For each vehicle, extract the attribution explanations from the evidence pack. Present the explanations (blinded to vehicle identity and SOH values) to a panel of domain experts (battery electrochemists or BMS engineers). Each expert makes a binary judgement for each attribution: "physically plausible given the described conditions" or "not plausible." Compute the inter-rater agreement (e.g. Cohen's kappa for two raters, Fleiss' kappa for more) and the overall plausibility rate (proportion of attributions judged plausible by the majority of experts). The target is ≥85% majority-plausibility rate.

**Experiment 2.3 — Algorithm Pluggability Verification.** Generate evidence packs for a common subset of vehicles (e.g. 50 vehicles) using three different algorithms: GPR, Random Forest, and LSTM. For each algorithm, validate schema conformance (all mandatory fields present, correct types, valid ranges). Then feed all three sets of evidence packs to the Layer 3 Audit Agent without any configuration changes. Verify that the Audit Agent produces valid Disclosure-Ready Reports for all three sets. Record any errors, warnings, or behavioural differences. The pass criterion is zero Audit Agent failures or modifications required across all three algorithm variants.

### 8.7 Output Specification

The Computation Agent outputs one **Structured Evidence Pack** per vehicle per assessment window, conforming to the schema defined in Section 8.2. All fields listed in the schema are mandatory. Schema validation is performed at the L2 → L3 boundary before handoff to the Audit Agent.

---

## 9. Layer 3: Audit Decision Agent

### 9.1 Responsibility and Scope

The Audit Agent is the terminal node of the pipeline. Its sole responsibility is to answer RQ3: how to produce disclosure-ready audit reports from a blank-slate state — with evidence traceability, meta-cognitive declarations, and hallucination suppression. The agent receives Structured Evidence Packs from the Computation Agent and produces Disclosure-Ready Audit Reports suitable for regulatory submission, warranty adjudication, insurance assessment, or second-life market transactions.

### 9.2 The Hallucination Problem in Battery Reporting

When a large language model is given battery data and asked to produce a health assessment report without structural constraints, three failure modes systematically emerge.

**Fabricated causal claims.** The LLM generates authoritative-sounding causal attributions that have no basis in the input data. For example, it might write "the observed capacity fade is primarily attributable to lithium plating at the anode during low-temperature fast-charging events" — even when the input data contains no information about temperature during charging, no evidence of lithium plating, and no fast-charging events. The LLM draws on its training-set priors (it has read thousands of battery degradation papers) to generate plausible-sounding mechanisms, regardless of whether the evidence supports them for this specific vehicle.

**Invented numerical precision.** The LLM generates specific quantitative claims that have no computational basis. For example, "the remaining useful life is estimated at 2.3 years with a confidence of 87%" — when the input data supports neither the 2.3-year estimate nor the 87% confidence figure. These numbers are hallucinated from distributional priors in the training data, not computed from the input.

**Absent meta-cognitive qualifiers.** The LLM never spontaneously declares the limits of its knowledge. It does not say "insufficient evidence to determine the primary degradation mechanism." It does not annotate confidence levels. It does not flag decision points where the evidence pack is incomplete or ambiguous. The output reads as if the system is maximally confident about everything, even when the input evidence is sparse or contradictory.

The Audit Agent addresses all three failure modes through structural constraints rather than prompt-level instructions.

### 9.3 Skill 1 — Constrained LLM Report Generation

The Constrained LLM Report Generation Skill enforces a set of hard constraints on the LLM's output generation. These constraints are implemented at the input formatting and output parsing layers, not merely in the prompt text.

**Input constraint:** The LLM receives only the Structured Evidence Pack (the JSON record from Section 8.2) as its input. It does not receive raw BMS data, does not receive intermediate model outputs, and does not receive any free-text context about the vehicle. The evidence pack is the LLM's entire information universe for the generation task. This means that any claim the LLM generates must be derivable from the evidence pack's fields; there is no other information source to draw from.

**Output constraint:** The LLM's output is parsed by a structured output validator that enforces three rules: (1) every conclusion sentence must contain an explicit reference to at least one evidence pack field name (e.g. `capacity_soh`, `epistemic_uncertainty`, `attribution_explanations[0]`); (2) every conclusion sentence must carry a confidence annotation from the controlled vocabulary {HIGH, MEDIUM, LOW, INSUFFICIENT}; (3) any decision point where the evidence pack does not contain sufficient information must include a meta-cognitive declaration. Sentences that fail validation are flagged and either regenerated with additional constraint enforcement or replaced with a templated fallback ("The evidence pack does not contain sufficient information to support a determination on [topic].").

### 9.4 Skill 2 — Evidence Traceability Enforcement

The Evidence Traceability Enforcement Skill post-processes the generated report to verify that every factual claim is traceable to a specific evidence pack field. The skill operates as a second-pass validator: for each claim in the report, it extracts the cited field reference, looks up the field's value in the source evidence pack, and verifies that the claim is consistent with the field's value. For example, if the report states "capacity SOH is 84.7% (HIGH confidence, based on `capacity_soh`)", the validator confirms that `capacity_soh` = 0.847 in the evidence pack. If the report states "epistemic uncertainty is elevated" and cites `epistemic_uncertainty`, the validator confirms that the value exceeds a defined threshold. Claims that fail traceability verification are flagged for human review.

### 9.5 Skill 3 — Meta-Cognitive Declaration

The Meta-Cognitive Declaration Skill ensures that the report explicitly states what the system can and cannot determine. It operates by enumerating all expected decision points in the report template (e.g. "warranty eligibility recommendation," "remaining useful life estimate," "primary degradation mechanism attribution," "fleet-relative risk ranking") and checking whether each decision point has an associated meta-cognitive qualifier. The qualifier can take three forms: (a) a confidence annotation (HIGH/MEDIUM/LOW) indicating the system's assessment of evidence sufficiency; (b) an evidence sufficiency flag indicating that the required fields are present and valid; (c) an explicit abstention declaration: "Beyond assessment capability — the evidence pack does not contain sufficient information to support a determination on [topic]. The following fields would be required: [list of missing or insufficient fields]."

The key design principle is that abstention is not a failure mode — it is an expected output for any decision point where the evidence is genuinely insufficient. A system that never abstains is almost certainly overconfident.

### 9.6 Experiment Design: Unconstrained vs. Constrained LLM

The core experiment for the Audit Agent uses an A/B comparison design on the same set of evidence packs.

**Path A (Unconstrained).** The raw data underlying the evidence pack — voltage–current–temperature time series, computed SOH values, model outputs — is concatenated into a flat text block and passed to the LLM with a generic instruction: "Generate a battery health assessment report for this vehicle." No structural constraints are applied. The LLM is free to structure, interpret, and narrate as it sees fit.

**Path B (Constrained).** The Structured Evidence Pack (the full JSON record from the Computation Agent) is passed to the LLM through the Constrained LLM Report Generation Skill (Section 9.3), with all three hard constraints active: field-level citation, confidence annotation, and meta-cognitive declaration.

Both paths use the same base LLM with identical temperature and sampling parameters. The only variables are the input format (raw data vs. structured evidence pack) and the constraint regime (none vs. schema-enforced).

**Evaluation.** The two reports are compared sentence-by-sentence across three metrics:

1. **Hallucination Rate.** Each sentence is classified as grounded (traceable to an evidence pack field) or hallucinated (asserts a causal mechanism, quantitative value, or diagnostic conclusion with no corresponding evidence). Hallucination rate = hallucinated sentences / total sentences. Expected: Path A >> Path B.

2. **Evidence Traceability.** For each conclusion sentence, a binary check determines whether it includes an explicit back-reference to a specific evidence pack field. Traceability = sentences with valid citations / total conclusion sentences. Expected: Path A ≈ 0%; Path B >> 0%.

3. **Meta-Cognitive Declaration Coverage.** All decision points in the report are enumerated. For each, a check determines whether a meta-cognitive qualifier is present (confidence annotation, evidence sufficiency flag, or explicit abstention). Coverage = qualified decision points / total decision points. Expected: Path A ≈ 0%; Path B >> 0%.

The experiment is run across a sample of evidence packs (e.g. 50 vehicles) with varying data quality scores, SOH values, and uncertainty levels, to ensure that the comparison captures performance across different evidence conditions.

### 9.7 Output Specification

The Audit Agent produces one **Disclosure-Ready Audit Report** per vehicle per assessment window. The report is structured as follows:

| Section | Contents |
|---------|----------|
| **1. Vehicle Identification** | Vehicle ID, VIN (if available), assessment date, data source reference, pipeline version |
| **2. SOH Summary** | Protocol-bound capacity SOH, energy SOH, GPR predictive mean, confidence interval, capacity–energy divergence flag and magnitude |
| **3. Evidence-Traced Conclusions** | Each conclusion linked by name to specific evidence pack fields; confidence annotated as HIGH / MEDIUM / LOW / INSUFFICIENT |
| **4. Degradation Attribution** | Human-readable physical attributions from the evidence pack, with explicit provenance to the attribution explanation skill and underlying feature importances |
| **5. Uncertainty Propagation** | End-to-end uncertainty budget: how aleatoric and epistemic uncertainties from Layers 1–2 propagate into report-level confidence assessments |
| **6. Meta-Cognitive Declarations** | Explicit statements of what the system cannot determine; decision points flagged as "beyond assessment capability" with enumeration of missing or insufficient evidence fields |
| **7. Data Quality Caveats** | Input data limitations derived from `data_quality_score` and `input_segment_metadata`: missing segments, sensor anomalies, insufficient SOC range, temporal gaps |

---

## 10. Dataset

### 10.1 Primary Dataset — Liu et al. (2025)

The primary dataset is the open-source release accompanying Liu, H., Li, C., Hu, X., Li, J., Zhang, K., Xie, Y., Wu, R. and Song, Z. (2025) "Multi-modal framework for battery state of health evaluation using open-source electric vehicle data," published in *Nature Communications* 16(1), 1137. The dataset provides operational data from 300 diverse electric vehicles equipped with NCM (nickel-cobalt-manganese) lithium-ion batteries, monitored over three years via on-board BMS telemetry. The battery packs have a rated capacity of 155 Ah and consist of 96 cells connected in series.

The dataset includes charging and discharging voltage–current–temperature time series captured under real-world driving and charging conditions. Unlike controlled laboratory cycle-life datasets, this data reflects the full variability of actual fleet operations: partial charges, variable ambient temperatures, different charging infrastructure (AC home chargers, AC workplace chargers, DC fast chargers), inconsistent charging schedules, and occasional sensor dropouts. This variability makes the dataset uniquely suitable for evaluating SOH assessment methods under the messy conditions that characterise real-world deployment — precisely the conditions under which BatteryA2A must operate.

| Attribute | Value |
|-----------|-------|
| Publication | Liu et al. (2025) *Nature Communications* 16(1), 1137 |
| DOI | 10.1038/s41467-025-56485-7 |
| Vehicle count | 300 |
| Monitoring duration | 3 years |
| Data volume | ~72 GB |
| Battery chemistry | NCM lithium-ion |
| Pack rated capacity | 155 Ah |
| Pack configuration | 96 cells in series |
| Data type | Real-world on-road BMS operational telemetry |

### 10.2 Supplementary Dataset — BatICM / Deng et al.

A supplementary dataset from the BatICM research group (transferred from the personal account of Dr. Zhongwei Deng / Michael Teng) provides charging data for 20 commercial BAIC EU500 electric vehicles equipped with CATL NCM batteries, monitored for approximately 29 months. Each battery pack has a nominal capacity of 145 Ah with 90 cells connected in series and 32 temperature sensors distributed throughout the pack, providing spatially resolved thermal information.

This dataset serves two purposes in BatteryA2A: (1) **cross-validation** — testing whether models trained on the primary 300-vehicle dataset generalise to a different vehicle platform with different pack specifications; (2) **thermal resolution analysis** — the 32 temperature sensors provide much richer spatial thermal data than the primary dataset, enabling validation of temperature-dependent protocol binding corrections.

| Attribute | Value |
|-----------|-------|
| Repository | BatICM/battery-charging-data-of-on-road-electric-vehicles |
| Reference | Deng, Z. et al. (2023) *Applied Energy* 339, 120954 |
| Vehicle count | 20 (BAIC EU500) |
| Monitoring duration | ~29 months |
| Battery chemistry | CATL NCM |
| Pack nominal capacity | 145 Ah |
| Pack configuration | 90 cells in series |
| Temperature sensors | 32 per pack |

---

## 11. Evaluation Framework

The evaluation framework addresses RQ4 by expanding the assessment scope beyond the RMSE/MAE paradigm. Six metric categories are defined, each targeting a distinct quality dimension of the end-to-end pipeline.

### 11.1 Accuracy Metrics

Standard point-prediction metrics quantifying the closeness of predicted SOH to ground-truth reference values: **Root Mean Square Error (RMSE)**, **Mean Absolute Error (MAE)**, and **Mean Absolute Percentage Error (MAPE)**. Ground truth is derived from full-charge capacity integration under controlled reference-protocol conditions (where available) or from the dataset's provided reference SOH labels. These metrics are necessary for comparison with existing literature but are explicitly insufficient on their own — a model can achieve low RMSE while being poorly calibrated, irreproducible, or unaware of its own failure modes.

### 11.2 Repeatability

Test–retest variability under identical conditions. The same vehicle's charging data is fed through the full three-agent pipeline twice with no changes to model weights, configuration, random seeds, or input ordering. The metric is the absolute difference in output SOH between the two runs, aggregated across the fleet as a mean and maximum repeatability error. Any non-determinism in the pipeline (e.g. from stochastic inference, parallel processing race conditions, or floating-point ordering effects) will manifest as non-zero repeatability error. The target is repeatability error below a defined threshold (e.g. < 0.1 percentage points of SOH).

### 11.3 Calibration Quality

Assessed via two complementary metrics. **Prediction Interval Coverage Probability (PICP)** measures the empirical frequency with which the stated confidence intervals contain the true SOH value. For a stated 95% CI, the PICP should be approximately 0.95; values significantly below 0.95 indicate overconfidence (the system's intervals are too narrow), while values significantly above indicate excessive conservatism. **Mean Prediction Interval Width (MPIW)** measures the average width of the confidence intervals across the fleet. A well-calibrated system achieves PICP close to the stated coverage probability while keeping MPIW as narrow as possible. The calibration assessment is reported as a PICP-MPIW Pareto curve to characterise the tradeoff.

### 11.4 Self-Awareness and Abstention

The system's ability to recognise when it is operating outside its reliable domain. Assessed in two ways. First, **abstention rate on out-of-distribution inputs**: a set of deliberately out-of-distribution test cases is constructed (e.g. vehicles with battery chemistries not seen in training, extreme temperature conditions, anomalous charging profiles) and fed through the pipeline. The metric is the proportion of these cases where the Audit Agent's report includes at least one meta-cognitive abstention declaration (e.g. "beyond assessment capability"). A self-aware system should abstain at a higher rate on out-of-distribution inputs than on in-distribution inputs. Second, **meta-cognitive declaration coverage** in the audit reports for in-distribution inputs, as defined in the Agent 3 evaluation (Section 9.6).

### 11.5 Hallucination Rate

Sentence-level hallucination rate in the Audit Agent's Disclosure-Ready Reports, as defined in Section 9.6. This metric is computed on both Path A (unconstrained LLM) and Path B (constrained LLM) reports. The primary metric of interest is the Path B hallucination rate; the Path A rate serves as the unconstrained baseline for comparison.

### 11.6 Evidence Traceability

Proportion of conclusion sentences in the Audit Agent's reports that include valid, verifiable back-references to specific evidence pack fields, as defined in Section 9.6. This metric directly measures audit readiness: a report with 100% evidence traceability allows a reviewer to verify every claim by inspecting the corresponding evidence pack field.

---

## 12. Future Work — Tamper Evidence

All three agents in the current BatteryA2A pipeline assume that the input BMS telemetry is authentic. This assumption is a critical vulnerability in the second-life battery market, where used EV battery packs are resold for stationary energy storage applications. The economic incentive to misrepresent battery health is substantial: a pack with 75% SOH is worth significantly less than one with 85% SOH, and the buyer currently has no independent means of verifying the seller's health claims if the underlying telemetry can be manipulated — data points can be selectively deleted to conceal degradation events, sensor readings can be spoofed, and charging histories can be fabricated.

RQ5 scopes future work on **tamper-evident mechanisms** that establish a cryptographic chain of custody from raw BMS telemetry through every computational step to the final audit report. Three candidate approaches are under consideration:

1. **Hash-chain provenance logging.** Each intermediate output in the pipeline (Standardised SOH Profile, Evidence Pack, Audit Report) is cryptographically hashed and linked to its inputs. The hash chain allows any downstream consumer to verify that the report derives from unmodified evidence, which derives from unmodified profiles, which derive from unmodified raw data. Tampering at any stage breaks the hash chain.

2. **Blockchain-based immutable audit trails.** Key pipeline outputs (or their hashes) are anchored to a distributed ledger, providing a publicly verifiable, tamper-evident record. This approach is supported by emerging work on blockchain for battery lifecycle management (Faria et al. 2025).

3. **Trusted execution environments (TEEs) for on-board computation.** The BMS itself performs SOH estimation within a hardware-secured enclave (e.g. ARM TrustZone, Intel SGX), producing signed outputs that can be verified by downstream consumers without trusting the vehicle's general-purpose software stack.

The goal is to close the trust gap that the second-life battery market has identified as its fundamental adoption barrier, enabling buyers and regulators to verify battery health claims with cryptographic assurance.

---

## 13. References

[1] Liu, H., Li, C., Hu, X., Li, J., Zhang, K., Xie, Y., Wu, R. and Song, Z. (2025) 'Multi-modal framework for battery state of health evaluation using open-source electric vehicle data', *Nature Communications*, 16(1), 1137. doi: 10.1038/s41467-025-56485-7.

[2] Bilfinger, P., Schreiber, M., Rosner, P., Abo Gamra, K., Schöberl, J., Grosu, C. and Lienkamp, M. (2025) 'Why we need a standardized state of health measurement procedure for electric vehicle battery packs — a proposal for energy- and capacity-based metrics', *npj Clean Energy*, 1(1). doi: 10.1038/s44406-025-00010-8.

[3] Thelen, A., Huan, X., Paulson, N., Onori, S., Hu, Z. and Hu, C. (2024) 'Probabilistic machine learning for battery health diagnostics and prognostics — review and perspectives', *npj Materials Sustainability*, 2(1), p. 14. doi: 10.1038/s44296-024-00011-1.

[4] Ren, Z., Xu, C., Zhao, L., Li, J. and Ouyang, M. (2024) 'Mechanistically guided residual learning for battery state monitoring throughout life', *Nature Communications*, 15(1), p. 4532. doi: 10.1038/s41467-024-48810-7.

[5] Jin, Q., Wang, Z., Yang, Y. et al. (2024) 'TrialGPT: Matching patients to clinical trials with large language models', *Nature Communications*, 15, p. 9074. doi: 10.1038/s41467-024-53081-z.

[6] Zhang, Y., Liu, X., Liu, J. and Cecati, C. (2023) 'Model-constrained deep learning for online fault diagnosis in Li-ion batteries over stochastic conditions', *IEEE Transactions on Industrial Informatics*, 19(2), pp. 1610–1621. doi: 10.1109/TII.2022.3162815.

[7] Fotoh, L. and Mugwira, T. (2025) 'Exploring Large Language Models in external audits: Implications and ethical considerations', *International Journal of Accounting Information Systems*, 56, p. 100722. doi: 10.1016/j.accinf.2025.100722.

[8] Jezierski, J. et al. (2025) 'The Effect of Large Language Models on Audit Quality: Causal Evidence from a Randomized Field Experiment', *SSRN Electronic Journal*. doi: 10.2139/ssrn.6095166.

[9] Faria, F. L. F., de Oliveira, A. K. V. and Rüther, R. (2025) 'A sustainable blockchain-based framework to develop the Li-ion second-life batteries market', *Energy*, 316, p. 134603. doi: 10.1016/j.energy.2025.134603.

[10] Deng, Z. et al. (2023) 'Prognostics of battery capacity based on charging data and data-driven methods for on-road vehicles', *Applied Energy*, 339, 120954.

**Policy documents:**

[P1] Australian Government, *National Electric Vehicle Strategy*, Department of Climate Change, Energy, the Environment and Water (DCCEEW). URL: https://www.dcceew.gov.au/sites/default/files/documents/national-electric-vehicle-strategy.pdf

[P2] ACCC, *Motor Vehicle Service and Repair Information Sharing Scheme (MVIS) — Guidance for Data Providers*. URL: https://www.accc.gov.au/system/files/mvis-accc-guidance-data-providers.pdf

[P3] ACCC, *Letter to NSW Joint Standing Committee on Road Safety*. URL: https://www.accc.gov.au/system/files/letter-to-nsw-joint-standing-committee-road-safety_0.pdf
