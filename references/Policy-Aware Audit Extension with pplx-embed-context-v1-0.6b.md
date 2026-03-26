# Policy-Aware Audit Extension with `pplx-embed-context-v1-0.6b`

## Summary

This extension upgrades the current battery audit framework from a purely evidence-traceable technical audit into a **policy-aware, retrieval-supported audit system**.

The goal is **not** to turn the framework into a legal decision engine. The goal is to make **laws, regulations, standards, warranty rules, and regulator guidance** become **retrievable external constraint evidence** that can:

- strengthen `criterion cards`
- detect `compliance gaps`
- improve `boundary-aware audit reporting`
- support refusal or downgrade when legally or procedurally required evidence is missing

The implementation should anchor document indexing on [`perplexity-ai/pplx-embed-context-v1-0.6b`](https://huggingface.co/perplexity-ai/pplx-embed-context-v1-0.6b), which is designed for contextualized document-chunk embeddings and long-document retrieval. Per the model card, contextual embeddings are best used for **document chunks where surrounding context matters**, while the paired non-context model from the same family is preferable for standalone query embeddings. The technical basis is the paper [`Diffusion-Pretrained Dense and Contextual Embeddings`](https://arxiv.org/abs/2602.11151).

This extension must remain **audit-only**:

- it must not change the SOH predictor output
- it must not invent legal conclusions
- it must not replace deterministic Path B claim generation

---

## Key Changes

### 1. Add a policy retrieval layer before criterion-card aggregation

Insert a new retrieval stage between `evidence_package` assembly and criterion-card generation.

The new stage builds a `policy_context` artifact from:

- current audit evidence
- current metadata and missing fields
- audit jurisdiction and scope
- requested decision context
- a corpus of external policy documents

This layer must only retrieve and structure support. It must not generate final conclusions.

Default runtime order:

1. `evidence_package`
2. `policy_query_builder`
3. `policy_retriever`
4. `policy_context`
5. `criterion_cards + compliance gaps`
6. deterministic audit report

### 2. Use `pplx-embed-context-v1-0.6b` for policy document indexing

The policy corpus should be indexed with `pplx-embed-context-v1-0.6b`.

Model-specific integration rules:

- index documents as **ordered chunk lists per document**, not isolated paragraphs
- preserve original section order within each source document
- chunk by clause/section/subsection boundaries where possible
- feed each document to the contextual embedding model as `list[str]` chunks
- store one embedding per chunk, but keep document-level grouping metadata
- compare vectors using **cosine similarity**, because the model card states the embeddings are produced in unnormalized quantized form

Recommended indexing pattern:

- one legal/standard/guidance document = one document group
- one section or subsection = one chunk
- neighboring chunks remain in the same document group so each chunk embedding benefits from surrounding context

This is the core reason to use the contextual model rather than a generic embedding model.

### 3. Use a paired query encoder by default

For user-side or audit-side query text, use a paired query encoder from the same family:

- default: `perplexity-ai/pplx-embed-v1-0.6b` for standalone query text
- required document encoder: `perplexity-ai/pplx-embed-context-v1-0.6b` for indexed policy chunks

Fallback rule if only one model may be deployed:

- allow the context model to encode a single-chunk query document
- mark this as `single-model fallback`
- do not make it the primary retrieval path

This is the cleanest way to integrate `pplx-embed-context-v1-0.6b` while staying aligned with the model card’s intended usage.

### 4. Build an Australian policy corpus with explicit legal metadata

All policy documents must be ingested as structured corpus entries, not raw blobs.

Each chunk must carry at least:

- `doc_id`
- `chunk_id`
- `title`
- `source_url`
- `jurisdiction`
- `issuing_body`
- `document_type`
- `authority_level`
- `effective_date`
- `version_or_revision`
- `section_citation`
- `section_heading`
- `chunk_text`
- `domain_tags`
- `obligation_level`
- `human_review_required`

Recommended `document_type` values:

- `statute`
- `regulation`
- `standard`
- `regulator_guidance`
- `government_program_rule`
- `industry_scheme_rule`
- `product_safety_notice`
- `recall_notice`

Recommended `authority_level` precedence:

1. `statute / regulation`
2. `incorporated standard or mandatory code`
3. `regulator guidance`
4. `government program or eligibility rule`
5. `industry scheme or accreditation rule`
6. `informational guidance`

Recommended initial Australian corpus should start with official sources already identified, especially:

- [Competition and Consumer Act 2010 / Australian Consumer Law](https://www.legislation.gov.au/C2004A00109/2022-07-01/text)
- [ACCC: New and second-hand cars](https://www.accc.gov.au/business/specific-products-and-activities/buying-hiring-and-repairing-cars)
- [Road Vehicle Standards Act 2018](https://www.legislation.gov.au/Series/C2021C00555)
- [Work Health and Safety Act 2011](https://www.legislation.gov.au/C2011A00137)
- [Work Health and Safety Regulations 2011](https://www.legislation.gov.au/F2011L02664)
- [Australian Dangerous Goods Code](https://www.ntc.gov.au/codes-and-guidelines/australian-dangerous-goods-code)
- [Recycling and Waste Reduction Act 2020](https://www.legislation.gov.au/C2020A00119/latest)
- [B-cycle battery stewardship scheme](https://bcycle.com.au/)
- [Cheaper Home Batteries Program eligibility rules](https://www.dcceew.gov.au/energy/programs/cheaper-home-batteries/eligibility-information)
- [Clean Energy Council approved batteries](https://cleanenergycouncil.org.au/industry-programs/products-program/batteries)

### 5. Add a policy router before retrieval

Do not query the full corpus blindly.

Add a `policy_router` that determines which policy domains apply to the current case from the evidence package.

Default domains:

- `consumer_disclosure`
- `warranty_support`
- `battery_safety`
- `transport_and_storage`
- `installation_and_stationary_use`
- `recycling_and_end_of_life`
- `product_recall_and_product_safety`

Routing inputs should include:

- battery context: EV / stationary / unknown
- country/state jurisdiction
- current report completeness
- whether attribution is being used
- whether prognosis is being used
- whether warranty-style language is requested
- whether transport / storage / second-life handling is relevant

This keeps retrieval focused and reduces false policy matches.

### 6. Build policy queries from evidence gaps and decision targets

The retriever should not embed the full report. It should build compact policy queries from structured audit state.

Each policy query should include:

- jurisdiction
- product/battery context
- desired decision type
- critical evidence gaps
- protocol status
- whether the case is in-distribution or degraded

Example query intent:

- “Australia NSW, used vehicle battery health report, balancing metadata missing, attribution unavailable, determine whether warranty-relevant conclusion should be withheld”

The query builder should create one query per relevant criterion/policy domain, not one monolithic query.

### 7. Add a hybrid policy retrieval stack

Use a hybrid retrieval policy, not embeddings alone.

Recommended retrieval pipeline:

1. metadata prefilter by jurisdiction, authority level, and domain
2. semantic retrieval via cosine similarity over contextual chunk embeddings
3. lexical or citation boost for exact terms such as “battery”, “used car”, “warranty”, “lithium-ion”, “transport”, “balancing”
4. rule-based reranking by:
   - authority level
   - recency / in-force status
   - exact jurisdiction match
   - criterion relevance
5. top-k selection per query

Default top-k:

- `same authority family`: top 3
- `all retrieved support`: top 5 per criterion
- only keep hits above threshold

This avoids over-relying on a single nearest-neighbor score.

### 8. Introduce new artifacts: `policy_context` and `compliance_gaps`

Add two first-class artifacts.

#### `policy_context`
Contains retrieved policy support for the current audit.

Minimum fields:

- `query_id`
- `query_text`
- `query_domain`
- `jurisdiction`
- `retrieval_model_query`
- `retrieval_model_document`
- `retrieved_hits`
- `top_policy_hit`
- `retrieval_confidence`
- `retrieval_failures`

Each `retrieved_hit` should include:

- `doc_id`
- `chunk_id`
- `title`
- `source_url`
- `section_citation`
- `document_type`
- `authority_level`
- `similarity_score`
- `support_text`
- `support_role`
- `applies_directly`
- `human_review_required`

#### `compliance_gaps`
Contains missing evidence relative to retrieved external constraints.

Minimum fields:

- `gap_id`
- `gap_type`
- `required_field`
- `current_status`
- `linked_policy_refs`
- `severity`
- `blocks_decision_type`
- `recommended_next_step`

### 9. Extend criterion cards with policy-aware support

Do not replace the current battery-health criterion cards. Extend them.

Add optional policy-aware fields to `CriterionCard`:

- `policy_refs`
- `policy_support_text`
- `policy_authority_level`
- `policy_scope`
- `policy_confidence`
- `compliance_gap_refs`
- `human_review_required`

Policy retrieval should especially enrich these cards:

- `C-PROTO`
- `C-META`
- `C-ATTR`
- `C-PROG`
- `C-ADAPT` if present
- `C-COLLAPSE` if present

Recommended new policy overlay cards:

- `C-COMP-DISCLOSE`
- `C-COMP-WARRANTY`
- `C-COMP-SAFETY`

Judgment rules:

- `PASS` only if required evidence exists and retrieved policy does not block the conclusion
- `DEGRADED` if evidence exists but policy support is partial
- `OUT_OF_SCOPE` if the decision requires human/legal review
- `FAIL` only when a mandatory requirement is clearly unmet and the report is trying to make that blocked conclusion

### 10. Add compliance gap detection as a deterministic layer

Compliance gap detection must be rules-first, not LLM-first.

For each retrieved policy hit:

- map required facts to evidence-package fields
- mark each requirement as:
  - `available`
  - `missing`
  - `ambiguous`
  - `not_applicable`
- generate a deterministic `compliance_gap` if the rule needs evidence that is not present

Example outputs:

- balancing metadata required for warranty-style attribution statement
- BMS software version missing for traceable software-state comparison
- transport/storage compliance determination blocked because hazard classification evidence is unavailable

This turns policy retrieval into something auditable and testable.

### 11. Make the report explicitly boundary-aware

Policy support should not appear as direct fact claims.

Add a new claim type:

- `external_constraint_inference`

Use it only when a claim is supported by retrieved external rule text.

Default semantics:

- `confidence = LOW` or `MEDIUM`
- `applicability = inferential_caveat`
- `out_of_scope = yes` if human/legal review is required
- never `HIGH` unless the same conclusion is also fully supported by local structured evidence

Recommended report additions:

- `Policy Context`
- `Compliance Gaps`
- `Human Review Boundaries`

Example safe language:

- “Retrieved Australian consumer-law guidance indicates that this report should not support a warranty-style attribution conclusion without additional metadata.”
- “A safety-related conclusion is not made because required supporting evidence is incomplete.”
- “The retrieved policy context is advisory and does not constitute a legal determination.”

### 12. Preserve deterministic Path B and forbid automated legal decisions

This extension must not change the core contract of Path B.

Hard rules:

- no free-form legal reasoning in the main claim table
- no automatic warranty eligibility decision
- no automatic compliance certification
- no automatic legal conclusion
- every policy-backed conclusion must remain advisory or bounded unless the rule is purely documentary and fully satisfied

This is the main safeguard against overclaiming.

---

## Public Interfaces / Artifact Changes

### New artifacts

- `policy_context`
- `compliance_gaps`
- optional `policy_corpus_manifest`

### `CriterionCard` additions

- `policy_refs`
- `policy_support_text`
- `policy_authority_level`
- `policy_scope`
- `policy_confidence`
- `compliance_gap_refs`
- `human_review_required`

### New claim type

- `external_constraint_inference`

### Report additions

- `Policy Context`
- `Compliance Gaps`
- `Human Review Boundaries`

### Recommended implementation anchors

- extend [criterion_cards.py](/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/src/batteryclaw/criterion_cards.py)
- extend [audit_agent.py](/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/src/batteryclaw/audit_agent.py)
- keep [reporting.py](/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/src/batteryclaw/reporting.py) compatible as a simplified fallback

A new retrieval module should own corpus indexing, query construction, and retrieval/reranking rather than embedding that logic directly into the audit agent.

---

## Test Plan

### 1. Policy corpus ingestion
Given a set of Australian statutes, guidance pages, and scheme rules:

- chunks preserve section order
- metadata fields are populated
- embeddings are produced per chunk
- corpus manifest records source URL, jurisdiction, and authority level

### 2. Retrieval relevance
Given an audit case with missing balancing metadata and warranty-like decision language:

- retrieval returns consumer/warranty-related Australian policy hits
- unrelated transport/recycling hits are filtered out
- top hits come from the correct jurisdiction and authority class

### 3. Compliance gap detection
Given a policy hit that requires metadata not present in the evidence package:

- a `compliance_gap` is created
- the linked criterion card degrades or moves out-of-scope
- the report states the blocked conclusion clearly

### 4. Boundary-aware report behavior
Given retrieved policy support but incomplete local evidence:

- no direct legal conclusion is made
- the report uses advisory / human-review language
- the claim trace marks the policy-backed statement as `external_constraint_inference`

### 5. Retrieval failure path
Simulate:

- embedding model unavailable
- index unavailable
- no relevant hits

Expected behavior:

- the audit still renders
- `policy_context` marks retrieval unavailable
- no fabricated policy support appears
- the report remains deterministic

### 6. No predictor regression
Confirm that policy retrieval does not alter:

- SOH prediction
- uncertainty outputs
- collapse detection
- predictor ranking

This extension is audit support only.

### 7. Authority precedence
Given conflicting hits from regulator guidance and statute/regulation:

- higher-authority source wins in reranking
- lower-authority source may remain visible as supplemental context only

### 8. Jurisdiction/version filtering
Given outdated or wrong-state documents:

- non-matching jurisdiction hits are filtered or down-ranked
- superseded documents are excluded by default
- report citations reference in-force sources only unless historical comparison is explicitly requested

---

## Assumptions and Defaults

- The policy-aware extension is **Australia-first** in v1.
- Document indexing uses `pplx-embed-context-v1-0.6b`.
- Query encoding uses `pplx-embed-v1-0.6b` by default; single-model fallback is allowed but not preferred.
- External policy hits are advisory evidence unless a deterministic documentary requirement is fully satisfied.
- Same-case local evidence always outranks external policy text for numeric battery-state claims.
- Policy retrieval may strengthen, weaken, or block a criterion-level conclusion, but it never replaces local evidence or the main predictor.
- Human review is mandatory for legal, warranty, liability, and enforcement-facing conclusions.

