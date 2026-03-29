from __future__ import annotations

import json
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "build_source_audit_restore_report.py"


def load_module():
    spec = spec_from_file_location("build_source_audit_restore_report", SCRIPT)
    module = module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_build_source_audit_restore_report_writes_md_and_csv(tmp_path: Path):
    module = load_module()

    raw_dir = tmp_path / "raw" / "source"
    raw_dir.mkdir(parents=True)
    source_json = raw_dir / "a2a_vs_standalone.json"

    payload = {
        "rq1_standalone": {
            "Random Forest": {"MAPE_%": 1.0, "RMSE": 0.02, "Max_AE": 0.05},
        },
        "rq1_saber": {
            "Random Forest (SABER)": {"MAPE_%": 0.8, "RMSE": 0.01, "Max_AE": 0.04},
        },
        "timing_summary": {
            "train_time_s": 10.0,
            "validation_time_s": 5.0,
            "audit_time_s": 20.0,
            "total_time_s": 35.0,
        },
        "full_source_audit_summary": {
            "model": "Random Forest (SABER)",
            "reports": 1000,
            "path_a": {"hallucination_rate": 0.8, "evidence_traceability": 0.1, "meta_cognitive_declaration_coverage": 0.0},
            "path_b": {"hallucination_rate": 0.0, "evidence_traceability": 1.0, "meta_cognitive_declaration_coverage": 1.0},
        },
        "full_source_audit_manifest_path": str(raw_dir / "audit_reports" / "audit_manifest.json"),
        "full_source_audit_paths": [
            {
                "vehicle_id": "car_112",
                "sample_index": 0,
                "path_a_report_path": str(raw_dir / "audit_reports" / "path_a" / "car_112_sample0_PathA_20260329T120000.md"),
                "path_b_report_path": str(raw_dir / "audit_reports" / "path_b" / "car_112_sample0_PathB_20260329T120000.md"),
            }
        ],
    }
    source_json.write_text(json.dumps(payload), encoding="utf-8")

    report_path, appendix_path = module.build_source_audit_restore_report(
        source_json_path=source_json,
        report_dir=tmp_path / "report",
        summary_dir=tmp_path / "summary",
        report_title="Source-1000 Audit Restore Report",
    )

    report = report_path.read_text(encoding="utf-8")
    assert "# Source-1000 Audit Restore Report" in report
    assert "## Table 1. Source Benchmark (Lu -> Lu Test)" in report
    assert "## Table 2. Timing Summary" in report
    assert "## Table 3. Source Audit Quality (RF (SABER), full 1000-sample export)" in report
    assert "## Table 4. Source Audit Report Paths" in report
    assert "car_112_sample0_PathB_20260329T120000.md" in report

    appendix = appendix_path.read_text(encoding="utf-8")
    assert "# Source-1000 Audit Restore Appendix Tables" in appendix

    assert (tmp_path / "summary" / "source_audit_summary.csv").exists()
    assert (tmp_path / "summary" / "source_audit_paths.csv").exists()
