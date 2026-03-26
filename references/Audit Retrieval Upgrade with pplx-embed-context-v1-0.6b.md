# Audit Retrieval Upgrade with `pplx-embed-context-v1-0.6b`

## Summary

This change adds **contextual embedding retrieval** to the audit pipeline so the report is grounded not only in scalar evidence fields, but also in **retrieved historical windows, similar segments, and context-ranked support snippets**.

The recommended model is [`perplexity-ai/pplx-embed-context-v1-0.6b`](https://huggingface.co/perplexity-ai/pplx-embed-context-v1-0.6b), based on the paper [`Diffusion-Pretrained Dense and Contextual Embeddings`](https://arxiv.org/abs/2602.11151). Its value here is not generic “better embeddings,” but **document-context-aware passage retrieval**. That fits your audit problem well because the system already has:

- historical evidence windows
- criterion cards
- dominant evidence / attribution windows
- cross-dataset report degradation cases

The model should be added **before report generation**, not inside free-form LLM narration. The deterministic Path B report stays deterministic.

## Key Changes

### 1. Add a retrieval layer between evidence assembly and report writing

Insert a new retrieval stage that builds a `retrieval_context` artifact from:

- current segment summary
- current evidence package
- historical windows from the same vehicle
- optional cross-vehicle support windows
- optional external benchmark reference windows

The retrieval stage should use `pplx-embed-context-v1-0.6b` to rank context candidates by semantic relevance to the current audit target.

The retrieval stage must not generate conclusions. It only returns ranked support context.

### 2. Use the embedding model for contextual evidence ranking, not direct SOH prediction

The model should be used for these tasks:

- retrieve the most relevant historical evidence windows for the current segment
- retrieve the most relevant criterion-support snippets for:
  - protocol applicability
  - SOH change interpretation
  - prognosis support
  - mechanism attribution support
- retrieve similar past cases when current metadata are incomplete
- support `dominant evidence window` selection with semantic relevance, rather than only counterfactual sensitivity heuristics

The model should **not** be used for:

- replacing the main SOH predictor
- replacing claim generation
- replacing uncertainty estimation
- replacing the deterministic claim table

### 3. Introduce a new structured artifact: `retrieval_context`

Add a machine-readable artifact consumed downstream by criterion-card generation and the audit report.

Required fields:

- `query_id`
- `query_text`
- `embed_model`
- `embed_model_version`
- `retrieved_items`
- `same_vehicle_hits`
- `cross_vehicle_hits`
- `top_support_window`
- `retrieval_notes`
- `retrieval_confidence`
- `retrieval_failures`

Each retrieved item should include:

- `item_id`
- `item_type`
- `vehicle_id`
- `segment_id`
- `time_range`
- `similarity_score`
- `support_role`
- `support_text`
- `source_scope`

Default `item_type` values:

- `historical_window`
- `criterion_support`
- `cross_vehicle_reference`
- `external_reference_case`

### 4. Re-rank historical evidence windows with a hybrid policy

The current code mainly uses counterfactual sensitivity to define the dominant evidence window.

Keep that signal, but change final selection to a hybrid policy:

- `retrieval_score`
- `counterfactual_sensitivity_score`
- `protocol_compatibility_score`
- `data_quality_score`

Default combined policy:

- same-vehicle historical windows first
- then cross-vehicle references
- prefer windows that are both semantically relevant and protocol-compatible
- if semantic retrieval fails, fall back to current rule-based/counterfactual logic

This prevents the embedding model from becoming a hard dependency that can silently degrade the audit.

### 5. Feed retrieval context into criterion cards, not directly into prose

Update criterion-card generation so selected cards can cite retrieval-backed support.

New retrieval-aware card fields:

- `retrieval_refs`
- `retrieval_support_text`
- `retrieval_confidence`
- `retrieval_scope`

Cards that should consume retrieval context first:

- historical change evidence
- attribution adequacy
- prognosis adequacy
- protocol comparability
- metadata sufficiency when partial support exists

Important rule:

- retrieval context may strengthen or weaken a card
- retrieval context may trigger `insufficient_data`
- retrieval context must not invent new scalar facts

### 6. Improve degraded reports by distinguishing “missing local field” from “retrieved supporting context”

Your current degraded reports often show:

- `Vehicle ID: N/A`
- `Voltage window: unavailable`
- `Projected SOH: [N/A, N/A]`

With retrieval added, the report should be able to say:

- local field unavailable
- but historically similar windows exist / do not exist
- prognosis support found / not found
- attribution support found / not found

This is the main audit benefit of the embedding model.

The report should become better at:

- graceful degradation
- evidence-backed abstention
- explicit support insufficiency

### 7. Add retrieval-specific claim behavior

Do not let retrieval outputs appear as ordinary direct observations.

Add retrieval-backed claim patterns such as:

- `Retrieved same-vehicle support windows suggest...`
- `No sufficiently similar historical windows were retrieved...`
- `Cross-vehicle support exists but remains out-of-scope for direct causal attribution...`

Recommended new claim type:

- `retrieval_supported_inference`

Default semantics:

- `confidence = LOW or MEDIUM`
- `applicability = inferential_caveat`
- never `HIGH` unless grounded in local scalar evidence too

### 8. Keep Path B scoring logic, but extend evidence resolution

The current claim-only scoring framework should remain.

Required extension:

- `_resolve_ref()` must be able to resolve references inside `retrieval_context`
- claim trace may cite:
  - `retrieval_context.top_support_window`
  - `retrieval_context.retrieved_items`
  - criterion-card retrieval refs

This preserves your current scoring philosophy while allowing retrieval-grounded audit claims to remain traceable.

### 9. Add explicit retrieval failure and abstention behavior

If the embedding model fails, returns nothing useful, or the index is empty, the system must:

- fall back to the current audit path
- mark retrieval as unavailable
- avoid pretending that retrieval-backed support exists

Required failure states:

- embedding backend unavailable
- index unavailable
- no same-vehicle matches
- no protocol-compatible matches
- retrieval score below threshold

Default behavior:

- no crash
- no fabricated support
- explicit `retrieval_confidence = unavailable` or `low`

## Public Interfaces / Artifact Changes

### New artifact
- `retrieval_context`

### New optional evidence fields
- `retrieval_context`
- `retrieval_enabled`
- `retrieval_model_name`
- `retrieval_model_version`
- `retrieval_index_version`

### New optional claim type
- `retrieval_supported_inference`

### New criterion-card fields
- `retrieval_refs`
- `retrieval_support_text`
- `retrieval_confidence`
- `retrieval_scope`

## Test Plan

### 1. Same-vehicle historical retrieval
Given a segment with available history:

- retrieve the most relevant historical windows
- confirm they are from the same vehicle
- confirm they appear in `retrieval_context`
- confirm the audit cites them only as retrieval-supported evidence

### 2. Degraded metadata case
Given a case where local voltage/prognosis fields are missing:

- report should no longer stop at `N/A`
- report should state whether retrieval found usable support
- no missing field should be re-labeled as direct observation

### 3. Retrieval failure path
Simulate:

- missing embedding model
- empty retrieval index
- zero relevant hits

Expected:

- report still renders
- retrieval is marked unavailable
- no fabricated retrieval-backed claim appears

### 4. Claim trace resolution
Add retrieval-backed claims and verify:

- refs resolve through `_resolve_ref()`
- claim-only scoring still works
- traceability stays high

### 5. Cross-dataset support retrieval
For external vin93-style cases:

- retrieve support from same vehicle if available
- otherwise retrieve cross-vehicle reference windows
- verify retrieval-backed claims remain low/medium confidence and inferential

### 6. No predictor regression
Confirm that adding retrieval does not change:

- SOH predictor outputs
- uncertainty outputs
- grade/risk computation
- collapse detection

Retrieval is an audit support layer, not a predictor replacement.

## Assumptions and Defaults

- The embedding model is used as a **retrieval/ranking component**, not as a generator and not as the SOH regressor.
- The first implementation should target the audit path and criterion cards only.
- Same-vehicle history is preferred over cross-vehicle support.
- Retrieval must always remain optional and fall back cleanly to the current deterministic audit pipeline.
- The recommended technical references are:
  - model: [`pplx-embed-context-v1-0.6b`](https://huggingface.co/perplexity-ai/pplx-embed-context-v1-0.6b)
  - paper: [`Diffusion-Pretrained Dense and Contextual Embeddings`](https://arxiv.org/abs/2602.11151)

