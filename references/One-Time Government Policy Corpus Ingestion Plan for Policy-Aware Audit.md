# One-Time Government Policy Corpus Ingestion Plan for Policy-Aware Audit

## Summary

This plan upgrades the current policy-aware audit layer from a hardcoded excerpt corpus into a **one-time crawled, locally stored, citation-grade policy corpus**.

The design assumption is:

- government and regulator documents are fetched **once**
- the fetched corpus is stored locally
- all later audit runs use the local corpus only
- no live crawling happens during report generation

The purpose is to make laws, regulations, standards, and official guidance become **retrievable external constraint evidence** that can strengthen:

- criterion cards
- compliance gap detection
- boundary-aware audit reporting

This remains an **audit-support feature**, not a legal decision engine and not a predictor enhancement.

## Key Changes

### 1. Replace the built-in policy snippets with a one-time corpus build

The current [policy_retrieval.py](/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/src/batteryclaw/policy_retrieval.py) uses a hardcoded `build_australian_corpus()` function.

Replace that with a one-time ingestion workflow:

1. load an allowlisted Australian policy source registry
2. fetch each source once
3. save raw snapshots locally
4. parse and normalize the document content
5. split documents into citation-aware chunks
6. embed the chunks
7. save a persistent local index and manifest
8. use only the saved local index during audit runs

No report-time crawling is allowed.

### 2. Add a source registry for one-time crawling

Create a structured source registry containing only approved official or scheme-relevant sources.

Each source entry must include:

- `source_id`
- `title`
- `source_url`
- `jurisdiction`
- `issuing_body`
- `document_type`
- `authority_level`
- `domain_tags`
- `fetch_mode`
- `canonical`
- `enabled`

Recommended `fetch_mode` values:

- `html_main`
- `pdf_direct`
- `html_then_follow_pdf`
- `manual_seed`

Recommended initial source set:

- `legislation.gov.au`
- `accc.gov.au`
- `productsafety.gov.au`
- `dcceew.gov.au`
- `ntc.gov.au`
- `cleanenergycouncil.org.au`
- `bcycle.com.au`
- selected state government safety / fair trading pages

This registry becomes the only crawler input.

### 3. Persist raw snapshots and normalized documents

The one-time crawler must produce two storage layers.

#### Raw snapshot layer
Store the original fetched content with:

- `source_id`
- `fetch_url`
- `fetched_at`
- `content_type`
- `http_status`
- `sha256`
- `raw_path`

#### Normalized document layer
Store parsed document metadata with:

- `doc_id`
- `source_id`
- `title`
- `source_url`
- `canonical_url`
- `jurisdiction`
- `issuing_body`
- `document_type`
- `authority_level`
- `effective_date`
- `version_or_revision`
- `accessed_at`
- `document_status`
- `plain_text_path`
- `parser_notes`

Recommended `document_status` values:

- `in_force`
- `guidance_current`
- `superseded`
- `unknown`

This is what allows the report to cite not only the file, but also when it was fetched and which version it came from.

### 4. Parse documents into citation-aware chunks

Do not chunk by fixed token count only.

Chunking should preserve policy structure:

- legislation:
  - section / subsection / schedule
- guidance:
  - heading / subheading / paragraph block
- standards and scheme rules:
  - clause / numbered requirement
- recalls and product safety notices:
  - warning / action / affected scope

Each chunk must store:

- `doc_id`
- `chunk_id`
- `section_citation`
- `section_heading`
- `chunk_text`
- `chunk_order`
- `page_or_anchor`
- `domain_tags`
- `obligation_level`
- `human_review_required`

Recommended `obligation_level` values:

- `mandatory`
- `recommended`
- `informational`

### 5. Integrate `pplx-embed-context-v1-0.6b` at indexing time

This model should be used in the one-time corpus build, not during crawling logic and not as the SOH predictor.

#### Document-side embedding
Use `pplx-embed-context-v1-0.6b` to encode **ordered chunk lists from the same document**.

Requirements:

- preserve original chunk order
- generate one embedding per chunk
- keep document grouping intact during contextual encoding
- store embeddings locally with the chunk index
- use cosine similarity at retrieval time

This is the correct integration point for the context model.

#### Query-side embedding
Default query encoder:

- `perplexity-ai/pplx-embed-v1-0.6b`

Fallback if only one model is deployed:

- use `pplx-embed-context-v1-0.6b` for query encoding too
- mark this in metadata as `query_encoder_mode = fallback_context_model`

### 6. Build a local retrieval index and never crawl at runtime

After one-time ingestion, create a persistent local index with:

- chunk metadata
- chunk embeddings
- corpus manifest
- source manifest

All runtime retrieval must:

- load the local index
- build structured policy queries from the evidence package
- retrieve hits from local storage only

Runtime must not:

- fetch websites
- re-download PDFs
- rebuild embeddings unless explicitly requested offline

### 7. Add provenance-rich policy artifacts to the audit pipeline

The runtime retrieval stage must produce:

#### `policy_context`
Fields:

- `query_id`
- `jurisdiction`
- `domains_queried`
- `retrieval_model_query`
- `retrieval_model_document`
- `policy_index_version`
- `generated_at`
- `retrieved_hits`
- `top_policy_hit`
- `retrieval_confidence`
- `retrieval_failures`

Each hit must include:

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
- `effective_date`
- `version_or_revision`
- `accessed_at`

#### `compliance_gaps`
Fields:

