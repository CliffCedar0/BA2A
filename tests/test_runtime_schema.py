from pathlib import Path

from batteryclaw.runtime import AgentRuntimeRequest, run_agent_runtime


FIXTURES = Path(__file__).parent / "fixtures"


def test_runtime_effective_evidence_package_keeps_formal_schema_fields(tmp_path: Path):
    result = run_agent_runtime(
        AgentRuntimeRequest(
            dataset_root=FIXTURES,
            vehicle_file=FIXTURES / "liu_vehicle_valid.csv",
            task_type="audit",
            report_mode="audit",
            model_checkpoint=None,
            ocv_table_path=None,
            language="en",
            output_dir=tmp_path,
        )
    )

    effective = result.audit.effective_evidence_package

    for key in (
        "aleatoric_uncertainty",
        "epistemic_uncertainty",
        "prediction_interval",
        "health_grade",
        "risk_label",
        "metadata_availability",
        "protocol_binding",
        "future_band",
        "soh_change_event",
        "mechanism_model_outputs",
        "retrieval_context",
        "policy_context",
        "compliance_gaps",
        "audit_admissibility",
        "process_credibility",
        "decision_card",
    ):
        assert key in effective

    assert effective["metadata_availability"]["bms_software_version"] == "unavailable"
    assert effective["protocol_binding"]["protocol_id"] == "liu-bound-window-v1"
    assert isinstance(effective["compliance_gaps"], list)
    assert "top_feature_type" in effective["dominant_attributed_feature"]
    assert "second_feature_type" in effective["dominant_attributed_feature"]
    assert "status" in effective["audit_admissibility"]
    assert "reasons" in effective["audit_admissibility"]
    assert "evidence_refs" in effective["audit_admissibility"]
    assert "summary" in effective["process_credibility"]
    assert "triage" in effective["process_credibility"]
    assert "perception" in effective["process_credibility"]
    assert "computation" in effective["process_credibility"]
    assert "audit" in effective["process_credibility"]
    assert effective["decision_card"]["routing_decision"] in {
        "high-confidence reuse",
        "conditional reuse",
        "further test",
        "recycle",
        "audit failed",
    }
    assert effective["decision_card"]["safety_gate"]["status"] in {"pass", "intercept", "critical"}
    assert effective["decision_card"]["output_contract"] == "result + evidence + risk + responsibility boundary"
    assert {
        binding["evidence_type"] for binding in effective["decision_card"]["evidence_type_bindings"]
    } >= {"direct_measurement", "derived_proxy"}


def test_runtime_manifest_row_keeps_core_export_fields(tmp_path: Path):
    result = run_agent_runtime(
        AgentRuntimeRequest(
            dataset_root=FIXTURES,
            vehicle_file=FIXTURES / "liu_vehicle_valid.csv",
            task_type="audit",
            report_mode="audit",
            model_checkpoint=None,
            ocv_table_path=None,
            language="en",
            output_dir=tmp_path,
            audit_mode="path_b_full",
            policy_routing_mode="jurisdiction_routed",
            path_a_input_mode="saber_evidence",
        )
    )

    row = result.audit_manifest_row
    assert row is not None
    for key in (
        "vehicle_id",
        "sample_index",
        "path_a_file",
        "path_b_file",
        "audit_mode",
        "path_a_input_mode",
        "policy_mode",
        "status",
    ):
        assert key in row
