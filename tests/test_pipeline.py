from pathlib import Path
import subprocess
import sys

import pytest

from batteryclaw.ingest import load_liu_csv
from batteryclaw.pipeline import AuditRequest, run_audit_pipeline
from batteryclaw.segments import find_candidate_segments


FIXTURES = Path(__file__).parent / "fixtures"


def test_load_liu_csv_parses_sequence_columns():
    frame = load_liu_csv(FIXTURES / "liu_vehicle_valid.csv")

    assert "batteryvoltage" in frame.columns
    assert "probetemperatures" in frame.columns
    assert frame.loc[1, "batteryvoltage"] == [3.89, 3.90, 3.91, 3.92]
    assert frame.loc[1, "probetemperatures"] == [24.0, 26.0]
    assert frame.loc[0, "totalodometer"] == pytest.approx(52340.0)


def test_find_candidate_segments_returns_one_valid_charging_segment():
    frame = load_liu_csv(FIXTURES / "liu_vehicle_valid.csv")

    segments = find_candidate_segments(frame)

    assert len(segments) == 1
    segment = segments[0]
    assert segment.start_index == 1
    assert segment.end_index == 7
    assert segment.soc_start == pytest.approx(72.0)
    assert segment.soc_end == pytest.approx(100.0)


def test_run_audit_pipeline_writes_evidence_and_report(tmp_path: Path):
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

    result = run_audit_pipeline(request)

    assert result.status == "ok"
    assert result.evidence_path.exists()
    assert result.report_path.exists()
    assert result.path_a_report_path is not None
    assert result.path_b_report_path is not None
    assert result.audit_manifest_path is not None
    assert result.path_a_report_path.exists()
    assert result.path_b_report_path.exists()
    assert result.audit_manifest_path.exists()
    assert (tmp_path / "summary" / "source_audit_admissibility_summary.csv").exists()
    assert (tmp_path / "summary" / "source_conditional_process_credibility_summary.csv").exists()
    assert (tmp_path / "summary" / "credibility_thresholds.csv").exists()

    evidence = result.evidence
    assert evidence["vehicle_id"] == "liu_vehicle_valid"
    assert evidence["ocv_status"] == "fallback_bms_soc"
    assert evidence["soh_estimate"]["value"] > 0
    assert evidence["artifact_hashes"]["evidence_sha256"]
    assert evidence["claim_trace"]
    assert evidence["agent_chain"]["triage_gate"]["decision_status"] == "pass"
    evidence_pkg = evidence["agent_chain"]["computation_agent"]["evidence_package"]
    for key in (
        "prediction_interval",
        "health_grade",
        "risk_label",
        "metadata_availability",
        "protocol_binding",
        "future_band",
        "soh_change_event",
        "mechanism_model_outputs",
    ):
        assert key in evidence_pkg

    report = result.report_path.read_text(encoding="utf-8")
    assert "# Traceable Battery Health Audit Report" in report
    assert "## 1. Vehicle and Scope" in report
    assert "## 10. Detailed Claim Trace" in report
    assert "### Audit Admissibility" in report
    assert "### Process Credibility Summary" in report
    assert "Overall Process Credibility" in report
    assert "Overall Level" in report
    assert "Bottleneck Stage" in report
    assert "Top Reasons" in report
    assert "Triage Credibility Diagnostics" in report
    assert "Perception Credibility Diagnostics" in report
    assert "Computation Credibility Diagnostics" in report
    assert "Audit Credibility Diagnostics" in report
    assert "fallback_bms_soc" not in report

    path_a_report = result.path_a_report_path.read_text(encoding="utf-8")
    path_b_report = result.path_b_report_path.read_text(encoding="utf-8")
    assert path_a_report
    assert path_b_report.startswith("# Traceable Battery Health Audit Report")


def test_run_audit_pipeline_prefers_insufficient_evidence_for_bad_voltage_window(tmp_path: Path):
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

    result = run_audit_pipeline(request)

    assert result.status == "insufficient_evidence"
    assert result.evidence["quality_flags"]
    assert "voltage_window_missing" in result.evidence["quality_flags"]
    assert result.path_b_report_path is not None
    assert result.path_b_report_path.exists()
    report = result.report_path.read_text(encoding="utf-8")
    assert "## 2. Case Status" in report
    assert "### Audit Admissibility" in report
    assert "Audit blocked due to inadmissible evidence." in report
    assert "### Process Credibility Summary" not in report
    assert result.evidence["agent_chain"]["triage_gate"]["decision_status"] == "block"


def test_cli_runs_end_to_end(tmp_path: Path):
    command = [
        sys.executable,
        "-m",
        "batteryclaw.cli",
        str(FIXTURES / "liu_vehicle_valid.csv"),
        "--output-dir",
        str(tmp_path),
    ]

    completed = subprocess.run(
        command,
        check=False,
        capture_output=True,
        text=True,
        cwd=FIXTURES.parent.parent,
    )

    assert completed.returncode == 0
    assert "ok" in completed.stdout
