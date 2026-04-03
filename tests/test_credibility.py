from pathlib import Path

from batteryclaw.credibility import (
    credibility_level,
    policy_support_strength_from_similarity,
)
from batteryclaw.credibility_profile import (
    build_credibility_profile_from_feature_rows,
    save_credibility_profile,
)
from batteryclaw.runtime import AgentRuntimeRequest, run_agent_runtime


FIXTURES = Path(__file__).parent / "fixtures"


def _sample_feature_rows() -> list[dict[str, float]]:
    return [
        {
            "mean_probe_temp_c": 25.0,
            "max_totalcurrent_a": 22.0,
            "mean_totalcurrent_a": 18.0,
            "soc_start": 70.0,
            "soc_end": 100.0,
            "charge_capacity_ah_proxy": 0.62,
            "max_cell_imbalance_v": 0.015,
            "voltage_span_v": 0.11,
            "temp_span_c": 2.2,
            "odometer_end_km": 52000.0,
        },
        {
            "mean_probe_temp_c": 25.6,
            "max_totalcurrent_a": 23.0,
            "mean_totalcurrent_a": 18.5,
            "soc_start": 69.0,
            "soc_end": 100.0,
            "charge_capacity_ah_proxy": 0.64,
            "max_cell_imbalance_v": 0.014,
            "voltage_span_v": 0.115,
            "temp_span_c": 2.4,
            "odometer_end_km": 54000.0,
        },
        {
            "mean_probe_temp_c": 24.8,
            "max_totalcurrent_a": 21.5,
            "mean_totalcurrent_a": 17.8,
            "soc_start": 71.0,
            "soc_end": 99.0,
            "charge_capacity_ah_proxy": 0.60,
            "max_cell_imbalance_v": 0.016,
            "voltage_span_v": 0.108,
            "temp_span_c": 2.1,
            "odometer_end_km": 51000.0,
        },
    ]


def test_runtime_emits_process_credibility_and_profile_diagnostics(tmp_path: Path):
    profile_path = tmp_path / "credibility_profile.json"
    save_credibility_profile(
        build_credibility_profile_from_feature_rows(_sample_feature_rows(), profile_version="test-v1"),
        profile_path,
    )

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
            credibility_profile_path=profile_path,
        )
    )

    admissibility = result.evidence_package["audit_admissibility"]
    process = result.evidence_package["process_credibility"]
    assert set(admissibility) == {"status", "reasons", "evidence_refs"}
    assert admissibility["status"] in {"pass", "restricted", "block"}
    assert set(process) == {"summary", "triage", "perception", "computation", "audit"}
    summary = process["summary"]
    assert summary["evaluable"] is True
    assert 0.0 <= summary["overall_score"] <= 1.0
    assert summary["overall_level"] in {"HIGH", "MEDIUM", "LOW"}
    assert summary["gating_status"] in {"pass", "restricted"}
    assert summary["bottleneck_stage"] in {"perception", "computation", "audit"}
    assert len(summary["top_reasons"]) <= 3
    assert summary["profile_version"] == "test-v1"
    assert process["triage"]["status"] in {"pass", "restricted", "block"}
    assert set(process["perception"]["subscores"]) == {
        "protocol_conformity",
        "sensor_consistency",
        "uncertainty_readiness",
        "distribution_support",
    }
    assert "evidence_refs" in process["audit"]


def test_blocked_triage_yields_blocked_process_credibility(tmp_path: Path):
    profile_path = tmp_path / "credibility_profile.json"
    save_credibility_profile(
        build_credibility_profile_from_feature_rows(_sample_feature_rows(), profile_version="test-v1"),
        profile_path,
    )
    result = run_agent_runtime(
        AgentRuntimeRequest(
            dataset_root=FIXTURES,
            vehicle_file=FIXTURES / "liu_vehicle_bad_window.csv",
            task_type="audit",
            report_mode="audit",
            model_checkpoint=None,
            ocv_table_path=None,
            language="en",
            output_dir=tmp_path,
            credibility_profile_path=profile_path,
            strict=False,
        )
    )

    admissibility = result.evidence_package["audit_admissibility"]
    process = result.evidence_package["process_credibility"]
    assert admissibility["status"] == "block"
    assert process["triage"]["score"] == 0.0
    assert process["summary"]["evaluable"] is False
    assert process["summary"]["overall_score"] is None
    assert process["summary"]["overall_level"] == "NOT_EVALUABLE"
    assert process["summary"]["gating_status"] == "block"


def test_missing_profile_degrades_distribution_support_but_does_not_crash(tmp_path: Path):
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

    process = result.evidence_package["process_credibility"]
    assert process["summary"]["profile_version"] is None
    assert process["perception"]["subscores"]["distribution_support"] == 0.6
    assert "credibility_profile_missing" in process["perception"]["reasons"]


def test_similarity_maps_to_policy_support_strength():
    assert policy_support_strength_from_similarity(0.8) == ("direct policy support", 1.0)
    assert policy_support_strength_from_similarity(0.6) == ("advisory support only", 0.6)
    assert policy_support_strength_from_similarity(0.4) == ("retrieved context only", 0.3)
    assert policy_support_strength_from_similarity(None) == ("none", 0.0)


def test_credibility_level_mapping():
    assert credibility_level(0.9) == "HIGH"
    assert credibility_level(0.6) == "MEDIUM"
    assert credibility_level(0.1) == "LOW"
    assert credibility_level(0.0) == "BLOCKED"
