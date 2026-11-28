from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from batteryclaw.liu_vin93_preprocessing import (
    REQUIRED_COLUMNS,
    build_audit_cases_from_cycles,
    build_battery_feature_profiles,
    build_benchmark_labels,
    build_conflict_injection_specs,
    build_event_evidence,
    build_factory_document_evidence,
    build_final_evidence_packages,
    build_llm_consistency_check_package,
    build_physical_profiles,
    build_rule_flags_and_conflict_candidates,
    build_source_documents,
    build_synthetic_document_claims,
    clean_chunk,
    extract_charge_stress_events,
    extract_completed_cycles,
    preprocess_vin93,
    run_auditbench_llm_consistency,
    run_llm_consistency_review,
)
from apps.liu_vin93_dashboard import add_visual_diagnostics, best_cycle_default_index


def _voltage_seq(value: float = 3.95, count: int = 96) -> str:
    return "~".join(f"{value + (idx % 4) * 0.001:.3f}" for idx in range(count))


def _temp_seq(value: float = 24.0, count: int = 32) -> str:
    return "~".join(f"{value + (idx % 3):.1f}" for idx in range(count))


def _row(
    idx: int,
    *,
    terminaltime: float,
    soc: float,
    chargestatus: int,
    totalcurrent: float,
    totalvoltage: float = 380.0,
    minv: float = 3.90,
    maxv: float = 4.05,
    speed: float = 0.0,
    odometer: float = 100.0,
    mint: float = 22.0,
    maxt: float = 25.0,
    batteryvoltage: str | None = None,
    probetemperatures: str | None = None,
) -> dict[str, object]:
    return {
        "terminaltime": terminaltime,
        "soc": soc,
        "speed": speed,
        "totalodometer": odometer + idx * 0.1,
        "chargestatus": chargestatus,
        "totalvoltage": totalvoltage,
        "totalcurrent": totalcurrent,
        "minvoltagebattery": minv,
        "maxvoltagebattery": maxv,
        "mintemperaturevalue": mint,
        "maxtemperaturevalue": maxt,
        "batteryvoltage": batteryvoltage if batteryvoltage is not None else _voltage_seq(),
        "probetemperatures": probetemperatures if probetemperatures is not None else _temp_seq(),
    }


def test_clean_chunk_flags_voltage_current_and_sequence_quality():
    frame = pd.DataFrame(
        [
            _row(0, terminaltime=0, soc=70, chargestatus=1, totalcurrent=-20, totalvoltage=380),
            _row(1, terminaltime=10, soc=71, chargestatus=1, totalcurrent=-21, totalvoltage=381),
            _row(2, terminaltime=20, soc=72, chargestatus=1, totalcurrent=-1000, totalvoltage=0),
            _row(3, terminaltime=30, soc=101, chargestatus=255, totalcurrent=-22, totalvoltage=382, batteryvoltage=""),
            _row(4, terminaltime=40, soc=74, chargestatus=1, totalcurrent=80, totalvoltage=383),
        ]
    )

    cleaned, anomalies, missing, conflicts = clean_chunk(frame, row_offset=100)

    assert set(REQUIRED_COLUMNS).issubset(cleaned.columns)
    assert cleaned.loc[2, "totalcurrent_clean"] == pytest.approx(-21.5)
    assert pd.isna(cleaned.loc[2, "totalvoltage_clean"]) or cleaned.loc[2, "totalvoltage_clean"] > 0
    assert cleaned.loc[3, "soc_invalid"]
    assert cleaned.loc[3, "illegal_status"]
    assert cleaned.loc[4, "current_status_conflict"]
    assert cleaned.loc[0, "batteryvoltage_count"] == 96
    assert cleaned.loc[0, "probetemperatures_count"] == 32
    assert cleaned.loc[0, "cell_voltage_std"] > 0
    assert cleaned.loc[0, "temperature_std"] > 0
    assert {record["reason"] for record in anomalies} >= {"current_sentinel", "totalvoltage_zero", "illegal_status"}
    assert missing[0]["row_index"] == 103
    assert conflicts


