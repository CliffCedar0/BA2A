from __future__ import annotations

import json
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from batteryclaw.audit_agent import _llm_constrained_report


ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "recompute_source_rf_vs_rf_saber_validation.py"


def load_module():
    spec = spec_from_file_location("recompute_source_rf_vs_rf_saber_validation", SCRIPT)
    module = module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _sample_saber_evidence() -> dict:
    return {
        "schema_version": "batteryclaw-evidence-v1",
        "algorithm_family": "random_forest",
        "capacity_soh": 0.856431,
        "energy_soh": 0.989376,
        "prediction_interval": [0.813455, 0.899407],
        "health_grade": "B",
        "risk_label": "MEDIUM",
        "present_state_confidence": "MEDIUM",
        "attribution_confidence": "MEDIUM",
        "prognosis_confidence": "LOW",
        "aleatoric_uncertainty": 0.022136,
        "epistemic_uncertainty": 0.02084,
        "quality_flags": [],
        "data_quality_score": 0.91,
        "physical_attribution": [{"rank": 1, "feature": "charge_capacity_ah_proxy", "importance": 0.355}],
        "dominant_attributed_feature": {
            "dominant_drivers": [
                {"rank": 1, "feature": "capacity_decay_rate", "sensitivity_effect_on_soh": 0.022247},
                {"rank": 2, "feature": "odometer_end_km", "sensitivity_effect_on_soh": 0.010836},
            ],
            "sensitivity_contributions": None,
        },
        "mechanism_model_outputs": {
            "internal_resistance_mohm": 1.31,
            "capacity_fade_rate_pct_per_10kkm": -0.6814,
        },
        "metadata_availability": {
            "bms_software_version": "unavailable",
            "balancing_state": "unavailable",
        },
        "protocol_binding": {
            "voltage_window": "[3.96, 4.02] V",
            "reference_temperature_band": "[15, 35] C",
            "observed_peak_temperature": "24.0 C",
            "applicability_status": "IN_PROTOCOL",
        },
        "input_segment_metadata": {
            "vehicle_id": "car_5",
            "assessment_timestamp": "2026-03-29T21:55:52.824723",
        },
        "policy_context": {
            "jurisdiction": "Australia",
            "retrieved_hits": [
                {
                    "doc_id": "ACL_2010",
                    "chunk_id": "ACL_2010_s56",
                    "title": "Australian Consumer Law (Competition and Consumer Act 2010, Schedule 2)",
                    "section_citation": "s56",
                    "jurisdiction": "Australia",
                    "version": "N/A",
                    "accessed_at": "2026-03-29",
                    "support_text": "If goods are supplied by description, there is a guarantee that the goods correspond with the description.",
                }
            ],
            "top_policy_hit": {
                "title": "Australian Consumer Law (Competition and Consumer Act 2010, Schedule 2)",
                "section_citation": "s56",
                "jurisdiction": "Australia",
                "version": "N/A",
                "accessed_at": "2026-03-29",
                "support_text": "If goods are supplied by description, there is a guarantee that the goods correspond with the description.",
            },
        },
        "compliance_gaps": [
            {
                "gap_id": "GAP_001",
                "required_field": "bms_software_version",
                "current_status": "unavailable",
                "severity": "MEDIUM",
                "blocks_decision_type": "warranty_attribution",
                "recommended_next_step": "Obtain BMS software version.",
            }
        ],
    }


def _sample_raw_benchmark_input() -> dict:
    return {
        "algorithm_family": "random_forest",
        "capacity_soh": 0.928518,
        "quality_flags": [],
        "voltage_window": "[3.96, 4.02] V",
        "temperature_band": "[22.0, 26.0] C",
        "observed_peak_temperature": "26.0 C",
        "duration_seconds": 1270.0,
        "soc_delta": 3.93,
        "charge_capacity_ah_proxy": 5.8167,
        "odometer_end_km": 76188.5,
        "max_cell_imbalance_v": 0.024,
        "mean_probe_temp_c": 24.0,
        "mean_totalcurrent_a": 16.49,
        "max_totalcurrent_a": 16.8,
        "input_segment_metadata": {
            "vehicle_id": "car_5",
            "assessment_timestamp": "2026-03-29T21:55:51",
        },
    }


