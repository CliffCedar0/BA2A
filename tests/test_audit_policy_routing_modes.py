from __future__ import annotations

from batteryclaw import audit_agent


def test_run_audit_agent_path_b_no_policy_skips_policy_skill(monkeypatch):
    calls = {"policy": 0}

    def fail_policy(*args, **kwargs):
        calls["policy"] += 1
        raise AssertionError("policy skill should not run for path_b_no_policy")

    monkeypatch.setattr(
        "batteryclaw.policy_retrieval.run_policy_constraint_skill",
        fail_policy,
        raising=True,
    )
    monkeypatch.setattr(audit_agent, "_llm_unconstrained_report", lambda ep, status: "A")
    monkeypatch.setattr(audit_agent, "_llm_constrained_report", lambda ep, status: "B")
    monkeypatch.setattr(
        audit_agent,
        "_assess_report",
        lambda report, ep, constrained=False: {
            "hallucination_rate": 0.5 if not constrained else 0.0,
            "evidence_traceability": 0.1 if not constrained else 1.0,
            "meta_cognitive_declaration_coverage": 0.0 if not constrained else 1.0,
        },
    )

    result = audit_agent.run_audit_agent(
        {"algorithm_family": "random_forest", "quality_flags": []},
        vehicle_id="car_1",
        retrieval_enabled=False,
        policy_enabled=True,
        policy_corpus=object(),
        audit_mode="path_b_no_policy",
    )

    assert result["audit_mode"] == "path_b_no_policy"
    assert result["policy_enabled_effective"] is False
    assert calls["policy"] == 0


def test_run_audit_agent_full_mode_passes_policy_routing_and_returns_gold(monkeypatch):
    def fake_policy(ep, policy_corpus, jurisdiction, top_k=3, routing_mode="jurisdiction_routed"):
        return (
            {
                "jurisdiction": jurisdiction,
                "policy_routing_mode": routing_mode,
                "retrieved_hits": [
                    {
                        "title": "Australian Consumer Law Guidance",
                        "section_citation": "s1",
                        "jurisdiction": "Australia",
                    }
                ],
                "top_policy_hit": {
                    "title": "Australian Consumer Law Guidance",
                    "section_citation": "s1",
                    "jurisdiction": "Australia",
                },
                "n_total_hits": 1,
            },
            [
                {
                    "gap_id": "GAP_001",
                    "required_field": "bms_software_version",
                    "blocks_decision_type": "warranty_attribution",
                }
            ],
        )

    monkeypatch.setattr(
        "batteryclaw.policy_retrieval.run_policy_constraint_skill",
        fake_policy,
        raising=True,
    )
    monkeypatch.setattr(audit_agent, "_llm_unconstrained_report", lambda ep, status: "A")
    monkeypatch.setattr(
        audit_agent,
        "_llm_constrained_report",
        lambda ep, status: "## 2. Case Status\n- Decision Use Level: `not suitable for deployment decision`\n",
    )
    monkeypatch.setattr(
        audit_agent,
        "_assess_report",
        lambda report, ep, constrained=False: {
            "hallucination_rate": 0.5 if not constrained else 0.0,
            "evidence_traceability": 0.1 if not constrained else 1.0,
            "meta_cognitive_declaration_coverage": 0.0 if not constrained else 1.0,
        },
    )

    result = audit_agent.run_audit_agent(
        {
            "algorithm_family": "random_forest",
            "quality_flags": [],
            "metadata_availability": {
                "bms_software_version": "unavailable",
                "balancing_state": "unavailable",
            },
            "protocol_binding": {"applicability_status": "IN_PROTOCOL"},
            "health_grade": "A",
            "present_state_confidence": "HIGH",
        },
        vehicle_id="car_1",
        retrieval_enabled=False,
        policy_enabled=True,
        policy_corpus=object(),
        audit_mode="path_b_full",
        policy_routing_mode="mixed_corpus_stress",
    )

    assert result["policy_enabled_effective"] is True
    assert result["policy_routing_mode"] == "mixed_corpus_stress"
    assert result["policy_eval_gold"]["requested_jurisdiction"] == "Australia"
    assert result["policy_eval_gold"]["retrieved_hits"][0]["jurisdiction"] == "Australia"
    assert result["policy_eval_gold"]["decision_use_expected"] == "not suitable for deployment decision"