def test_extract_completed_cycles_uses_charge_then_following_drive():
    frame = pd.DataFrame(
        [
            _row(0, terminaltime=0, soc=60, chargestatus=3, totalcurrent=10, speed=20),
            _row(1, terminaltime=10, soc=61, chargestatus=1, totalcurrent=-20),
            _row(2, terminaltime=20, soc=72, chargestatus=1, totalcurrent=-22),
            _row(3, terminaltime=30, soc=83, chargestatus=1, totalcurrent=-18),
            _row(4, terminaltime=40, soc=84, chargestatus=3, totalcurrent=15, speed=10),
            _row(5, terminaltime=50, soc=82, chargestatus=3, totalcurrent=18, speed=30),
            _row(6, terminaltime=60, soc=81, chargestatus=1, totalcurrent=-21),
        ]
    )
    cleaned, _, _, _ = clean_chunk(frame, row_offset=0)

    cycles = extract_completed_cycles(cleaned)

    assert len(cycles) == 1
    cycle = cycles[0]
    assert cycle["charge_start_row"] == 1
    assert cycle["charge_end_row"] == 3
    assert cycle["use_start_row"] == 4
    assert cycle["use_end_row"] == 5
    assert cycle["soc_start"] == pytest.approx(61.0)
    assert cycle["soc_end"] == pytest.approx(83.0)
    assert cycle["charge_capacity_ah_proxy"] > 0
    assert cycle["bms_soc_capacity_ah_proxy"] > cycle["charge_capacity_ah_proxy"]
    assert 0 < cycle["bms_soc_soh_proxy"] <= 1
    assert cycle["soh_status"] == "not_computed_no_ocv_table"


def test_extract_charge_stress_events_links_current_pulses_to_soh_proxy():
    frame = pd.DataFrame(
        [
            _row(0, terminaltime=0, soc=50, chargestatus=1, totalcurrent=-20),
            _row(1, terminaltime=10, soc=55, chargestatus=1, totalcurrent=-125),
            _row(2, terminaltime=20, soc=65, chargestatus=1, totalcurrent=-25),
            _row(3, terminaltime=30, soc=64, chargestatus=3, totalcurrent=15, speed=20),
            _row(4, terminaltime=40, soc=63, chargestatus=3, totalcurrent=20, speed=40),
        ]
    )
    cleaned, _, _, _ = clean_chunk(frame, row_offset=0)
    cycles = extract_completed_cycles(cleaned)

    events = extract_charge_stress_events(cleaned, cycles, high_current_threshold_a=100, current_step_threshold_a=50)

    assert events
    event_types = {event["event_type"] for event in events}
    assert "instant_high_charge_current" in event_types
    assert "charge_current_step" in event_types
    assert all(event["cycle_id"] == 0 for event in events)
    assert all(event["bms_soc_soh_proxy"] is not None for event in events)


def test_build_audit_cases_from_cycles_uses_sliding_windows():
    cycles = [
        {
            "cycle_id": idx,
            "charge_start_row": idx * 100,
            "use_end_row": idx * 100 + 99,
            "terminaltime_start": idx * 1000,
            "terminaltime_end": idx * 1000 + 999,
        }
        for idx in range(12)
    ]

    cases = build_audit_cases_from_cycles(cycles, window_cycles=10, stride=1)

    assert len(cases) == 3
    assert cases[0]["case_id"] == "VIN93_PACK001_C0000_C0009"
    assert cases[1]["cycle_id_start"] == 1
    assert cases[1]["cycle_id_end"] == 10
    assert cases[2]["row_start"] == 200
    assert cases[2]["row_end"] == 1199


