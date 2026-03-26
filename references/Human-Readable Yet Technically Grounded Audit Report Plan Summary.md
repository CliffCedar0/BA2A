# Human-Readable Yet Technically Grounded Audit Report Plan

## Summary

This revision changes the report goal from:

- a structurally traceable but reviewer-facing technical artifact

to:

- a report that a human can read directly
- while still preserving enough technical detail to justify the conclusion

The core design principle is:

**two-layer communication in one report**

1. a **reader-facing audit narrative** that is easy to understand
2. a **technical evidence layer** that explains how the conclusion was produced

The report should not read like a raw model dump, but it also should not hide the technical basis.

This plan keeps the current deterministic audit core, retrieval support, and policy-aware logic, but reorganizes the output so it is:

- interpretable for humans
- technically defensible
- suitable for paper figures and appendix examples

Recommended implementation anchors:

- [audit_agent.py](/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/src/batteryclaw/audit_agent.py)
- [criterion_cards.py](/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/src/batteryclaw/criterion_cards.py)
- [policy_retrieval.py](/Users/cliffcedar/Desktop/code/Battery_A2A_Framework/src/batteryclaw/policy_retrieval.py)

## Key Changes

### 1. Redesign the report into a dual-layer structure

The report should have two clearly separated layers.

#### Layer A: Human-readable audit interpretation
This is the part a domain user, reviewer, or operator reads first.

It should answer:

- what is the current battery state
- how reliable is that conclusion
- what are the main concerns
- what should be done next
- what is missing or blocked

#### Layer B: Technical basis
This is the part that explains:

- which evidence drove the conclusion
- what the model inferred
- what uncertainty exists
- what policy/protocol constraints apply
- how the claim trace maps to evidence

The report should feel like:

- first page: interpretable audit memo
- later sections: technical support and traceability

### 2. Replace the current `Readable Summary` with a controlled `Interpretation Summary`

The current `Readable Summary` is too free and can introduce factual or causal errors.

Replace it with a deterministic or template-controlled section called:

- `Interpretation Summary`

This section should use plain language, but every sentence must map cleanly to supported evidence.

Recommended content:

- current capacity SOH and health grade
- current confidence level
- whether the case is in protocol or partially out of protocol
- whether the report is complete or degraded
- whether there are blocked conclusions due to missing evidence

Example style:

- `The battery is currently assessed at 93.9% capacity SOH, which corresponds to Grade B under the report grading scheme.`
- `The present-state assessment is usable, but confidence is reduced because the segment is partially outside the reference protocol and some metadata are missing.`
- `This report should not be used for warranty-level attribution because balancing state and BMS software version are unavailable.`

This keeps the report human-readable without letting the LLM improvise.

### 3. Add a short technical rationale under every major conclusion

To make the report directly interpretable but still technical, each major conclusion should include a short `Why this conclusion` line.

Recommended format:

- `Conclusion`
- `Why this conclusion`
- `What limits this conclusion`

Example:

- `Present-state battery health is Grade B.`
- `Why this conclusion: Capacity SOH is 0.939 with a prediction interval of [0.886, 0.992], and the estimate is supported by high data quality.`
- `What limits this conclusion: The segment is partially out of protocol due to elevated peak temperature.`

This is the key change that adds technical detail without making the main body hard to read.

### 4. Introduce a dedicated `Evidence and Technical Basis` section

Instead of forcing readers to infer technical reasoning from the claim table, add a compact technical section in the main body.

Recommended subsections:

- `Prediction Basis`
- `Attribution Basis`
- `Historical / Retrieval Support`
- `Policy and Compliance Basis`
- `Confidence and Uncertainty`

This section should summarize technical details in short bullets, for example:

#### Prediction Basis
- model family
- capacity SOH
- energy SOH
- prediction interval
- uncertainty split

#### Attribution Basis
- top attributed features
- whether attribution is statistical or mechanistic
- attribution confidence

#### Historical / Retrieval Support
- same-vehicle hits vs cross-vehicle hits
- attribution evidence window vs retrieval support distinction

#### Policy and Compliance Basis
- top policy hits
- blocked decision types
- human review requirements

This gives the reader enough technical grounding before they reach the full claim trace.

### 5. Explicitly distinguish three types of support in the report

Right now the report mixes several kinds of evidence too closely.

The revised report should explicitly label:

- `Observed Evidence`
- `Model Evidence`
- `Retrieved Context`
- `Policy Constraint Evidence`

Definitions:

#### Observed Evidence
Direct measured or computed values from the current case.

#### Model Evidence
Predictor outputs, attribution ranking, prognosis, uncertainty.

#### Retrieved Context
Embedding-based historical or cross-vehicle support.

#### Policy Constraint Evidence
Retrieved external rules, regulations, standards, and compliance gaps.

