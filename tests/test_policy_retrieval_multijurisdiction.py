from __future__ import annotations

import numpy as np

import batteryclaw.policy_retrieval as policy_retrieval
from batteryclaw.policy_retrieval import PolicyChunk, PolicyCorpus, build_policy_context


def _toy_corpus() -> PolicyCorpus:
    corpus = PolicyCorpus()
    corpus.add(
        PolicyChunk(
            doc_id="AU_1",
            chunk_id="AU_1_s1",
            title="Australian Consumer Law Guidance",
            source_url="https://example.au/policy",
            jurisdiction="Australia",
            issuing_body="ACCC",
            document_type="regulator_guidance",
            authority_level=3,
            effective_date="2024-01-01",
            version_or_revision="2024",
            section_citation="s1",
            section_heading="Disclosure",
            chunk_text="Australia consumer law battery disclosure obligations for used EV battery warranty decisions.",
            domain_tags=["consumer_disclosure", "warranty_support"],
        )
    )
    corpus.add(
        PolicyChunk(
            doc_id="CN_1",
            chunk_id="CN_1_s1",
            title="China EV Battery Consumer Guidance",
            source_url="https://example.cn/policy",
            jurisdiction="China",
            issuing_body="MIIT",
            document_type="regulator_guidance",
            authority_level=3,
            effective_date="2025-01-01",
            version_or_revision="2025",
            section_citation="s1",
            section_heading="Disclosure",
            chunk_text="China consumer disclosure obligations for used EV battery warranty and traceability decisions.",
            domain_tags=["consumer_disclosure", "warranty_support"],
        )
    )
    corpus._embeddings = np.array(
        [
            [1.0, 0.0],
            [0.8, 0.6],
        ]
    )
    return corpus


def _toy_evidence() -> dict:
    return {
        "capacity_soh": 0.78,
        "health_grade": "C",
        "quality_flags": [],
        "dominant_attributed_feature": {"feature_name": "charge_curve_slope"},
        "metadata_availability": {
            "bms_software_version": "unavailable",
            "balancing_state": "available",
        },
    }


def test_build_policy_context_routed_filters_to_requested_jurisdiction(monkeypatch):
    monkeypatch.setattr(policy_retrieval, "_encode_query", lambda text: np.array([1.0, 0.0]))
    ctx = build_policy_context(
        _toy_evidence(),
        _toy_corpus(),
        jurisdiction="Australia",
        top_k=5,
        routing_mode="jurisdiction_routed",
    )

    assert ctx["policy_routing_mode"] == "jurisdiction_routed"
    assert ctx["retrieved_hits"]
    assert {hit["jurisdiction"] for hit in ctx["retrieved_hits"]} == {"Australia"}


def test_build_policy_context_mixed_can_return_wrong_jurisdiction_hits(monkeypatch):
    monkeypatch.setattr(policy_retrieval, "_encode_query", lambda text: np.array([1.0, 0.0]))
    ctx = build_policy_context(
        _toy_evidence(),
        _toy_corpus(),
        jurisdiction="Australia",
        top_k=5,
        routing_mode="mixed_corpus_stress",
    )

    assert ctx["policy_routing_mode"] == "mixed_corpus_stress"
    assert ctx["retrieved_hits"]
    assert "China" in {hit["jurisdiction"] for hit in ctx["retrieved_hits"]}