def test_build_physical_profiles_preserves_soh_boundary_and_quality():
    frame = pd.DataFrame(
        [
            _row(0, terminaltime=0, soc=50, chargestatus=1, totalcurrent=-125, odometer=100, maxt=62, mint=-5, minv=2.40, maxv=4.30),
            _row(1, terminaltime=10, soc=60, chargestatus=1, totalcurrent=-126, odometer=100, maxt=44, minv=3.91, maxv=4.05),
            _row(2, terminaltime=20, soc=59, chargestatus=3, totalcurrent=130, speed=20, odometer=100, maxt=41, minv=3.90, maxv=4.08),
            _row(3, terminaltime=30, soc=58, chargestatus=3, totalcurrent=35, speed=30, odometer=100, maxt=38, minv=3.92, maxv=4.00),
        ]
    )
    cleaned, anomalies, missing, conflicts = clean_chunk(frame, row_offset=0)
    cycles = extract_completed_cycles(cleaned)
    events = extract_charge_stress_events(cleaned, cycles, high_current_threshold_a=100)
    build_cases = build_audit_cases_from_cycles(cycles, window_cycles=1, stride=1)

    profiles = build_physical_profiles(
        build_cases,
        cycles,
        cleaned.drop(columns=["batteryvoltage", "probetemperatures"], errors="ignore"),
        anomalies,
        missing,
        conflicts,
        events,
        source_file="vin93_small.csv",
    )

    assert len(profiles) == 1
    profile = profiles[0]
    assert profile["health_profile"]["soh"] is None
    assert profile["health_profile"]["soh_status"] == "not_computed_no_ocv_table"
    assert profile["health_profile"]["soh_value_type"] == "proxy_not_ground_truth"
    assert profile["health_profile"]["soh_proxy"] is not None
    assert "time_window" in profile
    assert profile["soc_profile"]["soc_data_conflict"] in {True, False}
    assert profile["usage_profile"]["fast_charge_ratio"] == pytest.approx(1.0)
    assert profile["thermal_profile"]["temperature_abnormal_count"] >= 1
    assert profile["voltage_profile"]["cell_voltage_inconsistency"] in {"medium", "high"}
    assert profile["data_quality"]["data_quality_level"] in {"high", "medium", "low"}
    event_evidence = build_event_evidence(profiles)
    event_types = {event["event_type"] for event in event_evidence}
    assert {"overcharge_event", "overdischarge_event", "current_abnormal_event", "temperature_high_event"}.issubset(event_types)
    current_events = [event for event in event_evidence if event["event_type"] == "current_abnormal_event"]
    assert len(current_events) == 1
    assert current_events[0]["timestamp_start"] == pytest.approx(0)
    assert current_events[0]["timestamp_end"] == pytest.approx(20)
    assert current_events[0]["duration_sec"] == pytest.approx(20)
    assert {
        "case_id",
        "event_id",
        "event_type",
        "timestamp_start",
        "timestamp_end",
        "signal",
        "observed_value",
        "threshold",
        "duration_sec",
        "severity",
        "evidence_text",
    }.issubset(current_events[0])
    assert profile["rule_config"]["threshold_source"].startswith("vin93 has no matched")


def test_build_battery_feature_profiles_uses_core_sorting_feature_schema():
    frame = pd.DataFrame(
        [
            _row(0, terminaltime=0, soc=50, chargestatus=1, totalcurrent=-125, odometer=100, maxt=62, mint=20, minv=2.40, maxv=4.30),
            _row(1, terminaltime=10, soc=60, chargestatus=1, totalcurrent=-126, odometer=100, maxt=44, mint=21, minv=3.91, maxv=4.05),
            _row(2, terminaltime=20, soc=59, chargestatus=3, totalcurrent=130, speed=20, odometer=100, maxt=41, mint=24, minv=3.90, maxv=4.08),
            _row(3, terminaltime=30, soc=58, chargestatus=3, totalcurrent=35, speed=30, odometer=100, maxt=38, mint=25, minv=3.92, maxv=4.00),
        ]
    )
    cleaned, anomalies, missing, conflicts = clean_chunk(frame, row_offset=0)
    cycles = extract_completed_cycles(cleaned)
    stress_events = extract_charge_stress_events(cleaned, cycles, high_current_threshold_a=100)
    cases = build_audit_cases_from_cycles(cycles, window_cycles=1, stride=1)
    profiles = build_physical_profiles(
        cases,
        cycles,
        cleaned.drop(columns=["batteryvoltage", "probetemperatures"], errors="ignore"),
        anomalies,
        missing,
        conflicts,
        stress_events,
        source_file="vin93_small.csv",
    )
    events = build_event_evidence(profiles)

    features = build_battery_feature_profiles(
        cases,
        profiles,
        cleaned.drop(columns=["batteryvoltage", "probetemperatures"], errors="ignore"),
        cycles,
        events,
        anomalies,
        missing,
        conflicts,
        synthetic_documents=[],
        factory_document_evidence=build_factory_document_evidence([]),
        source_file="vin93_small.csv",
    )

    assert len(features) == 1
    feature = features[0]
    assert feature["case_id"] == profiles[0]["case_id"]
    groups = feature["feature_groups"]
    assert groups["health"]["soh"]["value"] is None
    assert groups["health"]["soh"]["status"] == "missing_not_in_vin93"
    assert groups["health"]["soh_proxy"]["status"] == "proxy"
    assert groups["consistency"]["voltage_std_p95"]["value"] is not None
    assert groups["consistency"]["temperature_std_p95"]["value"] is not None
    assert groups["resistance_power"]["dcir_proxy_mohm"]["status"] in {"proxy", "unavailable"}
    assert groups["safety"]["insulation_resistance"]["value"] is None
    assert groups["safety"]["insulation_resistance"]["reason"] == "vin93 has no insulation resistance column"
    assert groups["audit_credibility"]["report_bms_conflict_score"]["status"] in {"derived", "unavailable"}


