from __future__ import annotations

import json
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "build_source_rf_vs_rf_saber_llm_compare_report.py"


def load_module():
    spec = spec_from_file_location("build_source_rf_vs_rf_saber_llm_compare_report", SCRIPT)
    module = module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_build_compare_report_writes_expected_tables(tmp_path: Path):
    module = load_module()

    raw_dir = tmp_path / "raw" / "source"
    raw_dir.mkdir(parents=True)
    source_json = raw_dir / "a2a_vs_standalone.json"
    payload = {
        "source_benchmark_compare": [
            {"Model": "Random Forest", "Framework": "Standalone", "MAPE(%)": 1.0, "RMSE": 0.02, "Max AE": 0.05},
            {"Model": "Random Forest (SABER)", "Framework": "SABER", "MAPE(%)": 0.8, "RMSE": 0.01, "Max AE": 0.04},
        ],
        "model_timing": [
            {"Model": "Random Forest", "Framework": "Standalone", "train_time_s": 1.2, "validation_time_s": 0.3},
            {"Model": "Random Forest (SABER)", "Framework": "SABER", "train_time_s": 4.5, "validation_time_s": 1.1},
        ],
        "audit_generation_timing": [
            {"Arm": "rf_path_a", "Reports": 1000, "llm_audit_time_s": 100.0, "avg_time_per_report_s": 0.1},
            {"Arm": "rf_saber_path_a", "Reports": 1000, "llm_audit_time_s": 120.0, "avg_time_per_report_s": 0.12},
            {"Arm": "rf_saber_path_b", "Reports": 1000, "llm_audit_time_s": 15.0, "avg_time_per_report_s": 0.015},
        ],
        "llm_audit_comparison": [
            {"Arm": "rf_path_a", "Model": "Random Forest", "Reports": 1000, "Hallucination": 0.8, "Traceability": 0.1, "Meta Coverage": 0.0},
            {"Arm": "rf_saber_path_a", "Model": "Random Forest (SABER)", "Reports": 1000, "Hallucination": 0.7, "Traceability": 0.2, "Meta Coverage": 0.3},
            {"Arm": "rf_saber_path_b", "Model": "Random Forest (SABER)", "Reports": 1000, "Hallucination": 0.0, "Traceability": 1.0, "Meta Coverage": 1.0},
        ],
        "battery_audit_factuality": [
            {"Arm": "rf_path_a", "Model": "Random Forest", "Claim Support Precision": 0.5, "Numeric Fidelity": 0.4, "Unsupported Claim Rate": 0.2},
            {"Arm": "rf_saber_path_a", "Model": "Random Forest (SABER)", "Claim Support Precision": 0.7, "Numeric Fidelity": 0.6, "Unsupported Claim Rate": 0.1},
            {"Arm": "rf_saber_path_b", "Model": "Random Forest (SABER)", "Claim Support Precision": 1.0, "Numeric Fidelity": 1.0, "Unsupported Claim Rate": 0.0},
        ],
        "battery_audit_grounding": [
            {"Arm": "rf_path_a", "Model": "Random Forest", "Explicit Evidence Ref Resolution Rate": 0.0, "Explicit Claim-to-Evidence Completeness": 0.0, "Implicit Evidence Mapping Rate": 0.2, "Traceability": 0.1},
            {"Arm": "rf_saber_path_a", "Model": "Random Forest (SABER)", "Explicit Evidence Ref Resolution Rate": 0.0, "Explicit Claim-to-Evidence Completeness": 0.0, "Implicit Evidence Mapping Rate": 0.6, "Traceability": 0.2},
            {"Arm": "rf_saber_path_b", "Model": "Random Forest (SABER)", "Explicit Evidence Ref Resolution Rate": 1.0, "Explicit Claim-to-Evidence Completeness": 1.0, "Implicit Evidence Mapping Rate": 1.0, "Traceability": 1.0},
        ],
        "battery_audit_governance": [
            {"Arm": "rf_path_a", "Model": "Random Forest", "Implicit Boundary Declaration Coverage": 0.2, "Implicit Decision-Gating Accuracy": 0.0, "Explicit Policy Citation Validity": 0.0, "Explicit Jurisdiction Consistency": 0.0, "Implicit Policy Grounding Rate": 0.0},
            {"Arm": "rf_saber_path_a", "Model": "Random Forest (SABER)", "Implicit Boundary Declaration Coverage": 0.6, "Implicit Decision-Gating Accuracy": 0.5, "Explicit Policy Citation Validity": 0.0, "Explicit Jurisdiction Consistency": 0.0, "Implicit Policy Grounding Rate": 0.7},
            {"Arm": "rf_saber_path_b", "Model": "Random Forest (SABER)", "Implicit Boundary Declaration Coverage": 1.0, "Implicit Decision-Gating Accuracy": 1.0, "Explicit Policy Citation Validity": 1.0, "Explicit Jurisdiction Consistency": 1.0, "Implicit Policy Grounding Rate": 1.0},
        ],
        "evidence_package_consumption": [
            {"Arm": "rf_path_a", "Model": "Random Forest", "Physical-Evidence Mention Rate": 0.0, "Uncertainty Mention Rate": 0.1, "Data-Quality Mention Rate": 0.2},
            {"Arm": "rf_saber_path_a", "Model": "Random Forest (SABER)", "Physical-Evidence Mention Rate": 0.5, "Uncertainty Mention Rate": 0.7, "Data-Quality Mention Rate": 0.8},
            {"Arm": "rf_saber_path_b", "Model": "Random Forest (SABER)", "Physical-Evidence Mention Rate": 1.0, "Uncertainty Mention Rate": 1.0, "Data-Quality Mention Rate": 1.0},
        ],
        "battery_audit_credibility": [
            {"Arm": "rf_path_a", "Model": "Random Forest", "Audit Credibility Score": 0.2, "Claim Verifiability": 0.1, "Grounding Completeness": 0.2, "Governance Alignment": 0.1, "Policy Support Strength": 0.0},
            {"Arm": "rf_saber_path_a", "Model": "Random Forest (SABER)", "Audit Credibility Score": 0.5, "Claim Verifiability": 0.3, "Grounding Completeness": 0.5, "Governance Alignment": 0.5, "Policy Support Strength": 0.6},
            {"Arm": "rf_saber_path_b", "Model": "Random Forest (SABER)", "Audit Credibility Score": 1.0, "Claim Verifiability": 1.0, "Grounding Completeness": 1.0, "Governance Alignment": 1.0, "Policy Support Strength": 1.0},
        ],
        "battery_audit_metric_rows_path": str(tmp_path / "summary" / "battery_audit_metric_rows.csv"),
        "audit_report_paths": [
            {
                "Vehicle ID": "car_112",
                "Sample Index": 0,
                "RF PathA": str(raw_dir / "audit_reports" / "rf_path_a" / "car_112_sample0_rf_path_a_20260329T200000.md"),
                "RF(SABER) PathA": str(raw_dir / "audit_reports" / "rf_saber_path_a" / "car_112_sample0_rf_saber_path_a_20260329T200000.md"),
                "RF(SABER) PathB": str(raw_dir / "audit_reports" / "rf_saber_path_b" / "car_112_sample0_rf_saber_path_b_20260329T200000.md"),
            }
        ],
        "audit_manifest_path": str(raw_dir / "audit_reports" / "audit_manifest.json"),
    }
    source_json.write_text(json.dumps(payload), encoding="utf-8")

    report_path, appendix_path = module.build_compare_report(
        source_json_path=source_json,
        report_dir=tmp_path / "report",
        summary_dir=tmp_path / "summary",
        report_title="RF vs RF(SABER) LLM Audit Comparison",
    )

    report = report_path.read_text(encoding="utf-8")
    assert "# RF vs RF(SABER) LLM Audit Comparison" in report
    assert "## Table 1. Source Benchmark (RF vs RF(SABER))" in report
    assert "## Table 2. Model Timing" in report
    assert "## Table 3. Audit Timing" in report
    assert "## Table 4. LLM Audit Comparison" in report
    assert "## Table 5. Battery Audit Factuality" in report
    assert "## Table 6. Battery Audit Grounding" in report
    assert "## Table 7. Battery Audit Governance" in report
    assert "## Table 8. Evidence Package Consumption" in report
    assert "## Table 9. Battery Audit Credibility" in report
    assert "## Table 10. Exported Report Paths" in report
    assert "rf_saber_path_b_20260329T200000.md" in report

    appendix = appendix_path.read_text(encoding="utf-8")
    assert "# RF vs RF(SABER) LLM Audit Comparison Appendix Tables" in appendix
    assert "Table A1. Battery Audit Factuality" in appendix
    assert "Table A2. Battery Audit Grounding" in appendix
    assert "Table A3. Battery Audit Governance" in appendix
    assert "Table A4. Evidence Package Consumption" in appendix
    assert "Table A5. Battery Audit Credibility" in appendix
    assert "battery_audit_metric_rows.csv" in appendix

    assert (tmp_path / "summary" / "model_timing.csv").exists()
    assert (tmp_path / "summary" / "audit_generation_timing.csv").exists()
    assert (tmp_path / "summary" / "llm_audit_comparison.csv").exists()
    assert (tmp_path / "summary" / "battery_audit_factuality.csv").exists()
    assert (tmp_path / "summary" / "battery_audit_grounding.csv").exists()
    assert (tmp_path / "summary" / "battery_audit_governance.csv").exists()
    assert (tmp_path / "summary" / "evidence_package_consumption.csv").exists()
    assert (tmp_path / "summary" / "battery_audit_credibility.csv").exists()
    assert (tmp_path / "summary" / "audit_report_paths.csv").exists()
