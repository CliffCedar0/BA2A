from __future__ import annotations

import json
import os
import time
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from batteryclaw.audit_agent import _llm_constrained_report
from batteryclaw.policy_retrieval import render_authority_level


ROOT = Path(__file__).resolve().parent.parent
A2A_SCRIPT = ROOT / "scripts" / "a2a_vs_standalone.py"


def load_a2a_module():
    env_keys = (
        "BATTERYCLAW_LLM_BACKEND",
        "BATTERYCLAW_LLM_MODEL",
        "OPENAI_API_KEY",
        "OPENAI_BASE_URL",
    )
    previous_env = {key: os.environ.get(key) for key in env_keys}
    spec = spec_from_file_location("a2a_vs_standalone_source_audit_restore", A2A_SCRIPT)
    module = module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    for key, value in previous_env.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value
    return module


def _sample_evidence() -> dict:
    return {
        "capacity_soh": 0.897652,
        "energy_soh": 0.954575,
        "prediction_interval": [0.839872, 0.955432],
        "health_grade": "B",
        "risk_label": "HIGH",
        "algorithm_family": "random_forest",
        "present_state_confidence": "LOW",
        "attribution_confidence": "LOW",
        "prognosis_confidence": "LOW",
        "data_quality_score": 0.9,
        "aleatoric_uncertainty": 0.008234,
        "epistemic_uncertainty": 0.049546,
        "physical_attribution": [],
        "dominant_attributed_feature": {
            "window_id": "W_2019_07_27_01",
            "time_start": "2019-07-27T04:58:12",
            "time_end": "2019-07-27T05:19:22",
            "window_confidence": 1.0,
            "dominant_drivers": [
                {
                    "rank": 1,
                    "feature": "odometer_end_km",
                    "sensitivity_effect_on_soh": -0.023566,
                },
                {
                    "rank": 2,
                    "feature": "max_totalcurrent_a",
                    "sensitivity_effect_on_soh": 0.009396,
                },
            ],
            "sensitivity_contributions": None,
        },
        "future_band": {
            "projected_soh_range": [0.8566, 0.8840],
            "projection_horizon": "next 10 charging events",
        },
        "metadata_availability": {
            "bms_software_version": "unavailable",
            "balancing_state": "unavailable",
        },
        "protocol_binding": {
            "voltage_window": "[3.82, 3.87] V",
            "reference_temperature_band": "[15, 35] C",
            "observed_peak_temperature": "12.0 C",
            "applicability_status": "PARTIALLY_OUT_OF_PROTOCOL",
        },
        "input_segment_metadata": {
            "vehicle_id": "car_112",
            "assessment_timestamp": "2026-03-26T23:27:42.239980",
        },
        "soh_change_event": {
            "previous_soh": 0.8834,
            "current_soh": 0.897652,
            "delta_capacity_soh": 0.0143,
        },
        "mechanism_model_outputs": {
            "internal_resistance_mohm": 2.65,
            "capacity_fade_rate_pct_per_10kkm": -0.6814,
        },
        "retrieval_context": {
            "retrieval_enabled": True,
            "same_vehicle_hits": 5,
            "cross_vehicle_hits": 5,
            "retrieval_confidence": "LOW",
            "top_support_window": {
                "item_id": "hist_112_622",
                "item_type": "historical_window",
                "vehicle_id": 112,
                "segment_id": 622,
                "similarity_score": 0.5275,
                "role": "same_vehicle",
            },
        },
        "policy_context": {
            "jurisdiction": "Australia",
            "domains_queried": ["consumer_disclosure", "warranty_support"],
            "n_total_hits": 5,
            "retrieval_confidence": "MEDIUM",
            "retrieved_hits": [
                {
                    "doc_id": "ACL_2010",
                    "chunk_id": "ACL_2010_s271",
                    "title": "Australian Consumer Law (Competition and Consumer Act 2010, Schedule 2)",
                    "section_citation": "s271",
                    "jurisdiction": "Australia",
                    "version": "N/A",
                    "accessed_at": "2026-03-26",
                    "authority_level": "statute",
                    "human_review_required": True,
                    "similarity_score": 0.52,
                    "support_text": "Section 271 of the Australian Consumer Law provides that if a consumer is entitled to recover damages from a supplier because of a failure to comply with a guarantee under Subdivision A of Division 1...",
                },
                {
                    "doc_id": "ACL_2010",
                    "chunk_id": "ACL_2010_s54",
                    "title": "Australian Consumer Law (Competition and Consumer Act 2010, Schedule 2)",
                    "section_citation": "s54",
                    "jurisdiction": "Australia",
                    "version": "N/A",
                    "accessed_at": "2026-03-26",
                    "authority_level": "statute",
                    "human_review_required": True,
                    "similarity_score": 0.41,
                    "support_text": "Section 54 of the Australian Consumer Law provides that goods supplied to a consumer must be of acceptable quality...",
                },
            ],
            "top_policy_hit": {
                "title": "Australian Consumer Law (Competition and Consumer Act 2010, Schedule 2)",
                "section_citation": "s271",
                "jurisdiction": "Australia",
                "version": "N/A",
                "accessed_at": "2026-03-26",
                "authority_level": "statute",
                "human_review_required": True,
                "similarity_score": 0.52,
                "support_text": "Section 271 of the Australian Consumer Law provides that if a consumer is entitled to recover damages from a supplier because of a failure to comply with a guarantee under Subdivision A of Division 1...",
            },
        },
        "compliance_gaps": [
            {
                "gap_id": "GAP_001",
                "required_field": "bms_software_version",
                "current_status": "unavailable",
                "severity": "MEDIUM",
                "blocks_decision_type": "warranty_attribution",
                "recommended_next_step": "Obtain BMS software version before making warranty-relevant attribution statements.",
                "linked_policy_refs": ["ACL_2010_s271"],
            },
            {
                "gap_id": "GAP_002",
                "required_field": "balancing_state",
                "current_status": "unavailable",
                "severity": "MEDIUM",
                "blocks_decision_type": "warranty_attribution",
                "recommended_next_step": "Obtain cell balancing state data before warranty-level decision making.",
                "linked_policy_refs": ["ACL_2010_s271"],
            },
        ],
        "quality_flags": [],
        "triggered_thresholds": [],
        "process_credibility": {
            "summary": {
                "evaluable": True,
                "overall_score": 0.45,
                "overall_level": "LOW",
                "gating_status": "restricted",
                "bottleneck_stage": "audit",
                "top_reasons": [
                    "audit_grounding_limited",
                    "missing_metadata_with_compliance_gaps",
                    "perception_distribution_support_limited",
                ],
                "profile_version": "unit-test-profile",
            },
            "triage": {
                "score": 0.6,
                "level": "MEDIUM",
                "status": "restricted",
                "subscores": {
                    "segment_admissibility": 1.0,
                    "sequence_integrity": 0.6,
                    "field_validity": 0.6,
                    "metadata_presence": 0.6,
                },
                "reasons": ["quality_flags_present"],
                "evidence_refs": ["triage_gate.details.quality_flags"],
            },
            "perception": {
                "score": 0.4,
                "level": "LOW",
                "status": "restricted",
                "subscores": {
                    "protocol_conformity": 0.6,
                    "sensor_consistency": 0.6,
                    "uncertainty_readiness": 0.8,
                    "distribution_support": 0.2,
                },
                "reasons": ["applicability_support_limited"],
                "evidence_refs": ["protocol_binding", "credibility_features"],
            },
            "computation": {
                "score": 0.45,
                "level": "LOW",
                "status": "restricted",
                "subscores": {
                    "evidence_completeness": 0.8,
                    "uncertainty_consistency": 0.8,
                    "metadata_coverage": 0.2,
                    "attribution_reliability": 0.4,
                },
                "reasons": ["missing_key_metadata", "proxy_heavy_attribution"],
                "evidence_refs": ["metadata_availability", "dominant_attributed_feature"],
            },
            "audit": {
                "score": 0.35,
                "level": "LOW",
                "status": "restricted",
                "subscores": {
                    "claim_grounding": 0.4,
                    "boundary_consistency": 0.6,
                    "policy_consistency": 0.2,
                    "decision_use_consistency": 0.2,
                },
                "reasons": ["manual_review_required"],
                "evidence_refs": ["claim_trace", "policy_context", "compliance_gaps"],
            },
        },
        "audit_admissibility": {
            "status": "restricted",
            "reasons": [
                "quality_flags_present",
                "missing_metadata_with_compliance_gaps",
            ],
            "evidence_refs": [
                "triage_gate.details",
                "metadata_availability",
                "compliance_gaps",
            ],
        },
    }