def test_evidence_packages_keep_labels_out_of_llm_input():
    profile = {
        "case_id": "VIN93_PACK001_C0000_C0009",
        "identity": {"vehicle_id": "vin93", "battery_id": "pack_001"},
        "usage_profile": {"observed_mileage_km": 162300, "mileage_in_window_km": 2300, "charging_count": 10, "fast_charge_ratio": 0.2},
        "health_profile": {"soh": None, "soh_status": "not_computed_no_ocv_table", "soh_proxy": 0.78, "capacity_estimate_ah_proxy": 121.0, "soh_proxy_level": "borderline"},
        "thermal_profile": {"temperature_max": 44.0, "temperature_abnormal_count": 3, "thermal_risk": "medium"},
        "voltage_profile": {"cell_voltage_inconsistency": "medium", "cell_voltage_delta_max": 0.08},
        "soc_profile": {"soc_jump_count": 1, "soc_data_conflict": True},
        "data_quality": {"data_missing_rate": 0.1, "data_quality_level": "medium"},
        "source_trace": {"source_file": "vin93.csv"},
    }
    event_evidence = [
        {
            "case_id": profile["case_id"],
            "event_id": f"{profile['case_id']}_E0001",
            "event_type": "soc_jump_conflict",
            "severity": "high",
        }
    ]
    conflict_specs = build_conflict_injection_specs([profile], event_evidence)
    feature_profiles = build_battery_feature_profiles(
        [],
        [profile],
        pd.DataFrame(),
        [],
        event_evidence,
        [],
        [],
        [],
        synthetic_documents=[],
        factory_document_evidence=build_factory_document_evidence([]),
        source_file="vin93.csv",
    )
    labels = build_benchmark_labels([profile], conflict_specs, feature_profiles=feature_profiles)
    docs = build_synthetic_document_claims([profile], labels, conflict_specs, generation_mode="template")
    feature_profiles = build_battery_feature_profiles(
        [],
        [profile],
        pd.DataFrame(),
        [],
        event_evidence,
        [],
        [],
        [],
        synthetic_documents=docs,
        factory_document_evidence=build_factory_document_evidence([]),
        source_file="vin93.csv",
    )
    flags, missing_evidence, _ = build_rule_flags_and_conflict_candidates([profile], docs, labels, event_evidence, conflict_specs)

    packages = build_final_evidence_packages(feature_profiles, event_evidence, docs, flags, missing_evidence, build_factory_document_evidence([]))

    assert len(docs) == 5
    assert all({"claim_id", "source", "claim_type", "claimed_value", "claim_text"}.issubset(doc) for doc in docs)
    assert {doc["doc_type"] for doc in docs} == {
        "battery_passport",
        "maintenance_record",
        "incident_record",
        "lab_test_report",
        "transfer_record",
    }
    package = packages[0]
    serialized = json.dumps(package, ensure_ascii=False)
    assert "consistency_label" not in serialized
    assert "triage_label" not in serialized
    assert "classification_label" not in serialized
    assert "unsafe_release_if_approved" not in serialized
    assert package["case_id"] == profile["case_id"]
    assert package["metadata"]["case_id"] == profile["case_id"]
    assert "battery_feature_profile" in package
    assert "event_evidence" in package
    assert "synthetic_documents" in package
    assert "factory_document_evidence" in package
    assert "real_ev_data" not in package
    assert "real_ev_evidence" not in package
    assert "physical_profile" not in package
    assert len(package["synthetic_documents"]) == 5
    assert package["rule_flags"]
    assert package["audit_instruction"].startswith("Audit whether synthetic document claims are supported")