def test_recompute_validation_reuses_existing_reports_and_writes_v2_payload(tmp_path: Path, monkeypatch):
    module = load_module()

    input_dir = tmp_path / "source10_old"
    report_dir = input_dir / "raw" / "source" / "audit_reports"
    for arm in ["rf_path_a", "rf_saber_path_a", "rf_saber_path_b"]:
        (report_dir / arm).mkdir(parents=True, exist_ok=True)

    raw_report = report_dir / "rf_path_a" / "car_5_sample0_rf_path_a.md"
    raw_report.write_text("Capacity SoH is currently at 0.928518.\nVoltage window: [3.96V - 4.02V]\nPeak Observed: 26.0 C", encoding="utf-8")

    saber_a_report = report_dir / "rf_saber_path_a" / "car_5_sample0_rf_saber_path_a.md"
    saber_a_report.write_text(
        'Capacity SoH is currently at 0.856431.\nThe prediction intervals for capacity SoH are [0.813455, 0.899407].\nThe battery receives a grade "B".\nEnsure that all disclosures comply with Australian Consumer Law (Competition and Consumer Act 2010, Schedule 2), section s56.',
        encoding="utf-8",
    )

    saber_evidence = _sample_saber_evidence()
    saber_b_report = report_dir / "rf_saber_path_b" / "car_5_sample0_rf_saber_path_b.md"
    saber_b_report.write_text(_llm_constrained_report(saber_evidence, "ok"), encoding="utf-8")

    manifest = [
        {"sample_index": 0, "vehicle_id": "car_5", "model": "Random Forest", "arm": "rf_path_a", "audit_mode": "path_b_no_policy", "path_a_input_mode": "raw_benchmark", "policy_mode": "disabled", "report_file": str(raw_report), "status": "ok"},
        {"sample_index": 0, "vehicle_id": "car_5", "model": "Random Forest (SABER)", "arm": "rf_saber_path_a", "audit_mode": "path_b_full", "path_a_input_mode": "saber_evidence", "policy_mode": "AU-only routed", "report_file": str(saber_a_report), "status": "ok"},
        {"sample_index": 0, "vehicle_id": "car_5", "model": "Random Forest (SABER)", "arm": "rf_saber_path_b", "audit_mode": "path_b_full", "path_a_input_mode": "saber_evidence", "policy_mode": "AU-only routed", "report_file": str(saber_b_report), "status": "ok"},
    ]
    (input_dir / "raw" / "source" / "audit_reports" / "audit_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    old_payload = {
        "source_benchmark_compare": [{"Model": "Random Forest", "Framework": "Standalone", "MAPE(%)": 1.0, "RMSE": 0.02, "Max AE": 0.03}],
        "model_timing": [{"Model": "Random Forest", "Framework": "Standalone", "train_time_s": 1.0, "validation_time_s": 0.1}],
        "audit_generation_timing": [{"Arm": "rf_path_a", "Reports": 1, "llm_audit_time_s": 10.0, "avg_time_per_report_s": 10.0}],
        "llm_audit_comparison": [{"Arm": "rf_path_a", "Model": "Random Forest", "Reports": 1, "Hallucination": 0.5, "Traceability": 0.1, "Meta Coverage": 0.0}],
        "audit_report_paths": [{"Vehicle ID": "car_5", "Sample Index": 0, "RF PathA": str(raw_report), "RF(SABER) PathA": str(saber_a_report), "RF(SABER) PathB": str(saber_b_report)}],
        "audit_manifest_path": str(input_dir / "raw" / "source" / "audit_reports" / "audit_manifest.json"),
    }
    (input_dir / "raw" / "source").mkdir(parents=True, exist_ok=True)
    (input_dir / "raw" / "source" / "a2a_vs_standalone.json").write_text(json.dumps(old_payload), encoding="utf-8")

    monkeypatch.setattr(module, "_rebuild_inputs", lambda n: ([{"car": 5}], [_sample_raw_benchmark_input()], [_sample_saber_evidence()]))
    monkeypatch.setattr(module, "_enrich_saber_evidence", lambda records, saber_evidence_all, sample_indices: {0: _sample_saber_evidence()})

    output_dir = tmp_path / "source10_v2"
    module.recompute_validation(input_dir, output_dir)

    new_payload = json.loads((output_dir / "raw" / "source" / "a2a_vs_standalone.json").read_text())
    assert "battery_audit_factuality" in new_payload
    assert "battery_audit_grounding" in new_payload
    assert "battery_audit_governance" in new_payload
    assert "evidence_package_consumption" in new_payload
    assert len(new_payload["battery_audit_metric_rows"]) == 3
    assert (output_dir / "report" / "experiment_report.md").exists()
    assert (output_dir / "summary" / "battery_audit_metric_rows.csv").exists()