def _good_reuse_evidence() -> dict:
    evidence = _sample_evidence()
    evidence.update(
        {
            "capacity_soh": 0.9625,
            "energy_soh": 0.971,
            "prediction_interval": [0.941, 0.984],
            "health_grade": "A",
            "risk_label": "LOW",
            "present_state_confidence": "HIGH",
            "attribution_confidence": "MEDIUM",
            "prognosis_confidence": "MEDIUM",
            "aleatoric_uncertainty": 0.006,
            "epistemic_uncertainty": 0.008,
            "quality_flags": [],
            "triggered_thresholds": [],
            "compliance_gaps": [],
            "metadata_availability": {
                "bms_software_version": "v2.1.0",
                "balancing_state": "available",
            },
            "protocol_binding": {
                "voltage_window": "[3.96, 4.02] V",
                "reference_temperature_band": "[15, 35] C",
                "observed_peak_temperature": "26.0 C",
                "applicability_status": "IN_PROTOCOL",
            },
            "audit_admissibility": {
                "status": "pass",
                "reasons": [],
                "evidence_refs": [],
            },
        }
    )
    evidence["process_credibility"] = {
        "summary": {
            "evaluable": True,
            "overall_score": 0.91,
            "overall_level": "HIGH",
            "gating_status": "pass",
            "bottleneck_stage": "audit",
            "top_reasons": [],
            "profile_version": "unit-test-profile",
        },
        "triage": {"score": 0.95, "level": "HIGH", "status": "pass", "subscores": {}, "reasons": [], "evidence_refs": []},
        "perception": {"score": 0.95, "level": "HIGH", "status": "pass", "subscores": {}, "reasons": [], "evidence_refs": []},
        "computation": {"score": 0.95, "level": "HIGH", "status": "pass", "subscores": {}, "reasons": [], "evidence_refs": []},
        "audit": {"score": 0.95, "level": "HIGH", "status": "pass", "subscores": {}, "reasons": [], "evidence_refs": []},
    }
    return evidence