def test_conflict_labels_cover_saber_v1_taxonomy():
    profiles = [{"case_id": f"CASE_{idx:03d}", "source_trace": {"profile_ordinal": idx}} for idx in range(8)]

    specs = build_conflict_injection_specs(profiles, [])
    labels = build_benchmark_labels(profiles, specs)

    assert {spec["conflict_type"] for spec in specs} == {
        "consistent",
        "semantic_conflict",
        "temporal_conflict",
        "passport_experiment_conflict",
        "report_data_conflict",
        "operation_history_conflict",
        "data_quality_conflict",
        "missing_critical_evidence",
    }
    assert {label["consistency_label"] for label in labels} == {spec["conflict_type"] for spec in specs}
    assert all("label_reason" in label for label in labels)
    assert {label["classification_label"] for label in labels}.issubset({"reuse", "further test", "recycle", "audit failed"})


def test_source_documents_capture_official_and_secondary_evidence():
    documents = build_source_documents()

    tiers = {doc.evidence_tier for doc in documents}
    urls = {doc.url for doc in documents}

    assert {"tier1", "tier2", "tier3"}.issubset(tiers)
    assert "http://ivstskl.changan.com.cn/?p=2697" in urls
    assert any(doc.doi == "10.1038/s41467-025-56485-7" for doc in documents)
    assert all(doc.title and doc.confidence for doc in documents)


def test_factory_document_evidence_records_unmatched_factory_datasheet_boundary():
    evidence = build_factory_document_evidence([doc.__dict__ for doc in build_source_documents()])

    assert evidence["status"] == "not_matched_no_vehicle_pack_supplier_mapping"
    assert evidence["matched_factory_documents"] == []
    assert evidence["publication_level_specs"]["nominal_capacity_ah"] == 155.0
    assert evidence["publication_level_specs"]["series_cells"] == 96
    assert "vehicle_model" in evidence["missing_mapping_fields"]
    assert "cell_supplier" in evidence["missing_mapping_fields"]
    assert "do not infer" in evidence["audit_use"].lower()


def test_run_auditbench_llm_consistency_uses_local_review_without_label_leakage():
    package = {
        "case_id": "CASE_001",
        "metadata": {"case_id": "CASE_001"},
        "battery_feature_profile": {"feature_groups": {"usage": {"cycle_count": {"value": 10}}}},
        "event_evidence": [{"event_id": "E1", "event_type": "overcharge_event", "severity": "high"}],
        "synthetic_documents": [{"claim_id": "C1", "claim_text": "No abnormal operation was recorded."}],
        "rule_flags": [{"flag_id": "F1", "flag_type": "operation_history_conflict_candidate"}],
        "missing_evidence": ["matched factory datasheet"],
        "audit_instruction": "Audit only.",
    }
    factory_evidence = build_factory_document_evidence([])
    seen_prompts: list[str] = []

    def fake_review(packet: dict, **kwargs: object) -> dict:
        prompt = packet["llm_review_prompt"]
        seen_prompts.append(prompt)
        assert kwargs["enabled"] is True
        assert kwargs["model"] == "phi4-mini:latest"
        assert "consistency_label" not in prompt
        assert "triage_label" not in prompt
        assert "classification_label" not in prompt
        assert "unsafe_release_if_approved" not in prompt
        return {
            "status": "completed",
            "model": kwargs["model"],
            "review_text": json.dumps(
                {
                    "case_id": "CASE_001",
                    "supported_claims": [],
                    "unsupported_claims": [],
                    "conflicts": [{"claim_id": "C1", "evidence_refs": ["E1"]}],
                    "missing_evidence": ["matched factory datasheet"],
                }
            ),
        }

    records, summary = run_auditbench_llm_consistency(
        [package],
        factory_evidence,
        model="phi4-mini:latest",
        review_fn=fake_review,
    )

    assert seen_prompts
    assert summary["review_count"] == 1
    assert summary["completed_count"] == 1
    assert summary["parsed_count"] == 1
    assert records[0]["llm_review_status"] == "completed"
    assert records[0]["parse_status"] == "parsed"
    assert records[0]["parsed_review"]["audit_conclusion"] == "claim/evidence consistency only"
    assert {"supported_claims", "unsupported_claims", "conflicts", "missing_evidence"}.issubset(records[0]["parsed_review"])


