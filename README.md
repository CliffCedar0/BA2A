# BatteryClaw

BatteryClaw v1 is an Agent-to-Agent battery audit prototype inspired by BioClaw. It expresses your slide-9 architecture directly: a perception agent answers RQ1, a computation agent answers RQ2, and an audit decision agent answers RQ3. The output of one agent becomes the input of the next.

The target experimental setting is Liu-scale EV field data: hundreds of vehicles, large raw telemetry, and audit-oriented downstream use instead of a single end-to-end black-box model.

## What v1 includes

- Developer-only skills in `.claude/skills/`
- Runtime battery skills in `container/skills/`
- A Python runtime that exposes an explicit three-agent chain plus preflight triage
- Copy-paste demo prompts in `ExampleTask/ExampleTask.md`
- References for data contract, evidence schema, and agent-chain architecture in `references/`

## Agent-to-Agent chain

- `battery-data-triage`: preflight gate before the main chain
- `perception-agent`: protocol binding, capacity-vs-energy SOH, uncertainty output for RQ1
- `computation-agent`: schema-bound evidence package for RQ2
- `audit-decision-agent`: constrained report generation and unconstrained-vs-constrained comparison for RQ3

The intended experiment flow is:

1. Liu dataset enters the Perception Agent and leaves as standardized SOH with protocol context and uncertainty.
2. The standardized SOH enters the Computation Agent and leaves as a structured evidence package.
3. The evidence package enters the Audit Decision Agent and leaves as a traceable audit report plus A/B reporting metrics.

## Research mapping

- RQ1: protocol binding, capacity-vs-energy SOH, uncertainty-aware output
- RQ2: structured evidence package with aleatoric/epistemic uncertainty, data quality, and attribution
- RQ3: unconstrained-vs-constrained audit reporting with hallucination, traceability, and meta-cognition metrics

## Quick start

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .[dev]
pytest -q
```

Run the chained audit flow:

```bash
batteryclaw tests/fixtures/liu_vehicle_valid.csv --output-dir artifacts
```

Install the skill directories into a target folder:

```bash
python scripts/install_skills.py --target ~/.codex/batteryclaw-skills
```

## Repository layout

- `.claude/skills/`: developer-facing setup/customize/debug skills
- `container/skills/`: runtime battery skills for agent execution
- `src/batteryclaw/`: minimal Python runtime and CLI
- `scripts/`: thin wrappers and installation helpers
- `ExampleTask/`: demo prompts
- `references/`: domain references and schema notes

## Current scope

v1 intentionally does not implement full messaging channels, container orchestration, or blockchain anchoring. It leaves provenance hashes and evidence hooks in place for a future v2.
