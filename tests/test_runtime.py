from pathlib import Path

from batteryclaw.runtime import AgentRuntimeRequest, run_agent_runtime


FIXTURES = Path(__file__).parent / "fixtures"


def test_run_agent_runtime_returns_full_stage_contract(tmp_path: Path):
    request = AgentRuntimeRequest(
        dataset_root=FIXTURES,
        vehicle_file=FIXTURES / "liu_vehicle_valid.csv",
        task_type="audit",
        report_mode="audit",
        model_checkpoint=None,
        ocv_table_path=None,
        language="en",
        output_dir=tmp_path,
    )

    result = run_agent_runtime(request)

    assert result.status == "ok"
    assert result.vehicle_id == "liu_vehicle_valid"
    assert result.triage.decision_status == "pass"
    assert result.perception.standardized_soh["capacity_soh"] is not None
    assert result.computation.evidence_package["protocol_binding"]["applicability_status"] == "IN_PROTOCOL"
    assert result.audit.constrained_report.startswith("# Traceable Battery Health Audit Report")
    assert result.path_a_report_text
    assert result.path_b_report_text.startswith("# Traceable Battery Health Audit Report")
    assert result.path_a_report_path is not None and result.path_a_report_path.exists()
    assert result.path_b_report_path is not None and result.path_b_report_path.exists()
    assert result.audit_manifest_path is not None and result.audit_manifest_path.exists()
    assert result.audit_manifest_row is not None
    assert result.evidence["agent_chain"]["triage_gate"]["decision_status"] == "pass"
    assert result.evidence["agent_chain"]["audit_agent"]["comparison"]["path_b_name"] == "constrained_llm"
    assert "audit_admissibility" in result.evidence["agent_chain"]["audit_agent"]
    assert "process_credibility" in result.evidence["agent_chain"]["audit_agent"]
    assert "audit_admissibility" in result.evidence_package
    assert "process_credibility" in result.evidence_package
    assert result.evidence_package["audit_admissibility"]["status"] in {"pass", "restricted", "block"}
    assert result.evidence_package["process_credibility"]["summary"]["evaluable"] is True
    assert result.evidence_package["process_credibility"]["summary"]["overall_level"] in {"HIGH", "MEDIUM", "LOW"}


def test_run_agent_runtime_preserves_blocked_triage_state(tmp_path: Path):
    request = AgentRuntimeRequest(
        dataset_root=FIXTURES,
        vehicle_file=FIXTURES / "liu_vehicle_bad_window.csv",
        task_type="audit",
        report_mode="audit",
        model_checkpoint=None,
        ocv_table_path=None,
        language="en",
        output_dir=tmp_path,
    )

    result = run_agent_runtime(request)

    assert result.status == "insufficient_evidence"
    assert result.triage.decision_status == "block"
    assert result.evidence_package["protocol_binding"]["applicability_status"] == "OUT_OF_PROTOCOL"
    assert result.path_b_report_path is not None and result.path_b_report_path.exists()
    assert result.evidence_package["audit_admissibility"]["status"] == "block"
    assert result.evidence_package["process_credibility"]["summary"]["evaluable"] is False
    assert result.evidence_package["process_credibility"]["summary"]["overall_level"] == "NOT_EVALUABLE"