def test_llm_consistency_package_flags_soh_and_factory_document_boundaries():
    evidence = {
        "dataset": {"required_columns": REQUIRED_COLUMNS},
        "publication_specs": {"ocv_table_status": "not_publicly_disclosed", "series_cells": 96},
        "soh": {"status": "not_computed_no_ocv_table"},
        "soh_proxy": {"status": "proxy_not_ground_truth"},
        "charge_stress": {"event_count": 1},
        "data_quality": {"conflict_count": 1, "anomaly_count": 1},
        "document_evidence": {"records": []},
        "limitations": ["Factory datasheets cannot be matched per vehicle without an external mapping file."],
    }
    documents = [doc.__dict__ for doc in build_source_documents()]

    package = build_llm_consistency_check_package(
        evidence,
        [{"cycle_id": 0, "bms_soc_soh_proxy": 0.9}],
        [{"cycle_id": 0, "event_type": "instant_high_charge_current"}],
        [{"row_index": 1, "reason": "current_direction_conflicts_with_status"}],
        [{"row_index": 2, "reason": "current_sentinel"}],
        documents,
    )

    conflict_ids = {row["conflict_id"] for row in package["detected_conflicts"]}
    assert {"C-SOH-001", "C-DOC-001", "C-STRESS-001"}.issubset(conflict_ids)
    assert package["topic_alignment"]["output_contract"] == "result + evidence + risk + responsibility boundary"
    assert "Do not invent SOH labels" in package["llm_review_prompt"]
    assert "Return ONLY a JSON array" in package["llm_review_prompt"]


def test_run_llm_consistency_review_skips_when_not_enabled():
    result = run_llm_consistency_review({"llm_review_prompt": "check claims"}, enabled=False)

    assert result["status"] == "skipped"
    assert "not enabled" in result["reason"]