- `gap_id`
- `gap_type`
- `required_field`
- `current_status`
- `linked_policy_refs`
- `severity`
- `blocks_decision_type`
- `recommended_next_step`

These artifacts are what make the report suitable for human auditors.

### 8. Extend criterion cards with policy-backed support

Extend `CriterionCard` with optional policy-aware fields:

- `policy_refs`
- `policy_support_text`
- `policy_authority_level`
- `policy_scope`
- `policy_confidence`
- `compliance_gap_refs`
- `human_review_required`

Priority cards to extend first:

- `C-META`
- `C-ATTR`
- `C-PROG`
- `C-PROTO`

Recommended new overlay cards:

- `C-COMP-DISCLOSE`
- `C-COMP-WARRANTY`
- `C-COMP-SAFETY`

These cards should state:

- which external rule applies
- whether the current evidence satisfies it
- what evidence is missing
- whether human review is required

### 9. Extend the audit report with citation-grade external evidence

The report should include or strengthen these sections:

#### `Policy Context`
Must show:

- jurisdiction
- queried domains
- top policy hits
- source link
- section citation
- authority level
- effective/version info
- access/fetch time
- index version

#### `Compliance Gaps`
Must show:

- missing field
- blocked decision type
- linked policy provision
- recommended next step

#### `Human Review Boundaries`
Must explicitly state:

- policy hits are advisory support
- no legal determination is made
- human review is required for warranty, liability, and enforcement-facing conclusions

Recommended claim type:

- `external_constraint_inference`

### 10. Add a one-time corpus build manifest

The corpus build must generate a manifest with:

- `corpus_build_id`
- `built_at`
- `n_sources`
- `n_documents`
- `n_chunks`
- `embedding_model_document`
- `embedding_model_query`
- `jurisdictions`
- `enabled_sources`
- `build_notes`

The audit report should show at least:

- `policy index version`
- `retrieved from corpus built at ...`

This makes the policy evidence auditable by a human reviewer.

### 11. Keep hard boundaries: no automatic legal decisions

This system must only provide:

- retrieved policy evidence
- compliance gap detection
- blocked-decision warnings
- recommended next steps
- human-review boundaries

It must not provide:

- legal determinations
- automated warranty approval or denial
- automated compliance certification
- hidden policy reasoning outside the claim trace

## Public Interfaces / Artifact Changes

### New artifacts

- `policy_source_registry`
- `policy_snapshot_manifest`
- `policy_document_store`
- `policy_chunk_index`
- `policy_corpus_manifest`
- `policy_context`
- `compliance_gaps`

### New reportable provenance fields

- `policy_index_version`
- `policy_generated_at`
- `top_policy_hit.source_url`
- `top_policy_hit.section_citation`
- `top_policy_hit.effective_date`
- `top_policy_hit.version_or_revision`
- `top_policy_hit.accessed_at`

### New claim type

- `external_constraint_inference`

### Recommended implementation anchors

- extend [policy_retrieval.py](/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/src/batteryclaw/policy_retrieval.py)
- extend [audit_agent.py](/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/src/batteryclaw/audit_agent.py)
- extend [criterion_cards.py](/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/src/batteryclaw/criterion_cards.py)

The crawler and one-time corpus builder should live in a dedicated offline module or script, not inside the online audit runtime.

## Test Plan

### 1. One-time crawl success
Given the source registry:

- each enabled source is fetched once
- raw snapshots are saved locally
- normalized document records are created
- no live-fetch dependency remains for later audit runs

### 2. Chunking and citation integrity
Given one legislation page and one guidance page:

- chunks preserve section boundaries
- citations are retained
- chunk order is stable
- chunk text is human-readable

### 3. Embedding and local index build
Given the normalized corpus:

- `pplx-embed-context-v1-0.6b` encodes document chunks
- the local index is saved
- the corpus manifest records model versions and build time

### 4. Runtime retrieval from local corpus only
Given an audit case with missing `bms_software_version`:

- the runtime loads the local corpus
- no network fetch happens
- policy hits are returned with source URL, citation, version, and access time

### 5. Compliance gap detection
Given missing `balancing_state` and `bms_software_version`:

- deterministic compliance gaps are created
- they link to retrieved policy refs
- they block `warranty_attribution`

### 6. Report provenance
Given a policy-enhanced audit report:

- every policy-backed claim resolves to a stored local chunk
- the report shows source URL, citation, version, and access time
- the report identifies the corpus build version

### 7. Fallback behavior
Simulate:

- index missing
- embedding model unavailable
- no relevant hits

Expected:

- the audit still renders
- `policy_context` marks retrieval unavailable
- no fabricated policy support appears

### 8. No predictor regression
Adding this policy corpus pipeline must not change:

- SOH prediction
- uncertainty outputs
- grading logic
- collapse detection

This remains an audit-support extension only.

## Assumptions and Defaults

- Australia is the only supported jurisdiction in v1.
- The crawler runs once to build the initial local corpus.
- Later refreshes, if needed, are explicit offline maintenance actions, not part of normal audit runs.
- Online audit retrieval uses the saved local corpus only.
- Document indexing uses `pplx-embed-context-v1-0.6b`.
- Query encoding uses `pplx-embed-v1-0.6b` by default, with same-model fallback allowed if necessary.
- Policy retrieval output is advisory evidence for human auditors, not a legal determination.
- Human review is always required for warranty, liability, and enforcement-facing conclusions.