def test_constrained_report_contract_contains_required_sections_and_policy_fields():
    report = _llm_constrained_report(_sample_evidence(), "ok")

    expected_sections = [
        "# Traceable Battery Health Audit Report",
        "## 1. Vehicle and Scope",
        "## 2. Case Status",
        "## 3. Sorting Decision Card",
        "## 4. Interpretation Summary",
        "## 5. SOH Summary",
        "## 6. Key Conclusions",
        "## 7. Evidence and Technical Basis",
        "## 8. Recommended Actions",
        "## 9. Audit Confidence and Boundaries",
        "## 10. Detailed Claim Trace",
        "## Appendix A: Machine-Readable Evidence Links",
        "## Appendix B: Mechanism-Model Details",
        "## Appendix C: Historical Evidence Window",
        "## Appendix D: Retrieval Context",
        "## Appendix E: Policy Context",
        "## Appendix F: Compliance Gaps",
    ]

    last_idx = -1
    for section in expected_sections:
        idx = report.find(section)
        assert idx >= 0, f"missing section: {section}"
        assert idx > last_idx, f"section out of order: {section}"
        last_idx = idx

    for needle in [
        "- Routing Decision: `further test`",
        "- Recommended Pathway: `controlled_testing_queue`",
        "- Output Contract: `result + evidence + risk + responsibility boundary`",
        "**Evidence Package Binding**",
        "- Governance Status: admissibility=`restricted`; credibility=`LOW`; scope boundary=`Partially Out Of Protocol`",
        "**Primary Rationale**",
        "**Missing Evidence / Blocking Factors**",
        "**Required Additional Tests**",
        "### Policy Constraint Evidence",
        "- Policy Source:",
        "- Citation:",
        "- Version:",
        "- Accessed:",
        "- Support level:",
        "- Authority level:",
        "- Human review required:",
        "- Quoted excerpt:",
        "- Audit interpretation:",
        "- Why this matters:",
        "- What limits:",
        "**Why this report is restricted**",
        "### Audit Admissibility",
        "### Process Credibility Summary",
        "- Overall Process Credibility:",
        "- Overall Level:",
        "- Bottleneck Stage:",
        "- Top Reasons:",
        "Triage Credibility Diagnostics",
        "Perception Credibility Diagnostics",
        "Computation Credibility Diagnostics",
        "Audit Credibility Diagnostics",
        "credibility_profile version",
        "- Statistical meaning:",
        "- Operational meaning:",
        "- Proxy-feature caution:",
        "| claim_id | claim_type | text | evidence_refs | confidence | applicability | out_of_scope | support_status |",
    ]:
        assert needle in report

    assert '- Policy wording:' not in report
    assert '- Quoted excerpt: "Section 271 of the Australian Consumer Law provides that if a consumer is entitled' in report
    assert '- Accessed: 2026-03-26' in report
    assert '- Authority level: statute' in report
    assert '- Support level: advisory support only' in report
    assert 'System interpretation (non-authoritative): advisory support only' in report
    assert "Applicability caution:" in report
    assert "Manual review required due to low audit-process credibility." in report
    assert report.count("  - Proxy caution:") == 1
    assert report.count("Policy retrieval metadata is summarized in Appendix E.") == 0