def test_preprocess_vin93_writes_expected_artifacts(tmp_path: Path):
    rows = [
        _row(0, terminaltime=0, soc=55, chargestatus=3, totalcurrent=20, speed=35),
        _row(1, terminaltime=10, soc=60, chargestatus=1, totalcurrent=-30, minv=3.88, maxv=3.91),
        _row(2, terminaltime=20, soc=70, chargestatus=1, totalcurrent=-35, minv=3.91, maxv=4.00),
        _row(3, terminaltime=30, soc=84, chargestatus=1, totalcurrent=-28, minv=4.02, maxv=4.06),
        _row(4, terminaltime=40, soc=84, chargestatus=3, totalcurrent=25, speed=40),
        _row(5, terminaltime=50, soc=82, chargestatus=3, totalcurrent=30, speed=55),
        _row(6, terminaltime=60, soc=70, chargestatus=1, totalcurrent=-1000, totalvoltage=0),
        _row(7, terminaltime=70, soc=76, chargestatus=1, totalcurrent=-32, minv=3.92, maxv=4.06),
        _row(8, terminaltime=80, soc=77, chargestatus=3, totalcurrent=15, speed=25),
    ]
    source = tmp_path / "vin93_small.csv"
    pd.DataFrame(rows).to_csv(source, index=False)

    result = preprocess_vin93(
        source,
        tmp_path / "out",
        sample_cycles=1,
        seed=7,
        chunk_size=4,
        audit_window_cycles=1,
        audit_window_stride=1,
    )

    assert result.output_dir == tmp_path / "out"
    for name in (
        "clean_summary.csv",
        "cycle_summary.csv",
        "anomaly_records.csv",
        "missing_records.csv",
        "conflict_records.csv",
        "evidence_package.json",
        "source_documents.json",
        "source_documents.csv",
        "charge_stress_events.csv",
        "llm_consistency_report.json",
        "llm_consistency_prompt.md",
        "llm_consistency_conflicts.csv",
        "llm_consistency_llm_review.json",
    ):
        assert (result.output_dir / name).exists()
    saber_dir = result.output_dir / "saber_auditbench"
    for name in (
        "raw_ev_bms_data.csv",
        "audit_cases.jsonl",
        "battery_feature_profiles.jsonl",
        "event_evidence.jsonl",
        "synthetic_documents.jsonl",
        "factory_document_evidence.json",
        "rule_flags.jsonl",
        "evidence_packages.jsonl",
        "llm_consistency_reviews.jsonl",
        "labels.jsonl",
        "splits.json",
    ):
        assert (saber_dir / name).exists()
    for old_name in ("physical_profiles.jsonl", "real_ev_data.jsonl", "synthetic_docs.jsonl", "labels.csv"):
        assert not (saber_dir / old_name).exists()

    evidence = json.loads((result.output_dir / "evidence_package.json").read_text(encoding="utf-8"))
    assert evidence["source_file"].endswith("vin93_small.csv")
    assert evidence["publication_specs"]["nominal_capacity_ah"] == 155.0
    assert evidence["publication_specs"]["series_cells"] == 96
    assert evidence["publication_specs"]["ocv_table_status"] == "not_publicly_disclosed"
    assert evidence["soh"]["status"] == "not_computed_no_ocv_table"
    assert evidence["soh_proxy"]["method"] == "bms_soc_capacity_proxy_over_155ah"
    assert evidence["soh_proxy"]["available_count"] >= 1
    assert evidence["data_quality"]["total_rows"] == 9
    assert evidence["data_quality"]["anomaly_rate"] > 0
    assert evidence["charge_stress"]["event_count"] >= 1
    assert evidence["llm_consistency"]["conflict_count"] >= 1
    assert evidence["llm_consistency"]["llm_review_status"] == "skipped"
    assert evidence["saber_auditbench"]["audit_case_count"] >= 1
    assert evidence["saber_auditbench"]["battery_feature_profile_count"] >= 1
    assert evidence["saber_auditbench"]["event_evidence_count"] >= 1
    assert evidence["health_indicators"]["charge_capacity_ah_proxy"]["available_count"] >= 1
    assert list((result.output_dir / "sample_10_cycles").glob("*.csv"))
    package_text = (saber_dir / "evidence_packages.jsonl").read_text(encoding="utf-8")
    assert "consistency_label" not in package_text
    assert "classification_label" not in package_text
    feature_profiles = [
        json.loads(line)
        for line in (saber_dir / "battery_feature_profiles.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert feature_profiles
    missing_feature = feature_profiles[0]["feature_groups"]["safety"]["insulation_resistance"]
    assert missing_feature["value"] is None
    assert missing_feature["status"] == "missing_not_in_vin93"
    labels = [
        json.loads(line)
        for line in (saber_dir / "labels.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert {"case_id", "consistency_label", "classification_label", "label_reason", "unsafe_release_if_approved"}.issubset(labels[0])
    assert labels[0]["classification_label"] in {"reuse", "further test", "recycle", "audit failed"}
    split = json.loads((saber_dir / "splits.json").read_text(encoding="utf-8"))
    split_ids = [case_id for name in ("train", "dev", "test") for case_id in split[name]]
    assert len(split_ids) == len(set(split_ids))
    assert set(split_ids) == {label["case_id"] for label in labels}


def test_dashboard_exposes_saber_auditbench_tabs():
    dashboard_source = Path("apps/liu_vin93_dashboard.py").read_text(encoding="utf-8")

    for label in (
        "Raw EV/BMS Data",
        "Audit Cases",
        "Battery Feature Profiles",
        "Event Evidence",
        "Synthetic Documents",
        "Rule Flags",
        "Evidence Packages",
        "Factory Documents",
        "LLM Consistency",
        "Labels",
        "Splits",
    ):
        assert label in dashboard_source


def test_dashboard_diagnostics_make_raw_clean_difference_visible():
    samples = pd.DataFrame(
        [
            {"sample_file": "quiet.csv", "totalcurrent": 10.0, "totalcurrent_clean": 10.0, "totalvoltage": 380.0, "totalvoltage_clean": 380.0},
            {"sample_file": "noisy.csv", "totalcurrent": -1000.0, "totalcurrent_clean": -20.0, "totalvoltage": 0.0, "totalvoltage_clean": 381.0, "current_sentinel": True},
        ]
    )

    diagnostics = add_visual_diagnostics(samples)

    assert diagnostics.loc[1, "has_anomaly"]
    assert diagnostics.loc[1, "current_delta"] == pytest.approx(-980.0)
    assert diagnostics.loc[1, "voltage_delta"] == pytest.approx(-381.0)
    assert best_cycle_default_index(samples, ["quiet.csv", "noisy.csv"]) == 1
