from pathlib import Path

from batteryclaw.agent_chain import run_agent_chain
from batteryclaw.pipeline import AuditRequest


FIXTURES = Path(__file__).parent / "fixtures"


def test_agent_chain_returns_three_stage_outputs(tmp_path: Path):
    request = AuditRequest(
        dataset_root=FIXTURES,
        vehicle_file=FIXTURES / "liu_vehicle_valid.csv",
        task_type="audit",
        report_mode="audit",
        model_checkpoint=None,
        ocv_table_path=None,
        language="en",
        output_dir=tmp_path,
    )

    result = run_agent_chain(request)

    assert result.perception.standardized_soh["capacity_soh"] > 0
    assert result.perception.standardized_soh["energy_soh"] > 0
    assert "protocol_binding" in result.perception.experiments
    assert result.computation.evidence_package["aleatoric_uncertainty"] is not None
    assert result.computation.evidence_package["epistemic_uncertainty"] is not None
    assert result.audit.constrained_assessment["evidence_traceability"] >= 0.0
    assert result.audit.constrained_assessment["hallucination_rate"] <= 1.0
    assert result.audit.comparison["path_a_name"] == "unconstrained_llm"
    assert result.audit.comparison["path_b_name"] == "constrained_llm"


def test_agent_chain_marks_insufficient_evidence_in_stage_outputs(tmp_path: Path):
    request = AuditRequest(
        dataset_root=FIXTURES,
        vehicle_file=FIXTURES / "liu_vehicle_bad_window.csv",
        task_type="audit",
        report_mode="audit",
        model_checkpoint=None,
        ocv_table_path=None,
        language="en",
        output_dir=tmp_path,
    )

    result = run_agent_chain(request)

    assert result.status == "insufficient_evidence"
    assert result.perception.status == "insufficient_evidence"
    assert "voltage_window_missing" in result.perception.quality_flags
    assert result.computation.evidence_package["data_quality_score"] < 0.5
    assert result.audit.constrained_assessment["meta_cognitive_declaration_coverage"] >= 0.0
