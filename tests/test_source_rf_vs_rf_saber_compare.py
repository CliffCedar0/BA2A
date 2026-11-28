from __future__ import annotations

import json
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest

from batteryclaw import audit_agent
from batteryclaw.audit_agent import AuditAgentOutput


ROOT = Path(__file__).resolve().parent.parent
RUNNER_SCRIPT = ROOT / "scripts" / "run_source_rf_vs_rf_saber_llm_compare.py"


def load_runner_module():
    spec = spec_from_file_location("run_source_rf_vs_rf_saber_llm_compare", RUNNER_SCRIPT)
    module = module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def sample_raw_benchmark_input() -> dict:
    return {
        "algorithm_family": "random_forest",
        "capacity_soh": 0.9123,
        "quality_flags": ["high_cell_imbalance"],
        "input_segment_metadata": {
            "vehicle_id": "car_112",
            "assessment_timestamp": "2026-03-29T20:00:00",
        },
        "voltage_window": "[3.82, 3.87] V",
        "temperature_band": "[15, 35] C",
        "observed_peak_temperature": "12.0 C",
        "duration_seconds": 1260.0,
        "soc_delta": 18.2,
        "charge_capacity_ah_proxy": 3.46,
        "odometer_end_km": 85432.0,
        "max_cell_imbalance_v": 0.032,
        "mean_probe_temp_c": 23.1,
        "mean_totalcurrent_a": 41.3,
        "max_totalcurrent_a": 64.2,
    }


def test_llm_unconstrained_report_raw_benchmark_mode_uses_raw_summary(monkeypatch: pytest.MonkeyPatch):
    def fake_generate(system_prompt: str, user_prompt: str) -> str:
        return user_prompt

    monkeypatch.setattr(audit_agent, "_llm_generate", fake_generate)

    report = audit_agent._llm_unconstrained_report(
        sample_raw_benchmark_input(),
        "ok",
        path_a_input_mode="raw_benchmark",
    )

    assert "Benchmark SOH (Random Forest)" in report
    assert "voltage_window: [3.82, 3.87] V" in report
    assert "mean_totalcurrent_a: 41.3" in report
    assert "max_totalcurrent_a: 64.2" in report
    assert "high_cell_imbalance" in report
    assert "dominant_attributed_feature" not in report
    assert "policy_context" not in report
    assert "compliance_gaps" not in report


def test_run_audit_agent_path_a_only_skips_constrained(monkeypatch: pytest.MonkeyPatch):
    def fake_generate(system_prompt: str, user_prompt: str) -> str:
        return "RAW PATH A"

    monkeypatch.setattr(audit_agent, "_llm_generate", fake_generate)

    result = audit_agent.run_audit_agent(
        sample_raw_benchmark_input(),
        vehicle_id="car_112",
        retrieval_enabled=False,
        policy_enabled=False,
        audit_mode="path_b_no_policy",
        path_a_input_mode="raw_benchmark",
        report_kind="path_a_only",
    )

    assert result["unconstrained_report"] == "RAW PATH A"
    assert result["constrained_report"] == ""
    assert result["path_a"]["hallucination_rate"] >= 0.0
    assert result["path_b"] is None


def test_run_comparison_arm_exports_arm_specific_reports_and_manifest(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    module = load_runner_module()
    monkeypatch.setenv("BATTERYCLAW_LLM_BACKEND", "openai")

    def fake_run_audit_agent_runtime(ep, *, vehicle_id, **kwargs):
        return AuditAgentOutput(
            status="ok",
            unconstrained_report=f"PATHA::{vehicle_id}",
            constrained_report=f"PATHB::{vehicle_id}",
            unconstrained_assessment={
                "hallucination_rate": 0.6,
                "evidence_traceability": 0.2,
                "meta_cognitive_declaration_coverage": 0.1,
            },
            constrained_assessment={
                "hallucination_rate": 0.0,
                "evidence_traceability": 1.0,
                "meta_cognitive_declaration_coverage": 1.0,
            },
            comparison={},
            effective_evidence_package=ep,
            audit_mode=kwargs.get("audit_mode", "path_b_full"),
            path_a_input_mode=kwargs.get("path_a_input_mode", "saber_evidence"),
            policy_routing_mode=kwargs.get("policy_routing_mode", "jurisdiction_routed"),
        )

    monkeypatch.setattr(
        "batteryclaw.audit_agent.run_audit_agent_runtime",
        fake_run_audit_agent_runtime,
        raising=True,
    )

    export_dir = tmp_path / "rf_path_a"
    rows, manifest_rows, metric_rows = module.run_comparison_arm(
        arm="rf_path_a",
        evidence_packages=[sample_raw_benchmark_input(), sample_raw_benchmark_input()],
        export_dir=export_dir,
        timestamp="20260329T200000",
        audit_mode="path_b_no_policy",
        path_a_input_mode="raw_benchmark",
        policy_mode="disabled",
        report_kind="path_a_only",
        progress_label="RF PathA (2)",
    )

    assert len(rows) == 2
    assert len(manifest_rows) == 2
    assert len(metric_rows) == 2
    assert rows[0]["arm"] == "rf_path_a"
    assert rows[0]["model"] == "Random Forest"
    assert rows[0]["report_file"].endswith(".md")
    assert Path(rows[0]["report_file"]).read_text() == "PATHA::car_112"
    assert manifest_rows[0]["path_a_input_mode"] == "raw_benchmark"
    assert manifest_rows[0]["policy_mode"] == "disabled"
    assert metric_rows[0]["arm"] == "rf_path_a"