This makes the report easier for humans to interpret because they can see what came from:

- the actual segment
- the model
- retrieval
- external rules

### 6. Clarify the retrieval vs historical-window semantics in plain language

The report should no longer say:

- `No same-vehicle history found`

if another appendix later shows a historical evidence window.

Instead, use explicit wording:

- `No same-vehicle semantic retrieval matches were found.`
- `An attribution evidence window was still available from the model’s internal evidence-ranking process.`

Also add one short explanatory note in the technical section:

- `The attribution evidence window and retrieval context serve different roles: the former supports feature attribution, while the latter supports contextual case comparison.`

This removes the current reader confusion.

### 7. Add a `Case Status` panel near the top

To help human readers interpret the report quickly, add a compact `Case Status` block near the top.

Recommended fields:

- `Case Type: best_case | standard_case | degraded_case`
- `Report Completeness: complete | degraded`
- `Protocol Status: in protocol | partially out of protocol`
- `Decision Use Level: operational | advisory only | not suitable for warranty decision`

This is much easier for a human reader than requiring them to infer the case quality from scattered fields.

### 8. Reframe `Recommended Actions` as decision-oriented guidance

The current action list is useful, but it should be made more obviously tied to evidence gaps and use limits.

Recommended structure:

- `For reassessment`
- `For data collection`
- `For restricted use`
- `For human review`

Example:

- `For reassessment: Re-assess within the next 10 charging events.`
- `For data collection: Obtain BMS software version and balancing-state metadata.`
- `For restricted use: Do not use this report for warranty-facing attribution.`
- `For human review: Manual review is required before any policy or liability-facing conclusion is made.`

This makes the report easier to act on.

### 9. Keep the full technical trace, but move it behind the interpretation layer

The detailed claim trace, appendices, and machine-readable links should remain.
They are important.

But in the report layout they should come **after** the human-facing interpretation and technical-basis sections.

Recommended order:

1. Vehicle and Scope
2. Case Status
3. Interpretation Summary
4. SOH Summary
5. Key Conclusions
6. Evidence and Technical Basis
7. Recommended Actions
8. Audit Confidence and Boundaries
9. Detailed Claim Trace
10. Appendices

This preserves traceability while making the report far easier to read.

### 10. Prepare two paper-facing templates

The report system should explicitly support two final presentation styles.

#### Best-case technical audit
Use for the main paper figure.

Requirements:

- in protocol
- metadata complete
- attribution available
- prognosis available
- strong retrieval or historical support
- no blocking compliance gaps for the intended use

#### Policy-enhanced degraded audit
Use for the paper’s boundary/limitations case study.

Requirements:

- partially out of protocol or metadata-incomplete
- still structurally traceable
- explicit compliance gaps
- explicit decision boundaries
- clear human-review note

The current report belongs in the second class, not the first.

## Public Interfaces / Report Changes

### New top-level report blocks

- `Case Status`
- `Interpretation Summary`
- `Evidence and Technical Basis`

### New summary fields

- `Case Type`
- `Report Completeness`
- `Decision Use Level`

### Clarified support labels

- `Observed Evidence`
- `Model Evidence`
- `Retrieved Context`
- `Policy Constraint Evidence`

### Appendix naming refinement

- `Historical Evidence Window` should be renamed or clarified as:
  - `Attribution Evidence Window`
  - if it is not the same as semantic retrieval support

## Test Plan

### 1. Human readability test
Use a degraded case and ask whether a non-technical reader can answer:

- what is the battery condition
- how reliable is the report
- what is missing
- what should be done next

The first page of the report should make these answers obvious.

### 2. Technical adequacy test
Use the same case and verify that a technical reviewer can still see:

- prediction interval
- uncertainty split
- attributed features
- retrieval support
- policy hits
- compliance gaps

without relying only on appendices.

### 3. Summary safety test
Verify that the interpretation summary:

- contains no arithmetic or factual mistakes
- contains no unsupported causal language
- contains no legal or warranty overclaim

### 4. Retrieval/history clarity test
Use a case with:

- zero same-vehicle retrieval hits
- a valid attribution evidence window

Verify that the report explains the difference clearly and avoids contradiction.

### 5. Paper template classification test
Run both a strong in-protocol case and a degraded policy-aware case.

Verify:

- the strong case is selected as `best-case technical audit`
- the degraded case is selected as `policy-enhanced degraded audit`

## Assumptions and Defaults

- The report must be understandable to human readers before they inspect appendices.
- Technical detail should remain visible in the main body, but in compact form.
- The full claim trace remains the ground-truth audit layer.
- The current report should be retained as a degraded-case example.
- The best-case report should be selected separately and shown as the main showcase.
- If there is a tradeoff between readability and technical fidelity, technical fidelity wins, but the report should still explain itself in plain language.