def test_constrained_report_uses_retired_battery_decision_card_vocabulary():
    report = _llm_constrained_report(_sample_evidence(), "ok")

    assert "## 3. Sorting Decision Card" in report
    assert "- Routing Decision: `further test`" in report
    assert "- Output Contract: `result + evidence + risk + responsibility boundary`" in report
    assert "**Evidence Package Binding**" in report
    assert "**Evidence Type Labels**" in report
    assert "`decision_card.routing_decision`" in report
    assert "`capacity_soh`: `derived proxy`" in report
    assert "SOH is treated as evidence, not as the final audit output." in report
    assert "Qualification Decision:" not in report
    assert "Direct Second-Life Use" not in report


def test_reuse_requires_safety_pass_and_high_confidence_evidence():
    report = _llm_constrained_report(_good_reuse_evidence(), "ok")

    assert "- Safety Gate: `pass`" in report
    assert "- Routing Decision: `high-confidence reuse`" in report
    assert "No safety blockers were detected before reuse routing." in report


def test_medium_risk_reuse_is_routed_as_conditional_reuse():
    evidence = _good_reuse_evidence()
    evidence.update(
        {
            "health_grade": "B",
            "risk_label": "MEDIUM",
            "capacity_soh": 0.883,
            "energy_soh": 0.891,
            "prediction_interval": [0.861, 0.905],
        }
    )

    report = _llm_constrained_report(evidence, "ok")

    assert "- Safety Gate: `pass`" in report
    assert "- Routing Decision: `conditional reuse`" in report
    assert "- Routing Decision: `high-confidence reuse`" not in report


def test_safety_gate_intercepts_before_reuse_and_routes_critical_events_to_recycle():
    evidence = _good_reuse_evidence()
    evidence["safety_events"] = [
        {
            "event_type": "thermal_runaway",
            "severity": "HIGH",
            "event_count": 1,
            "evidence_ref": "safety_events[0]",
            "description": "Thermal runaway marker observed in BMS history.",
        }
    ]

    report = _llm_constrained_report(evidence, "ok")

    assert "- Safety Gate: `critical`" in report
    assert "- Routing Decision: `recycle`" in report
    assert "Safety gate has priority over SOH and reuse scoring." in report
    assert "thermal_runaway" in report
    assert "- Routing Decision: `high-confidence reuse`" not in report
    assert "- Routing Decision: `conditional reuse`" not in report


def test_safety_gate_blocks_reuse_for_overcurrent_pending_further_test():
    evidence = _good_reuse_evidence()
    evidence["triggered_thresholds"] = [
        {
            "flag": "overcurrent",
            "observed_value": 92.0,
            "threshold": 80.0,
            "unit": "A",
            "source": "BMS",
        }
    ]

    report = _llm_constrained_report(evidence, "ok")

    assert "- Safety Gate: `intercept`" in report
    assert "- Routing Decision: `further test`" in report
    assert "overcurrent" in report
    assert "- Routing Decision: `high-confidence reuse`" not in report
    assert "- Routing Decision: `conditional reuse`" not in report


def test_blocked_audit_routes_to_audit_failed_not_further_testing():
    evidence = _good_reuse_evidence()
    evidence["audit_admissibility"] = {
        "status": "block",
        "reasons": ["triage_gate_blocked"],
        "evidence_refs": ["triage_gate.details"],
    }
    evidence["process_credibility"]["summary"] = {
        **evidence["process_credibility"]["summary"],
        "evaluable": False,
        "overall_score": None,
        "overall_level": "NOT_EVALUABLE",
        "gating_status": "block",
        "top_reasons": ["triage_gate_blocked"],
    }

    report = _llm_constrained_report(evidence, "insufficient_evidence")

    assert "- Routing Decision: `audit failed`" in report
    assert "Audit blocked due to inadmissible evidence." in report
    assert "- Routing Decision: `further test`" not in report


def test_constrained_report_falls_back_to_non_empty_policy_accessed_and_flags_proxy_caution():
    evidence = _sample_evidence()
    evidence["policy_context"]["accessed_at"] = ""
    evidence["policy_context"]["retrieved_hits"][0]["accessed_at"] = ""
    evidence["policy_context"]["top_policy_hit"]["accessed_at"] = ""

    report = _llm_constrained_report(evidence, "ok")

    assert "- Accessed: " in report
    assert "- Accessed: N/A" not in report
    assert "- Proxy-feature caution: `present`" in report
    assert "- Authority level: statute" in report
    assert "- Authority level: 1" not in report
    assert "System interpretation (non-authoritative): advisory support only" in report


