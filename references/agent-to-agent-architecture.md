# Agent-to-Agent Architecture

BatteryClaw v1 encodes a three-agent serial workflow plus a preflight gate.

Canonical experimental story:

- Input: Lu-style EV fleet data
- Scale context: roughly 300 vehicles and large raw telemetry volume
- Chain rule: output of agent N becomes input of agent N+1
- Goal: replace a single opaque SOH number with a qualification-centered, action-oriented audit flow

## Preflight

- `battery-data-triage`
- Purpose: reject malformed Liu CSV inputs before the main chain

## Agent 1: Perception Agent

- Research target: RQ1
- Purpose: turn protocol-free BMS-style health signals into protocol-bound, multi-dimensional, uncertainty-aware SOH
- Representative experiments:
  - protocol binding under controlled temperature / SOC / power windows
  - capacity SOH vs energy SOH divergence
  - uncertainty-aware outputs with confidence intervals
- Output contract:
  - `capacity_soh`
  - `energy_soh`
  - `protocol_binding`
  - `uncertainty_quantification`

## Agent 2: Computation Agent

- Research target: RQ2
- Purpose: convert stage-1 outputs into a structured evidence package consumable by downstream audit logic
- Representative experiments:
  - standard-field completeness
  - physical attribution quality
  - algorithm-pluggable evidence generation
- Output contract:
  - `capacity_soh`
  - `energy_soh`
  - `aleatoric_uncertainty`
  - `epistemic_uncertainty`
  - `data_quality_score`
  - `input_segment_metadata`
  - `physical_attribution`

## Agent 3: Audit Decision Agent

- Research target: RQ3
- Purpose: generate constrained, evidence-traceable qualification reports and compare them against an unconstrained path
- Representative experiments:
  - unconstrained LLM vs constrained LLM report generation
  - hallucination-rate comparison
  - evidence-traceability comparison
  - meta-cognitive declaration coverage
  - qualification completeness and actionability
- Output contract:
  - constrained qualification report
  - unconstrained report
  - hallucination proxy
  - evidence traceability
  - meta-cognitive declaration coverage
  - qualification decision / recommended pathway / required additional tests
