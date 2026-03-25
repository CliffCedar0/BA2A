# Add Three-Layer Audit Architecture Addendum

## Summary

Add a new English Markdown document at [three-layer-audit-architecture-addendum.en.md](/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/references/three-layer-audit-architecture-addendum.en.md).

This document will be an addendum to the current A2A design, not a replacement. It will reinterpret the existing runtime as a **single-vehicle, three-layer audit system**:

- `Layer 1`: Retrieval / Triage
- `Layer 2`: Criterion Matching
- `Layer 3`: Aggregation / Audit Decision

The addendum will explicitly separate the two external inspirations:

- `Mechanistically guided residual learning for battery state monitoring throughout life` for `mechanistic prior + residual/ML enhancement`
- `TrialGPT` for `retrieval → criterion-level matching → aggregation/ranking`

## Key Changes

### 1. Define the new document’s role and placement

The new file should live in `references/` and be positioned as a runtime-architecture addendum to the existing A2A technical design. It should state that the target audit unit is **one target vehicle at a time**, with supporting evidence drawn from:

- the target vehicle’s current segment
- the target vehicle’s historical windows
- cross-vehicle reference cohorts when needed

### 2. Recast the current codebase into three runtime layers

The document should map the current code into the new architecture:

- `Layer 1: Retrieval / Triage`
  - built on the current triage and perception entry path
  - responsibilities: segment detection, protocol binding, quality gate, candidate historical-window retrieval, cross-vehicle reference-window retrieval
- `Layer 2: Criterion Matching`
  - built on the current computation stage, but expanded from a flat evidence package into criterion-level judgments
  - responsibilities: generate criterion cards with evidence, explanation, confidence, applicability, and out-of-scope status
  - this is the layer that absorbs MGRL-style mechanistic priors and residual signals
- `Layer 3: Aggregation / Audit Decision`
  - built on the current audit stage
  - responsibilities: aggregate criterion-level outputs into risk, grade, claim trace, confidence summary, and human-readable report

### 3. Introduce the criterion-card abstraction

The document should define a new intermediate artifact, `criterion_cards`, as the primary output of Layer 2. Each card should include:

- `criterion_id`
- `criterion_name`
- `criterion_type`
- `evidence_refs`
- `evidence_text`
- `mechanistic_prior`
- `residual_signal`
- `judgment`
- `confidence`
- `applicability`
- `out_of_scope`
- `notes`

The required criterion set should cover at least:

- protocol applicability
- data quality sufficiency
- capacity SOH evidence
- energy SOH evidence
- uncertainty adequacy
- thermal condition
- imbalance / resistance condition
- historical change evidence
- mechanism attribution adequacy
- prognosis adequacy
- metadata completeness

### 4. Define new artifact boundaries and data flow

The document should specify a layered artifact chain:

- `layer1.candidate_context.json`
- `layer1.retrieval_context.json`
- `layer2.criterion_cards.json`
- `layer3.audit_decision.json`
- final human-readable report

The addendum should explicitly require that Layer 3 must not read raw timeseries directly. It may only consume Layer 2 criterion cards and Layer 1 retrieval metadata.

### 5. Clarify how MGRL-style signals enter the audit stack

The document should state that MGRL is not being copied as a literal three-stage system. Instead, its relevant contribution is imported into Layer 2 as a modeling principle:

- use mechanistic prior estimates as first-class evidence
- use residual or compensatory learners as refinement signals
- expose mechanistic features and residual corrections as auditable criterion evidence
- keep the audit layer downstream of, and constrained by, these structured outputs

### 6. Define validation rules for the new architecture

The addendum should require the future implementation to satisfy:

- vehicle-level audit remains the only final decision unit
- same-vehicle history and cross-vehicle references are explicit inputs, never hidden side channels
- every final report claim is traceable to one or more criterion cards
- criterion cards are generated before any free-form narrative
- refusal / out-of-scope behavior is triggered when retrieval or criterion evidence is insufficient
- audit scoring is computed from criterion-linked claim traces, not from unscoped prose

## Test Plan

- Confirm the document is consistent with the current runtime entry flow in [pipeline.py](/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/src/batteryclaw/pipeline.py) and [agent_chain.py](/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/src/batteryclaw/agent_chain.py).
- Confirm Layer 1 maps cleanly to current triage/perception behavior without inventing unsupported retrieval behavior.
- Confirm Layer 2 adds criterion-card structure without collapsing back into a flat evidence package.
- Confirm Layer 3 remains aggregation-only and does not directly consume raw timeseries.
- Confirm the document leaves no ambiguity about the final audit unit: one vehicle, one current segment, optionally supported by historical and cross-vehicle evidence.

## Assumptions and Defaults

- Repo root: `/Users/cliffcedar/Desktop/code/Battery_A2A_Framework`
- Output language: English
- Document type: new addendum, not an overwrite of existing design docs
- Primary use case: system architecture, not paper-only framing
- Final decision unit: single-vehicle audit
- External references:
  - MGRL for mechanistic-leading residual modeling
  - TrialGPT for three-stage audit decomposition