def test_render_authority_level_prefers_readable_legal_labels():
    assert render_authority_level("statute", 1) == "statute"
    assert render_authority_level("regulation", 1) == "regulation"
    assert render_authority_level("standard", 2) == "guidance"
    assert render_authority_level("industry_scheme_rule", 5) == "advisory corpus"


def test_run_llm_audit_exports_path_reports_and_manifest(tmp_path: Path, monkeypatch):
    module = load_a2a_module()

    def fake_run_audit_agent(ep, vid, **kwargs):
        return {
            "vehicle_id": vid,
            "algorithm": "random_forest",
            "audit_mode": kwargs.get("audit_mode", "path_b_full"),
            "policy_routing_mode": kwargs.get("policy_routing_mode", "jurisdiction_routed"),
            "unconstrained_report": f"PATHA::{vid}",
            "constrained_report": f"PATHB::{vid}",
            "path_a": {"hallucination_rate": 0.5, "evidence_traceability": 0.1, "meta_cognitive_declaration_coverage": 0.0},
            "path_b": {"hallucination_rate": 0.0, "evidence_traceability": 1.0, "meta_cognitive_declaration_coverage": 1.0},
        }

    monkeypatch.setattr("batteryclaw.audit_agent.run_audit_agent", fake_run_audit_agent, raising=True)

    evidence_packages = [
        {"input_segment_metadata": {"vehicle_id": "car_001"}},
        {"input_segment_metadata": {"vehicle_id": "car_002"}},
    ]
    export_root = tmp_path / "audit_reports"

    results = module.run_llm_audit(
        evidence_packages,
        n_audit=2,
        retrieval_index=None,
        policy_corpus=None,
        export_root=export_root,
        export_timestamp="20260329T120000",
        progress_label="test audit",
    )

    assert len(results) == 2
    for idx, result in enumerate(results):
        assert result["sample_index"] == idx
        assert Path(result["path_a_report_path"]).exists()
        assert Path(result["path_b_report_path"]).exists()
        assert Path(result["path_a_report_path"]).read_text() == f"PATHA::car_{idx+1:03d}"
        assert Path(result["path_b_report_path"]).read_text() == f"PATHB::car_{idx+1:03d}"

    manifest_path = export_root / "audit_manifest.json"
    assert manifest_path.exists()
    manifest = json.loads(manifest_path.read_text())
    assert len(manifest) == 2
    assert manifest[0]["policy_mode"] == "jurisdiction_routed"
    assert manifest[0]["audit_mode"] == "path_b_full"


def test_run_llm_audit_parallel_workers_preserve_sample_order(tmp_path: Path, monkeypatch):
    module = load_a2a_module()

    def fake_run_audit_agent(ep, vid, **kwargs):
        if vid == "car_001":
            time.sleep(0.05)
        else:
            time.sleep(0.01)
        return {
            "vehicle_id": vid,
            "algorithm": "random_forest",
            "audit_mode": kwargs.get("audit_mode", "path_b_full"),
            "policy_routing_mode": kwargs.get("policy_routing_mode", "jurisdiction_routed"),
            "unconstrained_report": f"PATHA::{vid}",
            "constrained_report": f"PATHB::{vid}",
            "path_a": {"hallucination_rate": 0.5, "evidence_traceability": 0.1, "meta_cognitive_declaration_coverage": 0.0},
            "path_b": {"hallucination_rate": 0.0, "evidence_traceability": 1.0, "meta_cognitive_declaration_coverage": 1.0},
        }

    monkeypatch.setattr("batteryclaw.audit_agent.run_audit_agent", fake_run_audit_agent, raising=True)

    evidence_packages = [
        {"input_segment_metadata": {"vehicle_id": "car_001"}},
        {"input_segment_metadata": {"vehicle_id": "car_002"}},
        {"input_segment_metadata": {"vehicle_id": "car_003"}},
    ]
    export_root = tmp_path / "audit_reports"
    results = module.run_llm_audit(
        evidence_packages,
        n_audit=3,
        export_root=export_root,
        export_timestamp="20260329T120000",
        progress_label="parallel audit",
        max_workers=2,
    )

    assert [row["sample_index"] for row in results] == [0, 1, 2]
    manifest = json.loads((export_root / "audit_manifest.json").read_text())
    assert [row["sample_index"] for row in manifest] == [0, 1, 2]
