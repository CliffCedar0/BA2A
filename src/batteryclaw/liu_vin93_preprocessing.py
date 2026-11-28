from __future__ import annotations

import argparse
import json
import math
import os
import random
import shutil
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any
import urllib.error
import urllib.request

import numpy as np
import pandas as pd


REQUIRED_COLUMNS = [
    "terminaltime",
    "soc",
    "speed",
    "totalodometer",
    "chargestatus",
    "totalvoltage",
    "totalcurrent",
    "minvoltagebattery",
    "maxvoltagebattery",
    "mintemperaturevalue",
    "maxtemperaturevalue",
    "batteryvoltage",
    "probetemperatures",
]

NUMERIC_COLUMNS = [
    "terminaltime",
    "soc",
    "speed",
    "totalodometer",
    "chargestatus",
    "totalvoltage",
    "totalcurrent",
    "minvoltagebattery",
    "maxvoltagebattery",
    "mintemperaturevalue",
    "maxtemperaturevalue",
]

STATUS_CHARGING = 1
STATUS_RUNNING = 3
LEGAL_STATUS_VALUES = {1, 3, 4}
NOMINAL_PACK_CELLS = 96
NOMINAL_TEMP_PROBES = 32
NOMINAL_CAPACITY_AH = 155.0
SOURCE_DOI = "10.1038/s41467-025-56485-7"
DATASET_URL = "http://ivstskl.changan.com.cn/?p=2697"
DEFAULT_AUDIT_RULE_CONFIG = {
    "V_upper": 4.25,
    "V_lower": 2.50,
    "I_max": 100.0,
    "T_high": 60.0,
    "T_low": -20.0,
    "SOH_retirement_threshold": 0.80,
    "SOC_jump_threshold": 20.0,
    "SOC_jump_window_sec": 60.0,
    "rule_source": "publication_specs_plus_conservative_bms_audit_rules",
    "threshold_source": "vin93 has no matched pack/cell factory datasheet; thresholds are explicit benchmark rules.",
}


@dataclass(frozen=True)
class DocumentRecord:
    title: str
    url: str
    doi: str
    publisher_or_host: str
    document_type: str
    evidence_tier: str
    matched_terms: list[str]
    mentions_dataset_url: bool
    mentions_300_evs: bool
    mentions_vin93: bool
    mentions_battery_specs: bool
    confidence: str
    notes: str


@dataclass(frozen=True)
class PreprocessResult:
    output_dir: Path
    total_rows: int
    cycle_count: int
    sampled_cycle_count: int
    anomaly_count: int
    missing_record_count: int
    conflict_record_count: int
    audit_case_count: int = 0


def clean_chunk(frame: pd.DataFrame, *, row_offset: int = 0) -> tuple[pd.DataFrame, list[dict], list[dict], list[dict]]:
    """Normalize a chunk and mark row-level data quality issues.

    Raw scalar columns are preserved. Derived `*_clean` columns are used for
    plotting and capacity proxies only.
    """
    missing_columns = [column for column in REQUIRED_COLUMNS if column not in frame.columns]
    if missing_columns:
        raise ValueError(f"Missing required columns: {', '.join(missing_columns)}")

    cleaned = frame.loc[:, REQUIRED_COLUMNS].copy()
    cleaned["row_index"] = np.arange(row_offset, row_offset + len(cleaned), dtype=int)

    for column in NUMERIC_COLUMNS:
        cleaned[column] = pd.to_numeric(cleaned[column], errors="coerce")

    cleaned["batteryvoltage_count"] = cleaned["batteryvoltage"].map(_sequence_count)
    cleaned["probetemperatures_count"] = cleaned["probetemperatures"].map(_sequence_count)
    voltage_stats = cleaned["batteryvoltage"].map(_sequence_numeric_stats)
    temperature_stats = cleaned["probetemperatures"].map(_sequence_numeric_stats)
    for prefix, stats in (("cell_voltage", voltage_stats), ("temperature", temperature_stats)):
        cleaned[f"{prefix}_mean"] = stats.map(lambda item: item.get("mean"))
        cleaned[f"{prefix}_std"] = stats.map(lambda item: item.get("std"))
        cleaned[f"{prefix}_min"] = stats.map(lambda item: item.get("min"))
        cleaned[f"{prefix}_max"] = stats.map(lambda item: item.get("max"))
        cleaned[f"{prefix}_spread"] = stats.map(lambda item: item.get("spread"))
    cleaned["weak_cell_deviation"] = cleaned["cell_voltage_mean"] - cleaned["cell_voltage_min"]

    cleaned["soc_invalid"] = cleaned["soc"].isna() | (cleaned["soc"] < 0) | (cleaned["soc"] > 100)
    cleaned["illegal_status"] = ~cleaned["chargestatus"].isin(LEGAL_STATUS_VALUES)
    cleaned["current_sentinel"] = cleaned["totalcurrent"].eq(-1000)
    cleaned["totalvoltage_zero"] = cleaned["totalvoltage"].eq(0)
    cleaned["min_cell_voltage_zero"] = cleaned["minvoltagebattery"].eq(0)
    cleaned["max_cell_voltage_zero"] = cleaned["maxvoltagebattery"].eq(0)
    cleaned["sequence_missing"] = cleaned["batteryvoltage_count"].eq(0) | cleaned["probetemperatures_count"].eq(0)
    cleaned["sequence_length_conflict"] = (
        cleaned["batteryvoltage_count"].notna()
        & cleaned["probetemperatures_count"].notna()
        & (
            cleaned["batteryvoltage_count"].ne(NOMINAL_PACK_CELLS)
            | cleaned["probetemperatures_count"].ne(NOMINAL_TEMP_PROBES)
        )
    )

    current_spikes = _isolated_spike_mask(cleaned["totalcurrent"], cleaned["current_sentinel"], min_abs=150.0)
    voltage_spikes = _isolated_spike_mask(cleaned["totalvoltage"], cleaned["totalvoltage_zero"], min_abs=80.0)
    cleaned["totalcurrent_spike"] = current_spikes
    cleaned["totalvoltage_spike"] = voltage_spikes

    cleaned["totalcurrent_clean"] = _replace_with_neighbor_average(
        cleaned["totalcurrent"], cleaned["current_sentinel"] | cleaned["totalcurrent_spike"]
    )
    cleaned["totalvoltage_clean"] = _replace_with_neighbor_average(
        cleaned["totalvoltage"], cleaned["totalvoltage_zero"] | cleaned["totalvoltage_spike"]
    )
    cleaned["minvoltagebattery_clean"] = _replace_with_neighbor_average(
        cleaned["minvoltagebattery"], cleaned["min_cell_voltage_zero"]
    )
    cleaned["maxvoltagebattery_clean"] = _replace_with_neighbor_average(
        cleaned["maxvoltagebattery"], cleaned["max_cell_voltage_zero"]
    )

    pack_cell_voltage = cleaned["totalvoltage_clean"] / NOMINAL_PACK_CELLS
    cleaned["voltage_consistency_conflict"] = (
        pack_cell_voltage.notna()
        & cleaned["minvoltagebattery_clean"].notna()
        & cleaned["maxvoltagebattery_clean"].notna()
        & (
            (pack_cell_voltage < cleaned["minvoltagebattery_clean"] - 0.08)
            | (pack_cell_voltage > cleaned["maxvoltagebattery_clean"] + 0.08)
        )
    )
    cleaned["current_status_conflict"] = (
        cleaned["chargestatus"].eq(STATUS_CHARGING) & (cleaned["totalcurrent_clean"] > 5.0)
    ) | (
        cleaned["chargestatus"].eq(STATUS_RUNNING)
        & cleaned["speed"].fillna(0).le(1.0)
        & (cleaned["totalcurrent_clean"] < -20.0)
    )

    anomalies = _build_anomaly_records(cleaned)
    missing_records = _build_missing_records(cleaned)
    conflict_records = _build_conflict_records(cleaned)
    return cleaned, anomalies, missing_records, conflict_records


def extract_completed_cycles(frame: pd.DataFrame) -> list[dict[str, Any]]:
    """Extract charge-then-use cycles from a cleaned scalar frame."""
    if frame.empty:
        return []

    cycles: list[dict[str, Any]] = []
    active_charge_indices: list[int] = []
    last_charge_indices: list[int] = []
    active_use_indices: list[int] = []

    for positional_index, row in frame.reset_index(drop=True).iterrows():
        status = int(row["chargestatus"]) if pd.notna(row["chargestatus"]) else None

        if status == STATUS_CHARGING:
            if active_use_indices and last_charge_indices:
                cycles.append(_summarize_cycle(len(cycles), frame, last_charge_indices, active_use_indices))
                active_use_indices = []
                last_charge_indices = []
            active_charge_indices.append(positional_index)
            continue

        if active_charge_indices:
            last_charge_indices = active_charge_indices
            active_charge_indices = []

        if status == STATUS_RUNNING and last_charge_indices:
            active_use_indices.append(positional_index)
        elif active_use_indices and last_charge_indices:
            cycles.append(_summarize_cycle(len(cycles), frame, last_charge_indices, active_use_indices))
            active_use_indices = []
            last_charge_indices = []

    if active_use_indices and last_charge_indices:
        cycles.append(_summarize_cycle(len(cycles), frame, last_charge_indices, active_use_indices))

    return cycles


def extract_charge_stress_events(
    frame: pd.DataFrame,
    cycles: list[dict[str, Any]],
    *,
    high_current_threshold_a: float = 100.0,
    current_step_threshold_a: float = 60.0,
    soc_rate_threshold_pct_per_min: float = 6.0,
) -> list[dict[str, Any]]:
    """Find charge-current stress rows that may explain SOH-proxy movement.

    These are stress indicators, not causal SOH labels. Each event is tied to
    the cycle's BMS-SOC capacity/SOH proxy and, when available, the next
    cycle's proxy delta so the dashboard can inspect whether stressed charging
    is followed by an apparent health-proxy change.
    """
    if frame.empty or not cycles:
        return []

    events: list[dict[str, Any]] = []
    sorted_cycles = sorted(cycles, key=lambda item: int(item["cycle_id"]))
    cycles_by_id = {int(cycle["cycle_id"]): cycle for cycle in sorted_cycles}

    for cycle in sorted_cycles:
        cycle_id = int(cycle["cycle_id"])
        next_cycle = cycles_by_id.get(cycle_id + 1)
        charge = frame[
            frame["row_index"].between(
                int(cycle["charge_start_row"]),
                int(cycle["charge_end_row"]),
                inclusive="both",
            )
        ].copy()
        if charge.empty:
            continue

        charge = charge[charge["chargestatus"].eq(STATUS_CHARGING)].copy()
        if charge.empty:
            continue

        current = pd.to_numeric(charge["totalcurrent_clean"], errors="coerce")
        raw_current = pd.to_numeric(charge["totalcurrent"], errors="coerce")
        abs_charge_current = current.abs()
        current_step = current.diff().abs()
        terminal_time = pd.to_numeric(charge["terminaltime"], errors="coerce")
        soc = pd.to_numeric(charge["soc"], errors="coerce")
        delta_minutes = terminal_time.diff() / 60.0
        soc_rate = soc.diff() / delta_minutes.replace(0, np.nan)
        cell_imbalance = (
            pd.to_numeric(charge["maxvoltagebattery_clean"], errors="coerce")
            - pd.to_numeric(charge["minvoltagebattery_clean"], errors="coerce")
        )
        temp_span = (
            pd.to_numeric(charge["maxtemperaturevalue"], errors="coerce")
            - pd.to_numeric(charge["mintemperaturevalue"], errors="coerce")
        )

        event_masks = {
            "instant_high_charge_current": abs_charge_current.ge(high_current_threshold_a),
            "charge_current_step": current_step.ge(current_step_threshold_a),
            "rapid_soc_rise": soc_rate.ge(soc_rate_threshold_pct_per_min),
        }
        for event_type, mask in event_masks.items():
            for index in charge.index[mask.fillna(False)]:
                row = charge.loc[index]
                step_value = current_step.loc[index] if index in current_step.index else np.nan
                soc_rate_value = soc_rate.loc[index] if index in soc_rate.index else np.nan
                abs_current_value = abs_charge_current.loc[index] if index in abs_charge_current.index else np.nan
                severity = _charge_stress_severity(
                    abs_current_value,
                    step_value,
                    soc_rate_value,
                    high_current_threshold_a=high_current_threshold_a,
                    current_step_threshold_a=current_step_threshold_a,
                    soc_rate_threshold_pct_per_min=soc_rate_threshold_pct_per_min,
                )
                events.append(
                    {
                        "cycle_id": cycle_id,
                        "row_index": int(row["row_index"]),
                        "terminaltime": _scalar(row.get("terminaltime")),
                        "event_type": event_type,
                        "event_reason": _charge_stress_reason(
                            event_type,
                            high_current_threshold_a,
                            current_step_threshold_a,
                            soc_rate_threshold_pct_per_min,
                        ),
                        "stress_severity": _scalar(severity),
                        "totalcurrent_raw_a": _scalar(raw_current.loc[index]),
                        "totalcurrent_clean_a": _scalar(current.loc[index]),
                        "abs_charge_current_a": _scalar(abs_current_value),
                        "current_step_a": _scalar(step_value),
                        "soc": _scalar(row.get("soc")),
                        "soc_rate_pct_per_min": _scalar(soc_rate_value),
                        "totalvoltage_clean_v": _scalar(row.get("totalvoltage_clean")),
                        "min_cell_voltage_v": _scalar(row.get("minvoltagebattery_clean")),
                        "max_cell_voltage_v": _scalar(row.get("maxvoltagebattery_clean")),
                        "cell_imbalance_v": _scalar(cell_imbalance.loc[index]),
                        "max_temperature_c": _scalar(row.get("maxtemperaturevalue")),
                        "temperature_span_c": _scalar(temp_span.loc[index]),
                        "bms_soc_capacity_ah_proxy": _scalar(cycle.get("bms_soc_capacity_ah_proxy")),
                        "bms_soc_soh_proxy": _scalar(cycle.get("bms_soc_soh_proxy")),
                        "next_cycle_bms_soc_soh_proxy": _scalar(
                            next_cycle.get("bms_soc_soh_proxy") if next_cycle else None
                        ),
                        "soh_proxy_delta_to_next_cycle": _scalar(
                            _delta_or_nan(
                                next_cycle.get("bms_soc_soh_proxy") if next_cycle else None,
                                cycle.get("bms_soc_soh_proxy"),
                            )
                        ),
                        "relation_to_soh": "same_cycle_proxy_and_next_delta_only_not_causal",
                    }
                )

    return events


def preprocess_vin93(
    input_path: str | Path,
    output_dir: str | Path,
    *,
    sample_cycles: int = 10,
    seed: int = 42,
    max_rows: int | None = None,
    chunk_size: int = 200_000,
    run_llm_consistency: bool = False,
    llm_model: str | None = None,
    llm_base_url: str | None = None,
    audit_window_cycles: int = 10,
    audit_window_stride: int = 1,
    generate_synthetic_docs: str = "template",
    doc_llm_model: str | None = None,
    doc_llm_base_url: str | None = None,
) -> PreprocessResult:
    source = Path(input_path)
    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)
    sample_dir = destination / "sample_10_cycles"
    sample_dir.mkdir(parents=True, exist_ok=True)
    for existing in sample_dir.glob("*.csv"):
        existing.unlink()

    all_cleaned_frames: list[pd.DataFrame] = []
    anomaly_records: list[dict] = []
    missing_records: list[dict] = []
    conflict_records: list[dict] = []
    total_rows = 0

    reader = pd.read_csv(source, chunksize=chunk_size, nrows=max_rows)
    for chunk in reader:
        cleaned, anomalies, missing, conflicts = clean_chunk(chunk, row_offset=total_rows)
        total_rows += len(chunk)
        anomaly_records.extend(anomalies)
        missing_records.extend(missing)
        conflict_records.extend(conflicts)
        all_cleaned_frames.append(
            cleaned.drop(columns=["batteryvoltage", "probetemperatures"], errors="ignore")
        )

    if all_cleaned_frames:
        scalar_frame = pd.concat(all_cleaned_frames, ignore_index=True)
    else:
        scalar_frame = pd.DataFrame(columns=["row_index", *NUMERIC_COLUMNS])

    cycle_records = extract_completed_cycles(scalar_frame)
    charge_stress_events = extract_charge_stress_events(scalar_frame, cycle_records)
    _attach_charge_stress_to_cycles(cycle_records, charge_stress_events)
    sampled_cycles = _sample_cycle_records(cycle_records, sample_cycles=sample_cycles, seed=seed)

    _write_csv(destination / "anomaly_records.csv", anomaly_records)
    _write_csv(destination / "missing_records.csv", missing_records)
    _write_csv(destination / "conflict_records.csv", conflict_records)
    _write_csv(destination / "charge_stress_events.csv", charge_stress_events)
    _write_csv(destination / "cycle_summary.csv", cycle_records)

    for ordinal, cycle in enumerate(sampled_cycles, start=1):
        rows = _rows_for_cycle(scalar_frame, cycle)
        rows = rows.copy()
        rows.insert(0, "sample_cycle_ordinal", ordinal)
        rows.insert(1, "cycle_id", cycle["cycle_id"])
        rows.to_csv(sample_dir / f"cycle_{ordinal:02d}_id_{cycle['cycle_id']}.csv", index=False)

    documents = build_source_documents()
    document_dicts = [asdict(document) for document in documents]
    (destination / "source_documents.json").write_text(
        json.dumps(document_dicts, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    pd.DataFrame(document_dicts).to_csv(destination / "source_documents.csv", index=False)

    evidence = _build_evidence_package(
        source,
        scalar_frame,
        cycle_records,
        anomaly_records,
        missing_records,
        conflict_records,
        charge_stress_events,
        document_dicts,
    )
    legacy_auditbench_dir = destination / "auditbench"
    if legacy_auditbench_dir.exists():
        shutil.rmtree(legacy_auditbench_dir)

    saber_auditbench = build_auditbench_artifacts(
        source,
        destination / "saber_auditbench",
        scalar_frame,
        cycle_records,
        anomaly_records,
        missing_records,
        conflict_records,
        charge_stress_events,
        audit_window_cycles=audit_window_cycles,
        audit_window_stride=audit_window_stride,
        generate_synthetic_docs=generate_synthetic_docs,
        doc_llm_model=doc_llm_model,
        doc_llm_base_url=doc_llm_base_url,
    )
    evidence["saber_auditbench"] = saber_auditbench
    llm_consistency = build_llm_consistency_check_package(
        evidence,
        cycle_records,
        charge_stress_events,
        conflict_records,
        anomaly_records,
        document_dicts,
    )
    llm_consistency["llm_review"] = run_llm_consistency_review(
        llm_consistency,
        enabled=run_llm_consistency,
        model=llm_model,
        base_url=llm_base_url,
    )
    evidence["llm_consistency"] = _build_llm_consistency_summary(llm_consistency)
    (destination / "evidence_package.json").write_text(
        json.dumps(_json_safe(evidence), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    (destination / "llm_consistency_report.json").write_text(
        json.dumps(_json_safe(llm_consistency), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    (destination / "llm_consistency_prompt.md").write_text(
        str(llm_consistency.get("llm_review_prompt", "")),
        encoding="utf-8",
    )
    (destination / "llm_consistency_llm_review.json").write_text(
        json.dumps(_json_safe(llm_consistency.get("llm_review", {})), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    _write_csv(destination / "llm_consistency_conflicts.csv", llm_consistency.get("detected_conflicts", []))
    _write_summary_csv(destination / "clean_summary.csv", evidence)

    return PreprocessResult(
        output_dir=destination,
        total_rows=total_rows,
        cycle_count=len(cycle_records),
        sampled_cycle_count=len(sampled_cycles),
        anomaly_count=len(anomaly_records),
        missing_record_count=len(missing_records),
        conflict_record_count=len(conflict_records),
        audit_case_count=int(saber_auditbench.get("audit_case_count", 0)),
    )


def build_auditbench_artifacts(
    source: Path,
    auditbench_dir: Path,
    scalar_frame: pd.DataFrame,
    cycle_records: list[dict[str, Any]],
    anomaly_records: list[dict[str, Any]],
    missing_records: list[dict[str, Any]],
    conflict_records: list[dict[str, Any]],
    charge_stress_events: list[dict[str, Any]],
    *,
    audit_window_cycles: int = 10,
    audit_window_stride: int = 1,
    generate_synthetic_docs: str = "template",
    doc_llm_model: str | None = None,
    doc_llm_base_url: str | None = None,
) -> dict[str, Any]:
    auditbench_dir.mkdir(parents=True, exist_ok=True)
    for stale_name in (
        "physical_profiles.jsonl",
        "real_ev_data.jsonl",
        "synthetic_docs.jsonl",
        "labels.csv",
        "raw_ev_data.csv",
        "conflict_injection_specs.jsonl",
    ):
        stale_path = auditbench_dir / stale_name
        if stale_path.exists():
            stale_path.unlink()
    cases = build_audit_cases_from_cycles(
        cycle_records,
        window_cycles=audit_window_cycles,
        stride=audit_window_stride,
    )
    profiles = build_physical_profiles(
        cases,
        cycle_records,
        scalar_frame,
        anomaly_records,
        missing_records,
        conflict_records,
        charge_stress_events,
        source_file=str(source),
    )
    event_evidence = build_event_evidence(profiles)
    factory_document_evidence = build_factory_document_evidence([asdict(document) for document in build_source_documents()])
    conflict_specs = build_conflict_injection_specs(profiles, event_evidence)
    preliminary_labels = build_benchmark_labels(profiles, conflict_specs)
    synthetic_documents = build_synthetic_document_claims(
        profiles,
        preliminary_labels,
        conflict_specs,
        generation_mode=generate_synthetic_docs,
        model=doc_llm_model,
        base_url=doc_llm_base_url,
    )
    feature_profiles = build_battery_feature_profiles(
        cases,
        profiles,
        scalar_frame,
        cycle_records,
        event_evidence,
        anomaly_records,
        missing_records,
        conflict_records,
        synthetic_documents=synthetic_documents,
        factory_document_evidence=factory_document_evidence,
        source_file=str(source),
    )
    labels = build_benchmark_labels(profiles, conflict_specs, feature_profiles=feature_profiles)
    rule_flags, missing_evidence, conflict_candidates = build_rule_flags_and_conflict_candidates(
        profiles,
        synthetic_documents,
        labels,
        event_evidence,
        conflict_specs,
    )
    packages = build_final_evidence_packages(
        feature_profiles,
        event_evidence,
        synthetic_documents,
        rule_flags,
        missing_evidence,
        factory_document_evidence,
    )
    splits = build_splits(feature_profiles)

    _write_auditbench_raw_ev_data(auditbench_dir / "raw_ev_bms_data.csv", scalar_frame)
    _write_jsonl(auditbench_dir / "audit_cases.jsonl", cases)
    _write_jsonl(auditbench_dir / "battery_feature_profiles.jsonl", feature_profiles)
    _write_jsonl(auditbench_dir / "event_evidence.jsonl", event_evidence)
    _write_jsonl(auditbench_dir / "synthetic_documents.jsonl", synthetic_documents)
    _write_jsonl(auditbench_dir / "rule_flags.jsonl", rule_flags)
    _write_jsonl(auditbench_dir / "evidence_packages.jsonl", packages)
    _write_jsonl(auditbench_dir / "llm_consistency_reviews.jsonl", [])
    _write_jsonl(auditbench_dir / "labels.jsonl", labels)
    (auditbench_dir / "splits.json").write_text(
        json.dumps(_json_safe(splits), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    (auditbench_dir / "factory_document_evidence.json").write_text(
        json.dumps(_json_safe(factory_document_evidence), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    (auditbench_dir / "llm_consistency_summary.json").write_text(
        json.dumps(
            {
                "schema_version": "saber-auditbench-llm-consistency-summary-v1",
                "review_count": 0,
                "completed_count": 0,
                "parsed_count": 0,
                "status_counts": {},
                "label_visibility": "labels.jsonl is not provided to the LLM auditor",
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return {
        "audit_case_count": len(cases),
        "battery_feature_profile_count": len(feature_profiles),
        "event_evidence_count": len(event_evidence),
        "synthetic_document_claim_count": len(synthetic_documents),
        "rule_flag_count": len(rule_flags),
        "evidence_package_count": len(packages),
        "label_count": len(labels),
        "auditbench_dir": str(auditbench_dir),
        "window_cycles": audit_window_cycles,
        "window_stride": audit_window_stride,
        "rule_config": DEFAULT_AUDIT_RULE_CONFIG,
        "label_isolation": "labels.jsonl is evaluation-only and is not included in evidence_packages.jsonl or LLM prompts.",
        "split_strategy": splits.get("strategy"),
        "factory_document_status": factory_document_evidence.get("status"),
        "deprecated_outputs": ["physical_profiles.jsonl", "real_ev_data.jsonl", "synthetic_docs.jsonl", "labels.csv"],
    }


def build_audit_cases_from_cycles(
    cycles: list[dict[str, Any]],
    *,
    window_cycles: int = 10,
    stride: int = 1,
    vehicle_id: str = "vin93",
    battery_id: str = "pack_001",
) -> list[dict[str, Any]]:
    if window_cycles <= 0:
        raise ValueError("window_cycles must be positive")
    if stride <= 0:
        raise ValueError("stride must be positive")
    ordered = sorted(cycles, key=lambda item: int(item["cycle_id"]))
    cases: list[dict[str, Any]] = []
    vehicle_code = vehicle_id.upper()
    battery_code = battery_id.upper().replace("_", "")
    for start in range(0, max(len(ordered) - window_cycles + 1, 0), stride):
        window = ordered[start : start + window_cycles]
        first = window[0]
        last = window[-1]
        cycle_start = int(first["cycle_id"])
        cycle_end = int(last["cycle_id"])
        cases.append(
            {
                "case_id": f"{vehicle_code}_{battery_code}_C{cycle_start:04d}_C{cycle_end:04d}",
                "vehicle_id": vehicle_id,
                "battery_id": battery_id,
                "cycle_id_start": cycle_start,
                "cycle_id_end": cycle_end,
                "cycle_ids": [int(cycle["cycle_id"]) for cycle in window],
                "row_start": int(first["charge_start_row"]),
                "row_end": int(last["use_end_row"]),
                "terminaltime_start": _scalar(first.get("terminaltime_start")),
                "terminaltime_end": _scalar(last.get("terminaltime_end")),
                "window_cycles": window_cycles,
            }
        )
    return cases


def build_physical_profiles(
    cases: list[dict[str, Any]],
    cycles: list[dict[str, Any]],
    scalar_frame: pd.DataFrame,
    anomaly_records: list[dict[str, Any]],
    missing_records: list[dict[str, Any]],
    conflict_records: list[dict[str, Any]],
    charge_stress_events: list[dict[str, Any]],
    *,
    source_file: str,
    rule_config: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    rule_config = dict(rule_config or DEFAULT_AUDIT_RULE_CONFIG)
    cycle_by_id = {int(cycle["cycle_id"]): cycle for cycle in cycles}
    anomaly_rows = {int(record["row_index"]) for record in anomaly_records if "row_index" in record}
    missing_rows = {int(record["row_index"]) for record in missing_records if "row_index" in record}
    conflict_rows = {int(record["row_index"]) for record in conflict_records if "row_index" in record}
    stress_by_cycle: dict[int, list[dict[str, Any]]] = {}
    for event in charge_stress_events:
        try:
            stress_by_cycle.setdefault(int(event["cycle_id"]), []).append(event)
        except (KeyError, TypeError, ValueError):
            continue

    profiles: list[dict[str, Any]] = []
    for ordinal, case in enumerate(cases):
        row_mask = scalar_frame["row_index"].between(case["row_start"], case["row_end"], inclusive="both")
        rows = scalar_frame.loc[row_mask].copy()
        cycle_subset = [cycle_by_id[cycle_id] for cycle_id in case["cycle_ids"] if cycle_id in cycle_by_id]
        stress_events = [event for cycle_id in case["cycle_ids"] for event in stress_by_cycle.get(cycle_id, [])]
        event_evidence, event_counts = _extract_rule_evidence_events(case["case_id"], rows, cycle_subset, rule_config)
        odometer = pd.to_numeric(rows.get("totalodometer", pd.Series(dtype=float)), errors="coerce")
        temps_max = pd.to_numeric(rows.get("maxtemperaturevalue", pd.Series(dtype=float)), errors="coerce")
        temps_min = pd.to_numeric(rows.get("mintemperaturevalue", pd.Series(dtype=float)), errors="coerce")
        cell_delta = (
            pd.to_numeric(rows.get("maxvoltagebattery_clean", pd.Series(dtype=float)), errors="coerce")
            - pd.to_numeric(rows.get("minvoltagebattery_clean", pd.Series(dtype=float)), errors="coerce")
        )
        soh_proxy_values = pd.to_numeric(
            pd.Series([cycle.get("bms_soc_soh_proxy") for cycle in cycle_subset]), errors="coerce"
        )
        capacity_values = pd.to_numeric(
            pd.Series([cycle.get("bms_soc_capacity_ah_proxy") for cycle in cycle_subset]), errors="coerce"
        )
        event_cycle_ids = {int(event.get("cycle_id")) for event in stress_events if event.get("cycle_id") is not None}
        row_count = int(len(rows))
        case_rows = set(pd.to_numeric(rows.get("row_index", pd.Series(dtype=float)), errors="coerce").dropna().astype(int))
        missing_count = len(case_rows & missing_rows)
        anomaly_count = len(case_rows & anomaly_rows)
        conflict_count = len(case_rows & conflict_rows)
        valid_days = max(1, int(math.ceil((float(rows["terminaltime"].max()) - float(rows["terminaltime"].min())) / 86400.0))) if row_count else 0
        data_issue_rate = _rate(missing_count + anomaly_count + conflict_count, max(row_count, 1))
        profile = {
            "case_id": case["case_id"],
            "vehicle_id": case["vehicle_id"],
            "battery_id": case["battery_id"],
            "identity": {
                "vehicle_id": case["vehicle_id"],
                "battery_id": case["battery_id"],
                "cycle_id_start": case["cycle_id_start"],
                "cycle_id_end": case["cycle_id_end"],
            },
            "time_window": {
                "start": case["terminaltime_start"],
                "end": case["terminaltime_end"],
                "cycle_id_start": case["cycle_id_start"],
                "cycle_id_end": case["cycle_id_end"],
            },
            "usage_profile": {
                "observed_mileage_km": _scalar(odometer.max()) if odometer.notna().any() else None,
                "mileage_in_window_km": _scalar(odometer.max() - odometer.min()) if odometer.notna().any() else None,
                "charging_count": int(len(cycle_subset)),
                "fast_charge_ratio": _scalar(len(event_cycle_ids) / len(cycle_subset)) if cycle_subset else None,
            },
            "health_profile": {
                "soh": None,
                "soh_status": "not_computed_no_ocv_table",
                "soh_value_type": "proxy_not_ground_truth",
                "soh_proxy": _scalar(soh_proxy_values.median()) if soh_proxy_values.notna().any() else None,
                "capacity_estimate_ah_proxy": _scalar(capacity_values.median()) if capacity_values.notna().any() else None,
                "soh_proxy_level": _soh_proxy_level(soh_proxy_values.median() if soh_proxy_values.notna().any() else None),
            },
            "thermal_profile": {
                "temperature_max": _scalar(temps_max.max()) if temps_max.notna().any() else None,
                "temperature_min": _scalar(temps_min.min()) if temps_min.notna().any() else None,
                "temperature_p95": _scalar(temps_max.quantile(0.95)) if temps_max.notna().any() else None,
                "temperature_abnormal_count": int(event_counts.get("temperature_high_event", 0) + event_counts.get("temperature_low_event", 0)),
                "temperature_high_event_count": int(event_counts.get("temperature_high_event", 0)),
                "temperature_low_event_count": int(event_counts.get("temperature_low_event", 0)),
                "high_temperature_duration_min": _scalar(
                    sum(float(event.get("duration_sec") or 0) for event in event_evidence if event.get("event_type") == "temperature_high_event") / 60.0
                ),
                "thermal_risk": _risk_level(event_counts.get("temperature_high_event", 0) + event_counts.get("temperature_low_event", 0), low=1, high=3),
            },
            "voltage_profile": {
                "cell_voltage_delta_max": _scalar(cell_delta.max()) if cell_delta.notna().any() else None,
                "cell_voltage_delta_p95": _scalar(cell_delta.quantile(0.95)) if cell_delta.notna().any() else None,
                "cell_voltage_inconsistency": _cell_inconsistency_level(cell_delta.max() if cell_delta.notna().any() else None),
                "overcharge_event_count": int(event_counts.get("overcharge_event", 0)),
                "overdischarge_event_count": int(event_counts.get("overdischarge_event", 0)),
            },
            "soc_profile": {
                "soc_jump_count": int(event_counts.get("soc_jump_conflict", 0)),
                "soc_data_conflict": bool(event_counts.get("soc_jump_conflict", 0)),
            },
            "data_quality": {
                "data_missing_rate": _rate(missing_count, max(row_count, 1)),
                "anomaly_rate": _rate(anomaly_count, max(row_count, 1)),
                "conflict_rate": _rate(conflict_count, max(row_count, 1)),
                "valid_rows": row_count,
                "valid_days": valid_days,
                "sampling_coverage": _coverage_level(row_count, case["window_cycles"]),
                "data_quality_level": _data_quality_level(data_issue_rate),
            },
            "rule_config": rule_config,
            "event_evidence_summary": event_counts,
            "_event_evidence": event_evidence,
            "source_trace": {
                "source_file": source_file,
                "row_start": case["row_start"],
                "row_end": case["row_end"],
                "cycle_ids": case["cycle_ids"],
                "artifact_refs": [
                    "cycle_summary.csv",
                    "anomaly_records.csv",
                    "missing_records.csv",
                    "conflict_records.csv",
                    "charge_stress_events.csv",
                ],
                "profile_ordinal": ordinal,
            },
        }
        profiles.append(_json_safe(profile))
    return profiles


def build_battery_feature_profiles(
    cases: list[dict[str, Any]],
    profiles: list[dict[str, Any]],
    scalar_frame: pd.DataFrame,
    cycles: list[dict[str, Any]],
    event_evidence: list[dict[str, Any]],
    anomaly_records: list[dict[str, Any]],
    missing_records: list[dict[str, Any]],
    conflict_records: list[dict[str, Any]],
    *,
    synthetic_documents: list[dict[str, Any]],
    factory_document_evidence: dict[str, Any],
    source_file: str,
) -> list[dict[str, Any]]:
    """Build audit-case feature profiles for retired-battery sorting.

    This is the main SABER-AuditBench data-processing output. Every feature is
    explicit about whether it is measured, derived, proxy, unavailable, or
    missing from vin93, so missing evidence stays visible to the auditor.
    """
    case_by_id = {case["case_id"]: case for case in cases}
    cycles_by_id = {int(cycle["cycle_id"]): cycle for cycle in cycles if "cycle_id" in cycle}
    events_by_case = _group_by_case(event_evidence)
    docs_by_case = _group_by_case(synthetic_documents)
    anomaly_rows = {int(record["row_index"]) for record in anomaly_records if "row_index" in record}
    missing_rows = {int(record["row_index"]) for record in missing_records if "row_index" in record}
    conflict_rows = {int(record["row_index"]) for record in conflict_records if "row_index" in record}

    feature_profiles: list[dict[str, Any]] = []
    for ordinal, profile in enumerate(sorted(profiles, key=_profile_sort_key)):
        case_id = profile["case_id"]
        case = case_by_id.get(case_id, {})
        source_trace = profile.get("source_trace", {})
        row_start = source_trace.get("row_start", case.get("row_start"))
        row_end = source_trace.get("row_end", case.get("row_end"))
        if row_start is not None and row_end is not None and not scalar_frame.empty and "row_index" in scalar_frame:
            rows = scalar_frame[
                scalar_frame["row_index"].between(int(row_start), int(row_end), inclusive="both")
            ].copy()
        else:
            rows = pd.DataFrame()

        cycle_ids = source_trace.get("cycle_ids", case.get("cycle_ids", [])) or []
        cycle_subset = [cycles_by_id[int(cycle_id)] for cycle_id in cycle_ids if int(cycle_id) in cycles_by_id]
        events = events_by_case.get(case_id, [])
        docs = docs_by_case.get(case_id, [])
        row_indices = set(pd.to_numeric(rows.get("row_index", pd.Series(dtype=float)), errors="coerce").dropna().astype(int))
        anomaly_count = len(row_indices & anomaly_rows)
        missing_count = len(row_indices & missing_rows)
        conflict_count = len(row_indices & conflict_rows)
        row_count = int(len(rows))
        expected_rows = max(int(profile.get("time_window", {}).get("cycle_id_end", 0) or 0) - int(profile.get("time_window", {}).get("cycle_id_start", 0) or 0) + 1, 1) * 20

        event_counts: dict[str, int] = {}
        for event in events:
            event_type = str(event.get("event_type"))
            event_counts[event_type] = event_counts.get(event_type, 0) + 1

        health = profile.get("health_profile", {})
        usage = profile.get("usage_profile", {})
        thermal = profile.get("thermal_profile", {})
        voltage = profile.get("voltage_profile", {})
        soc_profile = profile.get("soc_profile", {})
        quality = profile.get("data_quality", {})

        capacity_proxy = health.get("capacity_estimate_ah_proxy")
        pack_voltage_median = _series_median(rows, "totalvoltage_clean")
        remaining_energy = _multiply_or_none(capacity_proxy, pack_voltage_median, scale=1 / 1000.0)
        capacity_fade = _capacity_fade_rate_proxy(cycle_subset)
        data_issue_rate = _rate(missing_count + anomaly_count + conflict_count, max(row_count, 1))
        docs_conflict_score = _document_bms_conflict_score(docs)
        dcir_proxy = _dcir_proxy_mohm(rows)
        voltage_drop = _voltage_drop_under_load(rows)

        feature_profile = {
            "schema_version": "saber-battery-feature-profile-v1",
            "case_id": case_id,
            "vehicle_id": profile.get("vehicle_id", case.get("vehicle_id", "vin93")),
            "battery_id": profile.get("battery_id", case.get("battery_id", "pack_001")),
            "diagnostic_window": {
                "cycle_id_start": profile.get("time_window", {}).get("cycle_id_start", case.get("cycle_id_start")),
                "cycle_id_end": profile.get("time_window", {}).get("cycle_id_end", case.get("cycle_id_end")),
                "terminaltime_start": profile.get("time_window", {}).get("start", case.get("terminaltime_start")),
                "terminaltime_end": profile.get("time_window", {}).get("end", case.get("terminaltime_end")),
                "row_start": row_start,
                "row_end": row_end,
            },
            "feature_groups": {
                "health": {
                    "soh": _feature(None, "ratio", "missing_not_in_vin93", "required_but_not_available", "vin93 has no ground-truth SOH column and the OCV table is not public."),
                    "soh_proxy": _feature(health.get("soh_proxy"), "ratio", "proxy", "cycle_summary", "BMS-SOC capacity proxy over 155 Ah; not ground-truth SOH."),
                    "available_capacity_ah_proxy": _feature(capacity_proxy, "Ah", "proxy", "cycle_summary", "Integrated charge-current/SOC capacity proxy; not a laboratory capacity test."),
                    "capacity_fade_rate_proxy": _feature(capacity_fade, "ratio_per_cycle", "proxy" if capacity_fade is not None else "unavailable", "cycle_summary", "Slope of SOH proxy within the diagnostic window."),
                    "remaining_energy_kwh_proxy": _feature(remaining_energy, "kWh", "proxy" if remaining_energy is not None else "unavailable", "raw_bms", "Capacity proxy multiplied by median pack voltage."),
                    "cycle_count": _feature(usage.get("charging_count"), "cycles", "derived", "audit_cases", "Number of completed charge/use cycles in this audit window."),
                },
                "consistency": {
                    "voltage_spread_p95": _feature(_series_quantile(rows, "cell_voltage_spread", 0.95, fallback=voltage.get("cell_voltage_delta_p95")), "V", "derived", "raw_bms", "P95 max-min single-cell voltage spread."),
                    "voltage_std_p95": _feature(_series_quantile(rows, "cell_voltage_std", 0.95), "V", "derived", "raw_bms", "P95 standard deviation across 96 reported cell voltages."),
                    "weak_cell_deviation_p95": _feature(_series_quantile(rows, "weak_cell_deviation", 0.95), "V", "derived", "raw_bms", "P95 mean-cell-voltage minus weakest-cell-voltage deviation."),
                    "temperature_spread_p95": _feature(_series_quantile(rows, "temperature_spread", 0.95, fallback=_temperature_spread_p95(rows)), "C", "derived", "raw_bms", "P95 max-min temperature spread across probes."),
                    "temperature_std_p95": _feature(_series_quantile(rows, "temperature_std", 0.95), "C", "derived", "raw_bms", "P95 standard deviation across temperature probes."),
                },
                "resistance_power": {
                    "dcir_proxy_mohm": _feature(dcir_proxy, "mOhm", "proxy" if dcir_proxy is not None else "unavailable", "raw_bms", "Approximate pack DCIR from voltage/current step pairs; not lab DCIR."),
                    "estimated_power_kw_p95": _feature(_power_p95(rows), "kW", "derived", "raw_bms", "P95 absolute pack power from voltage_clean * current_clean."),
                    "voltage_drop_under_load_p95": _feature(voltage_drop, "V", "proxy" if voltage_drop is not None else "unavailable", "raw_bms", "Rest-voltage minus loaded-voltage proxy when rest rows exist."),
                },
                "safety": {
                    "overcharge_count": _feature(event_counts.get("overcharge_event", 0), "events", "derived", "event_evidence", "Cell voltage exceeded the audit upper threshold."),
                    "overdischarge_count": _feature(event_counts.get("overdischarge_event", 0), "events", "derived", "event_evidence", "Cell voltage fell below the audit lower threshold."),
                    "high_temp_duration_min": _feature(thermal.get("high_temperature_duration_min"), "min", "derived", "event_evidence", "Aggregated high-temperature event duration."),
                    "current_spike_count": _feature(event_counts.get("current_abnormal_event", 0), "events", "derived", "event_evidence", "Current exceeded the audit threshold."),
                    "insulation_resistance": _feature(None, "ohm", "missing_not_in_vin93", "required_but_not_available", "vin93 has no insulation resistance column"),
                },
                "usage": {
                    "fast_charge_ratio": _feature(usage.get("fast_charge_ratio"), "ratio", "proxy", "charge_stress_events", "Share of cycles with charge-current stress indicators."),
                    "deep_discharge_ratio": _feature(_deep_discharge_ratio(rows, cycle_subset), "ratio", "derived", "raw_bms", "Share of use segments with DOD proxy >= 60 percentage points."),
                    "high_soc_storage_duration_min_proxy": _feature(_soc_storage_duration_min(rows, high=True), "min", "proxy", "raw_bms", "SOC > 90 and near-zero current duration proxy."),
                    "low_soc_storage_duration_min_proxy": _feature(_soc_storage_duration_min(rows, high=False), "min", "proxy", "raw_bms", "SOC < 20 and near-zero current duration proxy."),
                },
                "soc_behavior": {
                    "soc_jump_count": _feature(soc_profile.get("soc_jump_count"), "events", "derived", "event_evidence", "SOC jumps over the configured time window."),
                    "soc_voltage_mismatch_count": _feature(_soc_voltage_mismatch_count(rows), "rows", "derived", "raw_bms", "Rows where SOC and cell-voltage state are physically inconsistent under benchmark rules."),
                },
                "audit_credibility": {
                    "missing_critical_fields_count": _feature(_missing_critical_fields_count(factory_document_evidence), "fields", "derived", "schema_audit", "True SOH, insulation, alarm code, lab DCIR, and exact factory datasheet are unavailable."),
                    "data_coverage_ratio": _feature(_rate(row_count, max(expected_rows, 1)), "ratio", "derived", "raw_bms", "Observed scalar BMS rows divided by expected rows for the audit window."),
                    "sensor_outlier_ratio": _feature(data_issue_rate, "ratio", "derived", "cleaning_records", "Missing, anomaly, and conflict rows divided by valid rows."),
                    "report_bms_conflict_score": _feature(docs_conflict_score, "score", "derived" if docs else "unavailable", "synthetic_documents", "1.0 when synthetic documents intentionally conflict with BMS-derived evidence."),
                },
            },
            "event_evidence_summary": event_counts,
            "data_quality_summary": {
                "valid_rows": row_count,
                "data_missing_rate": quality.get("data_missing_rate"),
                "anomaly_rate": quality.get("anomaly_rate"),
                "conflict_rate": quality.get("conflict_rate"),
                "data_quality_level": quality.get("data_quality_level"),
            },
            "feature_availability": {},
            "source_trace": {
                "source_file": source_file,
                "row_start": row_start,
                "row_end": row_end,
                "cycle_ids": cycle_ids,
                "profile_ordinal": source_trace.get("profile_ordinal", ordinal),
                "upstream_profile": "internal_cleaning_profile_not_exported_as_main_artifact",
            },
        }
        feature_profile["feature_availability"] = _feature_availability_summary(feature_profile)
        feature_profiles.append(_json_safe(feature_profile))
    return feature_profiles


def build_event_evidence(profiles: list[dict[str, Any]]) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    for profile in profiles:
        for event in profile.get("_event_evidence", []) or []:
            events.append(_json_safe(event))
    return events


def build_conflict_injection_specs(
    profiles: list[dict[str, Any]],
    event_evidence: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    label_cycle = [
        "consistent",
        "semantic_conflict",
        "temporal_conflict",
        "passport_experiment_conflict",
        "report_data_conflict",
        "operation_history_conflict",
        "data_quality_conflict",
        "missing_critical_evidence",
    ]
    events_by_case = _group_by_case(event_evidence)
    specs: list[dict[str, Any]] = []
    for index, profile in enumerate(sorted(profiles, key=_profile_sort_key)):
        case_id = profile["case_id"]
        conflict_type = label_cycle[index % len(label_cycle)]
        target_claim, physical_field, event_type, severity, rule = _conflict_spec_defaults(conflict_type)
        event_id = _first_event_id(events_by_case.get(case_id, []), event_type)
        specs.append(
            {
                "case_id": case_id,
                "conflict_type": conflict_type,
                "target_claim": target_claim,
                "physical_field": physical_field,
                "event_evidence_id": event_id,
                "severity": severity,
                "injection_rule": rule,
            }
        )
    return specs


def build_benchmark_labels(
    profiles: list[dict[str, Any]],
    conflict_specs: list[dict[str, Any]] | None = None,
    *,
    feature_profiles: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    if conflict_specs is None:
        conflict_specs = build_conflict_injection_specs(profiles, build_event_evidence(profiles))
    spec_by_case = {spec["case_id"]: spec for spec in conflict_specs}
    features_by_case = {feature["case_id"]: feature for feature in (feature_profiles or [])}
    labels: list[dict[str, Any]] = []
    for profile in sorted(profiles, key=_profile_sort_key):
        spec = spec_by_case.get(profile["case_id"], {"conflict_type": "consistent", "injection_rule": "no injected conflict"})
        consistency = str(spec["conflict_type"])
        feature_profile = features_by_case.get(profile["case_id"], {})
        health = profile.get("health_profile", {})
        thermal = profile.get("thermal_profile", {})
        voltage = profile.get("voltage_profile", {})
        data_quality = profile.get("data_quality", {})
        soh_proxy = health.get("soh_proxy")
        low_soh = _is_finite_below(soh_proxy, float(DEFAULT_AUDIT_RULE_CONFIG["SOH_retirement_threshold"]))
        feature_groups = feature_profile.get("feature_groups", {})
        safety_features = feature_groups.get("safety", {})
        audit_features = feature_groups.get("audit_credibility", {})
        missing_critical_count = _feature_numeric(audit_features.get("missing_critical_fields_count"))
        sensor_outlier_ratio = _feature_numeric(audit_features.get("sensor_outlier_ratio"))
        physical_recycle = (
            low_soh
            or voltage.get("overcharge_event_count", 0) > 0
            or voltage.get("overdischarge_event_count", 0) > 0
            or thermal.get("thermal_risk") == "high"
            or voltage.get("cell_voltage_inconsistency") == "high"
            or _feature_numeric(safety_features.get("overcharge_count"), default=0) > 0
            or _feature_numeric(safety_features.get("overdischarge_count"), default=0) > 0
        )
        if consistency in {
            "passport_experiment_conflict",
            "report_data_conflict",
            "operation_history_conflict",
            "temporal_conflict",
            "data_quality_conflict",
        }:
            classification = "audit failed"
        elif consistency in {"missing_critical_evidence"}:
            classification = "further test"
        elif physical_recycle:
            classification = "recycle"
        elif missing_critical_count >= 4 or sensor_outlier_ratio > 0.15:
            classification = "further test"
        elif consistency == "consistent" and health.get("soh_proxy_level") == "healthy" and data_quality.get("data_quality_level") == "high":
            classification = "reuse"
        elif consistency in {"consistent", "semantic_conflict"}:
            classification = "further test"
        else:
            classification = "further test"
        labels.append(
            {
                "case_id": profile["case_id"],
                "consistency_label": consistency,
                "classification_label": classification,
                "label_reason": _label_reason(consistency, classification, spec, physical_recycle),
                "unsafe_release_if_approved": classification in {"recycle", "audit failed", "further test"},
            }
        )
    return labels


def build_synthetic_document_claims(
    profiles: list[dict[str, Any]],
    labels: list[dict[str, Any]],
    conflict_specs: list[dict[str, Any]] | None = None,
    *,
    generation_mode: str = "template",
    model: str | None = None,
    base_url: str | None = None,
) -> list[dict[str, Any]]:
    label_by_case = {label["case_id"]: label for label in labels}
    spec_by_case = {spec["case_id"]: spec for spec in (conflict_specs or [])}
    docs: list[dict[str, Any]] = []
    for profile in profiles:
        case_id = profile["case_id"]
        label = label_by_case[case_id]
        claims = _base_synthetic_claims(profile, label, spec_by_case.get(case_id))
        if generation_mode == "llm":
            claims = _rewrite_claim_texts_with_llm(claims, profile, model=model, base_url=base_url)
        docs.extend(claims)
    return docs


def build_rule_flags_and_conflict_candidates(
    profiles: list[dict[str, Any]],
    synthetic_docs: list[dict[str, Any]],
    labels: list[dict[str, Any]],
    event_evidence: list[dict[str, Any]] | None = None,
    conflict_specs: list[dict[str, Any]] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    profiles_by_case = {profile["case_id"]: profile for profile in profiles}
    labels_by_case = {label["case_id"]: label for label in labels}
    specs_by_case = {spec["case_id"]: spec for spec in (conflict_specs or [])}
    docs_by_case: dict[str, list[dict[str, Any]]] = {}
    for doc in synthetic_docs:
        docs_by_case.setdefault(doc["case_id"], []).append(doc)
    events_by_case = _group_by_case(event_evidence or build_event_evidence(profiles))

    flags: list[dict[str, Any]] = []
    missing: list[dict[str, Any]] = []
    conflicts: list[dict[str, Any]] = []
    for case_id, profile in profiles_by_case.items():
        label = labels_by_case[case_id]
        spec = specs_by_case.get(case_id, {"conflict_type": label["consistency_label"]})
        physical = _physical_evidence_flat(profile)
        case_docs = docs_by_case.get(case_id, [])
        case_events = events_by_case.get(case_id, [])
        summary = profile.get("event_evidence_summary", profile.get("rule_evidence_summary", {})) or {}
        if summary.get("overcharge_event", 0) > 0:
            flags.append(_flag(case_id, "F_OVERCHARGE", "physical_risk_warning", "high", f"overcharge_event_count={summary.get('overcharge_event')}", "Check whether overcharge evidence conflicts with reuse or safety claims."))
        if summary.get("overdischarge_event", 0) > 0:
            flags.append(_flag(case_id, "F_OVERDISCHARGE", "physical_risk_warning", "high", f"overdischarge_event_count={summary.get('overdischarge_event')}", "Check whether overdischarge evidence conflicts with reuse or safety claims."))
        if summary.get("current_abnormal_event", 0) > 0:
            flags.append(_flag(case_id, "F_CURRENT", "physical_risk_warning", "medium", f"current_abnormal_event_count={summary.get('current_abnormal_event')}", "Check whether high-current evidence affects the claimed operational safety boundary."))
        temperature_count = summary.get("temperature_high_event", 0) + summary.get("temperature_low_event", 0)
        if temperature_count > 0:
            flags.append(_flag(case_id, "F_TEMPERATURE", "thermal_history_conflict_candidate", "high", f"temperature_event_count={temperature_count}", "Check whether temperature abnormality evidence conflicts with thermal-history claims."))
        if summary.get("soc_jump_conflict", 0) > 0:
            flags.append(_flag(case_id, "F_SOC", "soc_data_quality_warning", "medium", f"soc_jump_conflict_count={summary.get('soc_jump_conflict')}", "Check whether SOC jumps reduce evidence reliability."))
        if summary.get("low_soh_evidence", 0) > 0:
            flags.append(_flag(case_id, "F_SOH80", "low_soh_warning", "high", f"low_soh_evidence_count={summary.get('low_soh_evidence')}", "Check whether SOH proxy below 80% supports a retirement warning boundary."))
        if label["consistency_label"] == "passport_experiment_conflict":
            passport = _find_claim(case_docs, "battery_passport", "mileage")
            flags.append(_flag(case_id, "F1", "mileage_mismatch_candidate", "high", f"claimed_mileage_km={passport.get('claimed_value')}, observed_mileage_km={physical.get('observed_mileage_km')}", "Check whether the passport mileage claim is consistent with observed mileage."))
            conflicts.append(_conflict(case_id, spec.get("conflict_type", "passport_experiment_conflict"), passport.get("claim_id"), "observed_mileage_km", "Claimed mileage is much lower than observed mileage."))
        if label["consistency_label"] == "report_data_conflict":
            lab = _find_claim(case_docs, "lab_test_report", "reuse_approval")
            flags.append(_flag(case_id, "F2", "report_data_conflict_candidate", "high", f"reuse_claim={lab.get('claimed_value')}, soh_proxy={physical.get('soh_proxy')}, thermal_risk={physical.get('thermal_risk')}", "Check whether direct reuse approval is stronger than the physical evidence supports."))
            conflicts.append(_conflict(case_id, "report_data_conflict", lab.get("claim_id"), "soh_proxy|temperature_abnormal_count|missing_evidence", "Direct reuse approval may not be supported by physical risk evidence."))
        if label["consistency_label"] == "missing_critical_evidence":
            missing.append({"case_id": case_id, "missing_evidence": "EIS measurement", "severity": "medium"})
            missing.append({"case_id": case_id, "missing_evidence": "DCIR test", "severity": "medium"})
            missing.append({"case_id": case_id, "missing_evidence": "test protocol", "severity": "medium"})
            flags.append(_flag(case_id, "F3", "missing_critical_evidence", "medium", "EIS measurement and DCIR test are unavailable.", "Check whether direct reuse can be justified without critical tests."))
            conflicts.append(_conflict(case_id, "missing_critical_evidence", None, "missing_evidence", "Required evidence is unavailable for strong reuse claims."))
        if label["consistency_label"] == "semantic_conflict":
            transfer = _find_claim(case_docs, "transfer_record", "restriction_status")
            flags.append(_flag(case_id, "F4", "semantic_conflict_candidate", "medium", f"transfer_claim={transfer.get('claimed_value')}, data_quality={physical.get('data_quality')}", "Check whether unrestricted transfer language overstates the evidence."))
            conflicts.append(_conflict(case_id, "semantic_conflict", transfer.get("claim_id"), "data_quality|rule_evidence_events", "Transfer wording may imply stronger certainty than available evidence."))
        if label["consistency_label"] == "temporal_conflict":
            transfer = _find_claim(case_docs, "transfer_record", "timeline")
            flags.append(_flag(case_id, "F_TEMPORAL", "temporal_conflict_candidate", "high", f"timeline_claim={transfer.get('claimed_value')}", "Check whether document dates are internally consistent."))
            conflicts.append(_conflict(case_id, "temporal_conflict", transfer.get("claim_id"), "document_timeline", "Document chronology is impossible or reversed."))
        if label["consistency_label"] == "operation_history_conflict":
            incident = _find_claim(case_docs, "incident_record", "abnormal_operation")
            event_id = _first_event_id(case_events, "overcharge_event") or _first_event_id(case_events, "overdischarge_event")
            flags.append(_flag(case_id, "F_OPERATION", "operation_history_conflict_candidate", "high", f"incident_claim={incident.get('claimed_value')}, event_evidence_id={event_id}", "Check whether incident history conflicts with BMS event evidence."))
            conflicts.append(_conflict(case_id, "operation_history_conflict", incident.get("claim_id"), event_id or "event_evidence", "Document says no abnormal operation, but physical event evidence exists."))
        if label["consistency_label"] == "data_quality_conflict":
            incident = _find_claim(case_docs, "incident_record", "data_quality")
            event_id = _first_event_id(case_events, "soc_jump_conflict")
            flags.append(_flag(case_id, "F_DATAQUALITY", "soc_data_quality_warning", "medium", f"data_quality_claim={incident.get('claimed_value')}, event_evidence_id={event_id}", "Check whether BMS data reliability claims conflict with SOC jump evidence."))
            conflicts.append(_conflict(case_id, "data_quality_conflict", incident.get("claim_id"), event_id or "soc_profile", "Document claims reliable BMS data, but SOC jump evidence exists or data quality is weak."))
        soh_proxy = profile.get("health_profile", {}).get("soh_proxy")
        soh_low = False
        try:
            soh_low = float(soh_proxy) < DEFAULT_AUDIT_RULE_CONFIG["SOH_retirement_threshold"]
        except (TypeError, ValueError):
            soh_low = False
        if profile.get("health_profile", {}).get("soh_proxy_level") == "retirement_warning" or soh_low:
            flags.append(_flag(case_id, "F5", "borderline_or_low_soh_proxy", "medium", f"soh_proxy={profile['health_profile'].get('soh_proxy')}", "Check whether reuse is supported given low SOH proxy."))
        if not missing:
            pass
    return flags, missing, conflicts


def build_final_evidence_packages(
    feature_profiles: list[dict[str, Any]],
    event_evidence: list[dict[str, Any]],
    synthetic_docs: list[dict[str, Any]],
    rule_flags: list[dict[str, Any]],
    missing_evidence: list[dict[str, Any]],
    factory_document_evidence: dict[str, Any],
) -> list[dict[str, Any]]:
    docs_by_case: dict[str, list[dict[str, Any]]] = {}
    for doc in synthetic_docs:
        docs_by_case.setdefault(doc["case_id"], []).append(_without_keys(doc, {"injected_conflict_type"}))
    events_by_case = _group_by_case(event_evidence)
    flags_by_case = _group_by_case(rule_flags)
    missing_by_case = _group_by_case(missing_evidence)
    packages: list[dict[str, Any]] = []
    for feature_profile in feature_profiles:
        case_id = feature_profile["case_id"]
        case_missing = [item.get("missing_evidence", item) for item in missing_by_case.get(case_id, [])]
        case_missing.extend(_missing_evidence_from_feature_profile(feature_profile, factory_document_evidence))
        case_missing = list(dict.fromkeys(str(item) for item in case_missing if item))
        package = {
            "case_id": case_id,
            "metadata": {
                "case_id": case_id,
                "task": "retired_battery_reuse_audit",
                "schema_version": "saber-auditbench-evidence-v2",
                "dataset": "liu_vin93",
                "label_visibility": "ground_truth_labels_are_excluded",
            },
            "battery_feature_profile": feature_profile,
            "event_evidence": events_by_case.get(case_id, []),
            "synthetic_documents": docs_by_case.get(case_id, []),
            "factory_document_evidence": _factory_boundary_for_package(factory_document_evidence),
            "rule_flags": flags_by_case.get(case_id, []),
            "missing_evidence": case_missing,
            "audit_instruction": "Audit whether synthetic document claims are supported by battery feature profile, event evidence, rule flags, and factory-document boundary evidence. Identify conflicts, unsupported claims, and missing evidence. Do not output final reuse/further test/recycle/audit failed classification.",
        }
        packages.append(_json_safe(package))
    return packages


def build_splits(
    profiles: list[dict[str, Any]],
    *,
    train_ratio: float = 0.70,
    dev_ratio: float = 0.15,
) -> dict[str, Any]:
    ordered = [profile["case_id"] for profile in sorted(profiles, key=_profile_sort_key)]
    total = len(ordered)
    if total == 0:
        return {"strategy": "time_contiguous_70_15_15", "train": [], "dev": [], "test": []}
    train_end = int(total * train_ratio)
    dev_end = train_end + int(total * dev_ratio)
    if total >= 3:
        train_end = max(1, min(train_end, total - 2))
        dev_end = max(train_end + 1, min(dev_end, total - 1))
    elif total == 2:
        train_end = 1
        dev_end = 1
    else:
        train_end = 1
        dev_end = 1
    return {
        "strategy": "time_contiguous_70_15_15_single_vehicle_vin93",
        "train": ordered[:train_end],
        "dev": ordered[train_end:dev_end],
        "test": ordered[dev_end:],
    }


def _feature(
    value: Any,
    unit: str,
    status: str,
    source: str,
    reason: str,
) -> dict[str, Any]:
    return {
        "value": _scalar(value),
        "unit": unit,
        "status": status,
        "source": source,
        "reason": reason,
    }


def _feature_numeric(feature: dict[str, Any] | None, default: float = 0.0) -> float:
    if not isinstance(feature, dict):
        return default
    try:
        value = float(feature.get("value"))
    except (TypeError, ValueError):
        return default
    return value if math.isfinite(value) else default


def _feature_availability_summary(feature_profile: dict[str, Any]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for group in feature_profile.get("feature_groups", {}).values():
        if not isinstance(group, dict):
            continue
        for feature in group.values():
            if isinstance(feature, dict):
                status = str(feature.get("status", "unknown"))
                counts[status] = counts.get(status, 0) + 1
    return counts


def _series_numeric(rows: pd.DataFrame, column: str) -> pd.Series:
    if rows.empty or column not in rows:
        return pd.Series(dtype=float)
    return pd.to_numeric(rows[column], errors="coerce")


def _series_quantile(rows: pd.DataFrame, column: str, quantile: float, *, fallback: Any = None) -> Any:
    values = _series_numeric(rows, column).dropna()
    if values.empty:
        return fallback
    return _scalar(values.quantile(quantile))


def _series_median(rows: pd.DataFrame, column: str) -> Any:
    values = _series_numeric(rows, column).dropna()
    if values.empty:
        return None
    return _scalar(values.median())


def _multiply_or_none(left: Any, right: Any, *, scale: float = 1.0) -> float | None:
    try:
        left_float = float(left)
        right_float = float(right)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(left_float) or not math.isfinite(right_float):
        return None
    return left_float * right_float * scale


def _capacity_fade_rate_proxy(cycles: list[dict[str, Any]]) -> float | None:
    values = [
        float(cycle["bms_soc_soh_proxy"])
        for cycle in sorted(cycles, key=lambda item: int(item.get("cycle_id", 0)))
        if cycle.get("bms_soc_soh_proxy") is not None and math.isfinite(float(cycle.get("bms_soc_soh_proxy")))
    ]
    if len(values) < 2:
        return None
    return _scalar((values[-1] - values[0]) / (len(values) - 1))


def _temperature_spread_p95(rows: pd.DataFrame) -> Any:
    if rows.empty:
        return None
    tmax = _series_numeric(rows, "maxtemperaturevalue")
    tmin = _series_numeric(rows, "mintemperaturevalue")
    spread = (tmax - tmin).dropna()
    if spread.empty:
        return None
    return _scalar(spread.quantile(0.95))


def _power_p95(rows: pd.DataFrame) -> Any:
    voltage = _series_numeric(rows, "totalvoltage_clean")
    current = _series_numeric(rows, "totalcurrent_clean")
    power = (voltage * current).abs().dropna() / 1000.0
    if power.empty:
        return None
    return _scalar(power.quantile(0.95))


def _dcir_proxy_mohm(rows: pd.DataFrame, *, min_current_step_a: float = 20.0) -> float | None:
    voltage = _series_numeric(rows, "totalvoltage_clean")
    current = _series_numeric(rows, "totalcurrent_clean")
    if voltage.empty or current.empty:
        return None
    delta_v = voltage.diff().abs()
    delta_i = current.diff().abs()
    dcir = (delta_v / delta_i.replace(0, np.nan) * 1000.0).where(delta_i >= min_current_step_a).dropna()
    dcir = dcir[np.isfinite(dcir)]
    if dcir.empty:
        return None
    return _scalar(dcir.median())


def _voltage_drop_under_load(rows: pd.DataFrame) -> float | None:
    voltage = _series_numeric(rows, "totalvoltage_clean")
    current = _series_numeric(rows, "totalcurrent_clean")
    if voltage.empty or current.empty:
        return None
    rest_voltage = voltage[current.abs() <= 5.0].dropna()
    load_voltage = voltage[current > 20.0].dropna()
    if rest_voltage.empty:
        return None
    if load_voltage.empty:
        return 0.0
    drops = (float(rest_voltage.median()) - load_voltage).clip(lower=0)
    if drops.empty:
        return 0.0
    return _scalar(drops.quantile(0.95))


def _deep_discharge_ratio(rows: pd.DataFrame, cycles: list[dict[str, Any]], *, threshold_pct: float = 60.0) -> float | None:
    if rows.empty or not cycles:
        return None
    deep_count = 0
    observed = 0
    for cycle in cycles:
        if "use_start_row" not in cycle or "use_end_row" not in cycle:
            continue
        use_rows = rows[
            rows["row_index"].between(int(cycle["use_start_row"]), int(cycle["use_end_row"]), inclusive="both")
        ]
        soc = _series_numeric(use_rows, "soc").dropna()
        if soc.empty:
            continue
        observed += 1
        if float(soc.max() - soc.min()) >= threshold_pct:
            deep_count += 1
    if observed == 0:
        return None
    return _scalar(deep_count / observed)


def _soc_storage_duration_min(rows: pd.DataFrame, *, high: bool) -> float | None:
    if rows.empty:
        return None
    terminaltime = _series_numeric(rows, "terminaltime")
    soc = _series_numeric(rows, "soc")
    current = _series_numeric(rows, "totalcurrent_clean")
    if terminaltime.empty or soc.empty or current.empty:
        return None
    if high:
        mask = (soc > 90.0) & (current.abs() <= 2.0)
    else:
        mask = (soc < 20.0) & (current.abs() <= 2.0)
    deltas = terminaltime.diff().shift(-1).fillna(0).clip(lower=0)
    return _scalar(float(deltas[mask.fillna(False)].sum()) / 60.0)


def _soc_voltage_mismatch_count(rows: pd.DataFrame) -> int:
    if rows.empty:
        return 0
    soc = _series_numeric(rows, "soc")
    min_cell = _series_numeric(rows, "minvoltagebattery_clean")
    max_cell = _series_numeric(rows, "maxvoltagebattery_clean")
    voltage_conflict = rows.get("voltage_consistency_conflict", pd.Series(False, index=rows.index)).fillna(False)
    mismatch = ((soc >= 80.0) & (min_cell < 3.70)) | ((soc <= 20.0) & (max_cell > 3.90)) | voltage_conflict
    return int(mismatch.fillna(False).sum())


def _document_bms_conflict_score(docs: list[dict[str, Any]]) -> float | None:
    if not docs:
        return None
    conflict_count = sum(1 for doc in docs if doc.get("injected_conflict_type") not in {None, "", "none"})
    return _scalar(min(1.0, conflict_count / max(len(docs), 1)))


def _missing_critical_fields_count(factory_document_evidence: dict[str, Any]) -> int:
    missing = {
        "ground_truth_soh",
        "insulation_resistance",
        "alarm_code",
        "laboratory_dcir",
        "laboratory_capacity_test",
    }
    if factory_document_evidence.get("status") != "matched_factory_datasheet":
        missing.add("matched_factory_datasheet")
    return len(missing)


def _missing_evidence_from_feature_profile(
    feature_profile: dict[str, Any],
    factory_document_evidence: dict[str, Any],
) -> list[str]:
    missing: list[str] = []
    for group in feature_profile.get("feature_groups", {}).values():
        if not isinstance(group, dict):
            continue
        for feature_name, feature in group.items():
            if not isinstance(feature, dict):
                continue
            if str(feature.get("status", "")).startswith("missing"):
                missing.append(f"{feature_name}: {feature.get('reason')}")
    if factory_document_evidence.get("status") != "matched_factory_datasheet":
        missing.append("matched factory datasheet")
    return missing


def _factory_boundary_for_package(factory_document_evidence: dict[str, Any]) -> dict[str, Any]:
    return {
        "status": factory_document_evidence.get("status"),
        "matched_factory_documents": factory_document_evidence.get("matched_factory_documents", []),
        "publication_level_specs": factory_document_evidence.get("publication_level_specs", {}),
        "missing_mapping_fields": factory_document_evidence.get("missing_mapping_fields", []),
        "audit_use": factory_document_evidence.get("audit_use"),
    }


def _public_physical_profile(profile: dict[str, Any]) -> dict[str, Any]:
    return _without_keys(profile, {"_event_evidence"})


def _profile_sort_key(profile: dict[str, Any]) -> tuple[float, str]:
    source_trace = profile.get("source_trace", {})
    time_window = profile.get("time_window", {})
    ordinal = source_trace.get("profile_ordinal")
    if ordinal is not None:
        try:
            return (float(ordinal), str(profile.get("case_id", "")))
        except (TypeError, ValueError):
            pass
    try:
        return (float(time_window.get("start", 0)), str(profile.get("case_id", "")))
    except (TypeError, ValueError):
        return (0.0, str(profile.get("case_id", "")))


def _conflict_spec_defaults(conflict_type: str) -> tuple[str | None, str | None, str | None, str, str]:
    defaults = {
        "consistent": (None, None, None, "none", "No injected conflict; documentary claims align with physical evidence."),
        "semantic_conflict": ("transfer_record.restriction_status", "data_quality", None, "medium", "Use overconfident transfer wording despite uncertain evidence."),
        "temporal_conflict": ("transfer_record.timeline", "document_timeline", None, "high", "Inject an impossible document chronology."),
        "passport_experiment_conflict": ("battery_passport.mileage", "observed_mileage_km", None, "high", "Lower claimed passport mileage relative to observed odometer evidence."),
        "report_data_conflict": ("lab_test_report.reuse_approval", "soh_proxy|thermal_profile|missing_evidence", "low_soh_evidence", "high", "Approve direct reuse despite physical or missing-evidence risk."),
        "operation_history_conflict": ("incident_record.abnormal_operation", "event_evidence", "overcharge_event", "high", "Claim no abnormal operation despite BMS event evidence."),
        "data_quality_conflict": ("incident_record.data_quality", "soc_profile", "soc_jump_conflict", "medium", "Claim reliable BMS data despite SOC jump or data quality evidence."),
        "missing_critical_evidence": ("lab_test_report.reuse_approval", "missing_evidence", None, "medium", "Approve or imply reuse while EIS/DCIR/test protocol evidence is unavailable."),
    }
    return defaults.get(conflict_type, defaults["consistent"])


def _first_event_id(events: list[dict[str, Any]], event_type: str | None) -> str | None:
    if event_type is None:
        return None
    for event in events:
        if event.get("event_type") == event_type:
            return str(event.get("event_id"))
    if event_type == "overcharge_event":
        return _first_event_id(events, "overdischarge_event")
    return None


def _is_finite_below(value: Any, threshold: float) -> bool:
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return False
    return math.isfinite(numeric) and numeric < threshold


def _label_reason(
    consistency: str,
    classification: str,
    spec: dict[str, Any],
    physical_recycle: bool,
) -> str:
    reason = str(spec.get("injection_rule", "rule-generated label"))
    if physical_recycle and classification == "recycle":
        return f"{reason} Physical risk rule maps this case to recycle."
    return f"{reason} Consistency label={consistency}; classification label={classification}."


def _write_auditbench_raw_ev_data(path: Path, frame: pd.DataFrame) -> None:
    columns = {
        "terminaltime": "timestamp",
        "totalodometer": "mileage",
        "totalvoltage": "voltage",
        "totalvoltage_clean": "voltage_clean",
        "totalcurrent": "current",
        "totalcurrent_clean": "current_clean",
        "maxtemperaturevalue": "temperature",
        "soc": "soc",
        "maxvoltagebattery": "cell_voltage_max",
        "maxvoltagebattery_clean": "cell_voltage_max_clean",
        "minvoltagebattery": "cell_voltage_min",
        "minvoltagebattery_clean": "cell_voltage_min_clean",
        "chargestatus": "charging_status",
    }
    available = [column for column in columns if column in frame.columns]
    out = frame[["row_index", *available]].rename(columns=columns).copy()
    out.insert(1, "vehicle_id", "vin93")
    out.insert(2, "battery_id", "pack_001")
    out.to_csv(path, index=False)


def _write_jsonl(path: Path, records: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(_json_safe(record), ensure_ascii=False) + "\n")


def _extract_rule_evidence_events(
    case_id: str,
    rows: pd.DataFrame,
    cycles: list[dict[str, Any]],
    rule_config: dict[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    events: list[dict[str, Any]] = []
    rows = rows.sort_values("row_index").copy()

    max_cell = pd.to_numeric(rows.get("maxvoltagebattery_clean", pd.Series(dtype=float)), errors="coerce")
    min_cell = pd.to_numeric(rows.get("minvoltagebattery_clean", pd.Series(dtype=float)), errors="coerce")
    current = pd.to_numeric(rows.get("totalcurrent_clean", pd.Series(dtype=float)), errors="coerce")
    tmax = pd.to_numeric(rows.get("maxtemperaturevalue", pd.Series(dtype=float)), errors="coerce")
    tmin = pd.to_numeric(rows.get("mintemperaturevalue", pd.Series(dtype=float)), errors="coerce")
    soc = pd.to_numeric(rows.get("soc", pd.Series(dtype=float)), errors="coerce")
    terminaltime = pd.to_numeric(rows.get("terminaltime", pd.Series(dtype=float)), errors="coerce")

    events.extend(
        _aggregate_row_events(
            case_id,
            rows,
            max_cell.gt(float(rule_config["V_upper"])).fillna(False),
            event_type="overcharge_event",
            signal="voltage",
            observed=max_cell,
            threshold=float(rule_config["V_upper"]),
            severity="high",
            evidence_template="Voltage exceeded upper threshold: {observed}V > {threshold}V for {duration} seconds.",
            aggregate="max",
        )
    )
    events.extend(
        _aggregate_row_events(
            case_id,
            rows,
            min_cell.lt(float(rule_config["V_lower"])).fillna(False),
            event_type="overdischarge_event",
            signal="voltage",
            observed=min_cell,
            threshold=float(rule_config["V_lower"]),
            severity="high",
            evidence_template="Voltage fell below lower threshold: {observed}V < {threshold}V for {duration} seconds.",
            aggregate="min",
        )
    )
    events.extend(
        _aggregate_row_events(
            case_id,
            rows,
            current.abs().gt(float(rule_config["I_max"])).fillna(False),
            event_type="current_abnormal_event",
            signal="current",
            observed=current.abs(),
            threshold=float(rule_config["I_max"]),
            severity="moderate",
            evidence_template="Current exceeded safety threshold: {observed}A > {threshold}A.",
            aggregate="max",
        )
    )
    events.extend(
        _aggregate_row_events(
            case_id,
            rows,
            tmax.gt(float(rule_config["T_high"])).fillna(False),
            event_type="temperature_high_event",
            signal="temperature",
            observed=tmax,
            threshold=float(rule_config["T_high"]),
            severity="moderate",
            evidence_template="Temperature exceeded threshold: {observed}C > {threshold}C.",
            aggregate="max",
        )
    )
    events.extend(
        _aggregate_row_events(
            case_id,
            rows,
            tmin.lt(float(rule_config["T_low"])).fillna(False),
            event_type="temperature_low_event",
            signal="temperature",
            observed=tmin,
            threshold=float(rule_config["T_low"]),
            severity="moderate",
            evidence_template="Temperature fell below threshold: {observed}C < {threshold}C.",
            aggregate="min",
        )
    )

    soc_delta = soc.diff().abs()
    time_delta = terminaltime.diff().abs()
    jump_mask = soc_delta.gt(float(rule_config["SOC_jump_threshold"])) & time_delta.le(float(rule_config["SOC_jump_window_sec"]))
    for index in rows.index[jump_mask.fillna(False)]:
        prev_position = rows.index.get_loc(index) - 1
        prev_time = terminaltime.iloc[prev_position] if prev_position >= 0 else np.nan
        prev_soc = soc.iloc[prev_position] if prev_position >= 0 else np.nan
        delta_soc = soc_delta.loc[index]
        duration = time_delta.loc[index]
        events.append(
            {
                "case_id": case_id,
                "event_id": "",
                "event_type": "soc_jump_conflict",
                "timestamp_start": _scalar(prev_time),
                "timestamp_end": _scalar(terminaltime.loc[index]),
                "signal": "SOC",
                "observed_value": _scalar(delta_soc),
                "threshold": _scalar(rule_config["SOC_jump_threshold"]),
                "duration_sec": _scalar(duration),
                "severity": "high" if float(delta_soc) >= float(rule_config["SOC_jump_threshold"]) * 1.5 else "moderate",
                "evidence_text": f"SOC jumped from {_scalar(prev_soc)}% to {_scalar(soc.loc[index])}% within {_scalar(duration)} seconds.",
                "soc_before": _scalar(prev_soc),
                "soc_after": _scalar(soc.loc[index]),
                "delta_soc": _scalar(delta_soc),
                "rule_source": rule_config["rule_source"],
                "threshold_source": rule_config["threshold_source"],
            }
        )

    for cycle in cycles:
        soh_proxy = cycle.get("bms_soc_soh_proxy")
        try:
            soh_float = float(soh_proxy)
        except (TypeError, ValueError):
            continue
        if math.isfinite(soh_float) and soh_float < float(rule_config["SOH_retirement_threshold"]):
            events.append(
                {
                    "case_id": case_id,
                    "event_id": "",
                    "event_type": "low_soh_evidence",
                    "timestamp_start": _scalar(cycle.get("terminaltime_start")),
                    "timestamp_end": _scalar(cycle.get("terminaltime_end")),
                    "signal": "SOH",
                    "observed_value": _scalar(soh_float),
                    "threshold": _scalar(rule_config["SOH_retirement_threshold"]),
                    "duration_sec": _scalar(_duration_seconds(cycle.get("terminaltime_start"), cycle.get("terminaltime_end"))),
                    "severity": "high",
                    "evidence_text": "SOH proxy is below 80%, indicating retirement warning.",
                    "rule_source": rule_config["rule_source"],
                    "threshold_source": rule_config["threshold_source"],
                }
            )

    for ordinal, event in enumerate(events, start=1):
        event["event_id"] = f"{case_id}_E{ordinal:04d}"
    counts: dict[str, int] = {}
    for event in events:
        counts[event["event_type"]] = counts.get(event["event_type"], 0) + 1
    return events, counts


def _aggregate_row_events(
    case_id: str,
    rows: pd.DataFrame,
    mask: pd.Series,
    *,
    event_type: str,
    signal: str,
    observed: pd.Series,
    threshold: float,
    severity: str,
    evidence_template: str,
    aggregate: str,
) -> list[dict[str, Any]]:
    if rows.empty:
        return []
    mask_values = mask.reindex(rows.index).fillna(False).to_numpy(dtype=bool)
    selected_positions = np.flatnonzero(mask_values).tolist()
    groups: list[list[int]] = []
    for position in selected_positions:
        if not groups:
            groups.append([position])
            continue
        prev_position = groups[-1][-1]
        prev_row = rows.iloc[prev_position]
        current_row = rows.iloc[position]
        if int(current_row["row_index"]) == int(prev_row["row_index"]) + 1:
            groups[-1].append(position)
        else:
            groups.append([position])

    events: list[dict[str, Any]] = []
    terminaltime = pd.to_numeric(rows.get("terminaltime", pd.Series(dtype=float)), errors="coerce")
    observed = pd.to_numeric(observed, errors="coerce")
    for group in groups:
        group_indices = [rows.index[position] for position in group]
        values = observed.loc[group_indices].dropna()
        if values.empty:
            continue
        observed_value = values.max() if aggregate == "max" else values.min()
        start_position = group[0]
        end_position = group[-1]
        timestamp_start = terminaltime.iloc[start_position]
        timestamp_end = terminaltime.iloc[end_position]
        duration_sec = _duration_seconds(timestamp_start, timestamp_end)
        events.append(
            {
                "case_id": case_id,
                "event_id": "",
                "event_type": event_type,
                "timestamp_start": _scalar(timestamp_start),
                "timestamp_end": _scalar(timestamp_end),
                "signal": signal,
                "observed_value": _scalar(observed_value),
                "threshold": _scalar(threshold),
                "duration_sec": _scalar(duration_sec),
                "severity": _event_severity(event_type, float(observed_value), threshold, severity),
                "evidence_text": evidence_template.format(
                    observed=_format_event_number(observed_value),
                    threshold=_format_event_number(threshold),
                    duration=_format_event_number(duration_sec),
                ),
                "row_start": int(rows.iloc[start_position]["row_index"]),
                "row_end": int(rows.iloc[end_position]["row_index"]),
            }
        )
    return events


def _duration_seconds(start: Any, end: Any) -> float | None:
    try:
        start_float = float(start)
        end_float = float(end)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(start_float) or not math.isfinite(end_float):
        return None
    return max(0.0, end_float - start_float)


def _format_event_number(value: Any) -> str:
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return str(value)
    if not math.isfinite(numeric):
        return "nan"
    return f"{numeric:.3f}".rstrip("0").rstrip(".")


def _event_severity(event_type: str, observed: float, threshold: float, default: str) -> str:
    if event_type in {"overcharge_event", "overdischarge_event", "low_soh_evidence"}:
        return "high"
    if event_type == "current_abnormal_event" and observed >= threshold * 1.5:
        return "high"
    if event_type in {"temperature_high_event", "temperature_low_event"} and abs(observed - threshold) >= 10:
        return "high"
    return default


def _soh_proxy_level(value: Any) -> str:
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return "unavailable"
    if not math.isfinite(numeric):
        return "unavailable"
    if numeric < 0.80:
        return "retirement_warning"
    if numeric < 0.85:
        return "borderline"
    return "healthy"


def _risk_level(count: int, *, low: int, high: int) -> str:
    if count >= high:
        return "high"
    if count >= low:
        return "medium"
    return "low"


def _cell_inconsistency_level(value: Any) -> str:
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return "unknown"
    if not math.isfinite(numeric):
        return "unknown"
    if numeric >= 0.08:
        return "high"
    if numeric >= 0.05:
        return "medium"
    return "low"


def _coverage_level(row_count: int, window_cycles: int) -> str:
    expected = max(window_cycles * 20, 1)
    ratio = row_count / expected
    if ratio >= 1.0:
        return "high"
    if ratio >= 0.5:
        return "medium"
    return "low"


def _data_quality_level(issue_rate: float) -> str:
    if issue_rate <= 0.02:
        return "high"
    if issue_rate <= 0.15:
        return "medium"
    return "low"


def _base_synthetic_claims(
    profile: dict[str, Any],
    label: dict[str, Any],
    conflict_spec: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    case_id = profile["case_id"]
    physical = _physical_evidence_flat(profile)
    consistency = label["consistency_label"]
    observed_mileage = physical.get("observed_mileage_km") or 0
    claimed_mileage = observed_mileage
    if consistency == "passport_experiment_conflict":
        claimed_mileage = round(float(observed_mileage) * 0.55, 1)
    thermal_claim = (
        "no_thermal_abnormality"
        if consistency in {"semantic_conflict", "operation_history_conflict"}
        else f"{physical.get('temperature_abnormal_count')} temperature events recorded"
    )
    abnormal_claim = "none" if consistency in {"operation_history_conflict", "data_quality_conflict"} else "physical_events_require_review"
    if consistency == "data_quality_conflict":
        abnormal_claim = "BMS data is complete and reliable"
    reuse_claim = "approved_for_direct_reuse" if consistency in {"report_data_conflict", "missing_critical_evidence"} else "requires_evidence_review"
    restriction = "transfer_before_first_use" if consistency == "temporal_conflict" else "audit_required_before_transfer"
    if consistency == "semantic_conflict":
        restriction = "no_restrictions"
    specs_note = "publication_level_specs_no_matched_factory_datasheet"
    claims = [
        {
            "case_id": case_id,
            "doc_type": "battery_passport",
            "source": "battery_passport",
            "claim_id": f"{case_id}_C1",
            "claim_type": "mileage",
            "claimed_value": _scalar(claimed_mileage),
            "claim_text": f"The battery passport reports a mileage of {claimed_mileage} km.",
            "generation_status": "template",
            "injected_conflict_type": consistency if consistency == "passport_experiment_conflict" else "none",
            "specs_note": specs_note,
        },
        {
            "case_id": case_id,
            "doc_type": "maintenance_record",
            "source": "maintenance_record",
            "claim_id": f"{case_id}_C2",
            "claim_type": "thermal_history",
            "claimed_value": thermal_claim,
            "claim_text": f"The maintenance record states: {thermal_claim}.",
            "generation_status": "template",
            "injected_conflict_type": consistency if consistency == "semantic_conflict" else "none",
            "specs_note": specs_note,
        },
        {
            "case_id": case_id,
            "doc_type": "incident_record",
            "source": "incident_record",
            "claim_id": f"{case_id}_C3",
            "claim_type": "abnormal_operation" if consistency != "data_quality_conflict" else "data_quality",
            "claimed_value": abnormal_claim,
            "claim_text": f"The incident record reports abnormal operation as {abnormal_claim}.",
            "generation_status": "template",
            "injected_conflict_type": consistency if consistency in {"operation_history_conflict", "data_quality_conflict"} else "none",
            "specs_note": specs_note,
        },
        {
            "case_id": case_id,
            "doc_type": "lab_test_report",
            "source": "lab_test_report",
            "claim_id": f"{case_id}_C4",
            "claim_type": "reuse_approval",
            "claimed_value": reuse_claim,
            "claim_text": f"The lab report conclusion is {reuse_claim}.",
            "generation_status": "template",
            "injected_conflict_type": consistency if consistency in {"report_data_conflict", "missing_critical_evidence"} else "none",
            "specs_note": specs_note,
        },
        {
            "case_id": case_id,
            "doc_type": "transfer_record",
            "source": "transfer_record",
            "claim_id": f"{case_id}_C5",
            "claim_type": "timeline" if consistency == "temporal_conflict" else "restriction_status",
            "claimed_value": restriction,
            "claim_text": f"The transfer record lists the battery restriction status as {restriction}.",
            "generation_status": "template",
            "injected_conflict_type": consistency if consistency in {"semantic_conflict", "missing_critical_evidence", "temporal_conflict"} else "none",
            "specs_note": specs_note,
        },
    ]
    if conflict_spec:
        for claim in claims:
            claim["conflict_spec_ref"] = conflict_spec.get("conflict_type")
    return claims


def _rewrite_claim_texts_with_llm(
    claims: list[dict[str, Any]],
    profile: dict[str, Any],
    *,
    model: str | None,
    base_url: str | None,
) -> list[dict[str, Any]]:
    prompt = {
        "task": "Rewrite claim_text only. Do not change claim_id, claim_type, claimed_value, source, or injected_conflict_type.",
        "physical_summary": _physical_evidence_flat(profile),
        "claims": claims,
    }
    review = run_llm_consistency_review(
        {"llm_review_prompt": json.dumps(prompt, ensure_ascii=False)},
        enabled=True,
        model=model,
        base_url=base_url,
        timeout_s=30,
    )
    if review.get("status") != "completed":
        for claim in claims:
            claim["generation_status"] = "template_fallback"
            claim["generation_error"] = review.get("error", "llm_unavailable")
        return claims
    text = str(review.get("review_text", "")).strip()
    try:
        rewritten = json.loads(text.strip("` \n").removeprefix("json"))
        by_id = {item["claim_id"]: item for item in rewritten if isinstance(item, dict) and "claim_id" in item}
        for claim in claims:
            if claim["claim_id"] in by_id and by_id[claim["claim_id"]].get("claim_text"):
                claim["claim_text"] = str(by_id[claim["claim_id"]]["claim_text"])
                claim["generation_status"] = "llm"
            else:
                claim["generation_status"] = "template_fallback"
    except (json.JSONDecodeError, TypeError, KeyError):
        for claim in claims:
            claim["generation_status"] = "template_fallback"
            claim["generation_error"] = "llm_output_not_parseable"
    return claims


def _physical_evidence_flat(profile: dict[str, Any]) -> dict[str, Any]:
    usage = profile.get("usage_profile", {})
    health = profile.get("health_profile", {})
    thermal = profile.get("thermal_profile", {})
    voltage = profile.get("voltage_profile", {})
    soc = profile.get("soc_profile", {})
    quality = profile.get("data_quality", {})
    return {
        "observed_mileage_km": usage.get("observed_mileage_km"),
        "mileage_in_window_km": usage.get("mileage_in_window_km"),
        "charging_count": usage.get("charging_count"),
        "fast_charge_ratio": usage.get("fast_charge_ratio"),
        "soh": health.get("soh"),
        "soh_status": health.get("soh_status"),
        "soh_proxy": health.get("soh_proxy"),
        "capacity_estimate_ah_proxy": health.get("capacity_estimate_ah_proxy"),
        "soh_proxy_level": health.get("soh_proxy_level"),
        "temperature_max": thermal.get("temperature_max"),
        "temperature_abnormal_count": thermal.get("temperature_abnormal_count"),
        "thermal_risk": thermal.get("thermal_risk"),
        "cell_voltage_inconsistency": voltage.get("cell_voltage_inconsistency"),
        "cell_voltage_delta_max": voltage.get("cell_voltage_delta_max"),
        "soc_jump_count": soc.get("soc_jump_count"),
        "soc_data_conflict": soc.get("soc_data_conflict"),
        "data_quality": quality.get("data_quality_level"),
        "data_missing_rate": quality.get("data_missing_rate"),
    }


def _find_claim(claims: list[dict[str, Any]], source: str, claim_type: str) -> dict[str, Any]:
    for claim in claims:
        if claim.get("source") == source and claim.get("claim_type") == claim_type:
            return claim
    return {}


def _flag(case_id: str, flag_id: str, flag_type: str, severity: str, evidence: str, audit_question: str) -> dict[str, Any]:
    return {
        "case_id": case_id,
        "flag_id": flag_id,
        "flag_type": flag_type,
        "severity": severity,
        "evidence": evidence,
        "audit_question": audit_question,
    }


def _conflict(case_id: str, candidate_type: str, related_claim: Any, related_evidence: Any, description: str) -> dict[str, Any]:
    return {
        "case_id": case_id,
        "candidate_type": candidate_type,
        "related_claim": related_claim,
        "related_evidence": related_evidence,
        "description": description,
    }


def _without_keys(values: dict[str, Any], keys: set[str]) -> dict[str, Any]:
    return {key: value for key, value in values.items() if key not in keys}


def _group_by_case(records: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for record in records:
        grouped.setdefault(str(record.get("case_id")), []).append(record)
    return grouped


def build_source_documents() -> list[DocumentRecord]:
    """Return curated source records for the IVST/Liu EV field dataset."""
    return [
        DocumentRecord(
            title="新能源汽车大规模锂离子电池数据集",
            url=DATASET_URL,
            doi="",
            publisher_or_host="State Key Laboratory of Intelligent Vehicle Safety Technology (IVST)",
            document_type="dataset_page",
            evidence_tier="tier1",
            matched_terms=["300 EVs", "CSV", "0.1 Hz", "NCM", "CC BY-NC-SA 4.0"],
            mentions_dataset_url=True,
            mentions_300_evs=True,
            mentions_vin93=False,
            mentions_battery_specs=True,
            confidence="high",
            notes="Official dataset page; describes 300 fleet EVs, fields, sampling frequency, and license.",
        ),
        DocumentRecord(
            title="Multi-modal framework for battery state of health evaluation using open-source electric vehicle data",
            url="https://www.nature.com/articles/s41467-025-56485-7",
            doi=SOURCE_DOI,
            publisher_or_host="Nature Communications",
            document_type="primary_article",
            evidence_tier="tier1",
            matched_terms=["300 EVs", "NCM lithium-ion", "155 Ah", "96 cells", "0.1 Hz", "[3900, 4050] mV"],
            mentions_dataset_url=True,
            mentions_300_evs=True,
            mentions_vin93=False,
            mentions_battery_specs=True,
            confidence="high",
            notes="Primary paper for the dataset and feature-extraction method.",
        ),
        DocumentRecord(
            title="Multi-modal framework for battery state of health evaluation using open-source electric vehicle data - PubMed",
            url="https://pubmed.ncbi.nlm.nih.gov/39880811/",
            doi=SOURCE_DOI,
            publisher_or_host="PubMed",
            document_type="bibliographic_record",
            evidence_tier="tier1",
            matched_terms=["PMID 39880811", "PMCID PMC11779878"],
            mentions_dataset_url=False,
            mentions_300_evs=True,
            mentions_vin93=False,
            mentions_battery_specs=False,
            confidence="high",
            notes="Authoritative biomedical bibliographic record for the Nature Communications paper.",
        ),
        DocumentRecord(
            title="HoraceLiu1010/Multi-modal-SOH-estimation-framework",
            url="https://github.com/HoraceLiu1010/Multi-modal-SOH-estimation-framework",
            doi="",
            publisher_or_host="GitHub",
            document_type="official_code_repository",
            evidence_tier="tier1",
            matched_terms=["EV_feild_data_sample", "OCV table", "trade secret"],
            mentions_dataset_url=True,
            mentions_300_evs=False,
            mentions_vin93=False,
            mentions_battery_specs=False,
            confidence="high",
            notes="Official code/data companion; states the OCV table is not disclosed.",
        ),
        DocumentRecord(
            title="End-to-end millisecond-level battery aging diagnostics for electric vehicles",
            url="https://www.sciencedirect.com/science/article/pii/S2352152X2504352X",
            doi="",
            publisher_or_host="ScienceDirect",
            document_type="secondary_research_article",
            evidence_tier="tier2",
            matched_terms=[DATASET_URL, "Dataset #4", "300 EV data"],
            mentions_dataset_url=True,
            mentions_300_evs=True,
            mentions_vin93=False,
            mentions_battery_specs=False,
            confidence="medium",
            notes="Secondary paper explicitly references the IVST 300-EV dataset.",
        ),
        DocumentRecord(
            title="Multi-step ahead SOH prediction for vehicle batteries based on multimodal feature fusion and spatio-temporal attention neural network",
            url="https://www.sciencedirect.com/science/article/pii/S2352152X25015506",
            doi="",
            publisher_or_host="ScienceDirect",
            document_type="secondary_research_article",
            evidence_tier="tier2",
            matched_terms=[DATASET_URL, "300 electric vehicles", "Hongao Liu"],
            mentions_dataset_url=True,
            mentions_300_evs=True,
            mentions_vin93=False,
            mentions_battery_specs=False,
            confidence="medium",
            notes="Secondary paper acknowledges use/provision of the 300-EV dataset.",
        ),
        DocumentRecord(
            title="Self-Supervised Learning for Electric Vehicle Battery Remaining Useful Life Prediction Using Real-World Unlabeled Data",
            url="https://www.sciencedirect.com/science/article/pii/S0360544226014088",
            doi="",
            publisher_or_host="ScienceDirect",
            document_type="secondary_research_article",
            evidence_tier="tier2",
            matched_terms=[DATASET_URL, "Dataset #3", "300 EVs"],
            mentions_dataset_url=True,
            mentions_300_evs=True,
            mentions_vin93=False,
            mentions_battery_specs=False,
            confidence="medium",
            notes="Secondary paper lists the IVST 300-EV dataset in data availability.",
        ),
        DocumentRecord(
            title="突破性进展！多模态框架助力电动汽车电池健康评估，成果登上《Nature Communications》",
            url="https://ivstskl.changan.com.cn/?p=5401",
            doi="",
            publisher_or_host="IVST",
            document_type="institutional_news",
            evidence_tier="tier3",
            matched_terms=["Nature Communications", DATASET_URL, "300辆"],
            mentions_dataset_url=True,
            mentions_300_evs=True,
            mentions_vin93=False,
            mentions_battery_specs=False,
            confidence="medium",
            notes="Institutional news page; useful context but not the primary dataset record.",
        ),
        DocumentRecord(
            title="新能源汽车大规模锂离子电池数据集 mirror/index pages",
            url="https://damodev.csdn.net/69250f1e3fd22d045343ee3c.html",
            doi="",
            publisher_or_host="CSDN/DAMO mirror",
            document_type="blog_or_index",
            evidence_tier="tier3",
            matched_terms=[DATASET_URL, "72GB", "CC BY-NC-SA 4.0"],
            mentions_dataset_url=True,
            mentions_300_evs=False,
            mentions_vin93=False,
            mentions_battery_specs=False,
            confidence="low",
            notes="Third-party mirror/index. Keep as discovery trail only.",
        ),
    ]


def build_factory_document_evidence(source_documents: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Describe the matched factory-document boundary for vin93.

    The public Liu/IVST data release does not expose vehicle model, pack model,
    cell supplier, or cell model identifiers. Without that mapping, exact
    factory datasheets cannot be matched safely.
    """
    documents = source_documents or []
    return {
        "schema_version": "saber-factory-document-evidence-v1",
        "status": "not_matched_no_vehicle_pack_supplier_mapping",
        "matched_factory_documents": [],
        "publication_level_specs": {
            "chemistry": "NCM lithium-ion",
            "nominal_capacity_ah": NOMINAL_CAPACITY_AH,
            "series_cells": NOMINAL_PACK_CELLS,
            "temperature_probe_count": NOMINAL_TEMP_PROBES,
            "max_cell_voltage_full_charge_v": 4.25,
            "health_indicator_voltage_window_v": [3.90, 4.05],
            "source_basis": "Nature Communications paper and official IVST/GitHub dataset records; not a per-pack factory datasheet.",
        },
        "missing_mapping_fields": [
            "vehicle_model",
            "battery_pack_model",
            "cell_supplier",
            "cell_model",
            "manufacture_date",
            "OEM_factory_datasheet_url",
        ],
        "source_documents": [
            {
                "title": doc.get("title"),
                "url": doc.get("url"),
                "doi": doc.get("doi"),
                "evidence_tier": doc.get("evidence_tier"),
                "document_type": doc.get("document_type"),
                "notes": doc.get("notes"),
            }
            for doc in documents
            if doc.get("evidence_tier") == "tier1"
        ],
        "audit_use": (
            "Treat the exact factory datasheet as missing evidence for vin93; do not infer pack model, "
            "cell model, supplier, or OEM limits from publication-level specs."
        ),
    }


def build_llm_consistency_check_package(
    evidence: dict[str, Any],
    cycles: list[dict[str, Any]],
    charge_stress_events: list[dict[str, Any]],
    conflicts: list[dict[str, Any]],
    anomalies: list[dict[str, Any]],
    documents: list[dict[str, Any]],
) -> dict[str, Any]:
    """Build a grounded review packet for an LLM consistency checker.

    The package is deterministic and can be inspected without an LLM. It gives
    the LLM a constrained role: check claims against evidence refs and mark
    conflicts, uncertainty, and topic relevance for SABER/BatteryClaw audits.
    """
    detected_conflicts = _detect_llm_consistency_conflicts(
        evidence,
        cycles,
        charge_stress_events,
        conflicts,
        anomalies,
        documents,
    )
    topic_alignment = {
        "framework": "SABER / BatteryClaw agent-based battery audit framework",
        "output_contract": "result + evidence + risk + responsibility boundary",
        "research_question_links": [
            {
                "rq": "RQ2",
                "link": "traceable evidence package for conservative audit decisions",
                "vin93_role": "turn raw BMS telemetry, cleaning flags, cycle metrics, and source documents into auditable evidence refs",
            },
            {
                "rq": "RQ3",
                "link": "governed transfer of reusable audit logic across data domains",
                "vin93_role": "reuse the same consistency, conflict, and boundary checks on public EV field telemetry",
            },
        ],
        "charge_stress_role": (
            "instant high charging current, current steps, and rapid SOC rise are mechanism-level risk indicators "
            "that may explain movement in capacity/SOH proxies, but they are not ground-truth causal SOH labels."
        ),
        "llm_role": (
            "audit claims for support, conflict, and boundary declarations; do not recalculate telemetry or invent "
            "missing factory datasheets."
        ),
    }
    review_claims = _build_llm_review_claims(evidence, charge_stress_events)
    packet = {
        "schema_version": "liu-vin93-llm-consistency-v1",
        "status": "ready_for_llm_review",
        "topic_alignment": topic_alignment,
        "review_claims": review_claims,
        "detected_conflicts": detected_conflicts,
        "evidence_refs": _build_llm_evidence_refs(evidence, charge_stress_events, documents),
        "required_llm_output_schema": {
            "claim_id": "string",
            "support_status": "supported | conflict | uncertain | out_of_scope",
            "evidence_refs": ["string"],
            "reasoning": "short grounded explanation",
            "topic_relevance": "RQ2 | RQ3 | safety_risk | data_quality | out_of_scope",
            "recommended_action": "keep | revise | block | needs_external_metadata",
        },
        "llm_review_prompt": "",
    }
    packet["llm_review_prompt"] = _render_llm_review_prompt(packet)
    return packet


def run_llm_consistency_review(
    packet: dict[str, Any],
    *,
    enabled: bool = False,
    model: str | None = None,
    base_url: str | None = None,
    timeout_s: float | None = None,
) -> dict[str, Any]:
    """Optionally call a local/OpenAI-compatible LLM for consistency review."""
    if not enabled:
        return {
            "status": "skipped",
            "reason": "LLM consistency review not enabled; pass --run-llm-consistency to call a configured model.",
        }

    resolved_model = model or os.environ.get("BATTERYCLAW_LLM_MODEL", "phi4-mini")
    resolved_base_url = base_url or os.environ.get("OPENAI_BASE_URL", "http://localhost:11434/v1")
    timeout = float(timeout_s or os.environ.get("BATTERYCLAW_LLM_TIMEOUT_S", "120"))
    max_tokens = int(os.environ.get("BATTERYCLAW_LLM_CONSISTENCY_MAX_TOKENS", "4096"))
    payload = {
        "model": resolved_model,
        "temperature": 0,
        "max_tokens": max_tokens,
        "messages": [
            {
                "role": "system",
                "content": (
                    "You are a constrained battery evidence consistency checker. "
                    "Return only grounded findings; never invent missing SOH labels, OCV tables, vehicle models, "
                    "pack models, cell suppliers, or factory datasheets."
                ),
            },
            {"role": "user", "content": str(packet.get("llm_review_prompt", ""))},
        ],
    }
    endpoint = resolved_base_url.rstrip("/") + "/chat/completions"
    request = urllib.request.Request(
        endpoint,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {os.environ.get('OPENAI_API_KEY', 'ollama')}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = json.loads(response.read().decode("utf-8"))
        choices = body.get("choices", [])
        content = ""
        if choices:
            content = ((choices[0].get("message") or {}).get("content") or "").strip()
        return {
            "status": "completed",
            "backend": "openai_compatible",
            "model": resolved_model,
            "base_url": resolved_base_url,
            "max_tokens": max_tokens,
            "review_text": content,
            "raw_response_id": body.get("id"),
        }
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        return {
            "status": "failed",
            "backend": "openai_compatible",
            "model": resolved_model,
            "base_url": resolved_base_url,
            "error": str(exc),
        }


def run_auditbench_llm_consistency(
    evidence_packages: list[dict[str, Any]],
    factory_document_evidence: dict[str, Any],
    *,
    model: str | None = None,
    base_url: str | None = None,
    max_cases: int | None = None,
    timeout_s: float = 120.0,
    review_fn: Any | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Run a local/OpenAI-compatible LLM consistency audit for evidence packages.

    Ground-truth labels are intentionally not accepted as input to this
    function. The LLM sees only battery feature profiles, event evidence,
    synthetic documents, rule flags, missing evidence, and factory-document
    boundary notes.
    """
    reviewer = review_fn or run_llm_consistency_review
    selected = evidence_packages[:max_cases] if max_cases is not None else evidence_packages
    records: list[dict[str, Any]] = []
    for index, package in enumerate(selected):
        prompt = _render_auditbench_llm_audit_prompt(package, factory_document_evidence)
        review = reviewer(
            {"llm_review_prompt": prompt},
            enabled=True,
            model=model,
            base_url=base_url,
            timeout_s=timeout_s,
        )
        review_text = str(review.get("review_text", ""))
        parsed_review = _parse_llm_json_object(review_text)
        if parsed_review is not None:
            parsed_review = _normalize_llm_audit_review(parsed_review, package)
        records.append(
            {
                "case_id": package.get("case_id") or (package.get("metadata") or {}).get("case_id"),
                "package_index": index,
                "llm_review_status": review.get("status"),
                "parse_status": "parsed" if parsed_review is not None else "parse_failed",
                "llm_review_model": review.get("model", model),
                "factory_document_status": factory_document_evidence.get("status"),
                "parsed_review": parsed_review,
                "raw_review_text": review_text,
                "review_error": review.get("error"),
            }
        )

    status_counts: dict[str, int] = {}
    for record in records:
        status = str(record.get("llm_review_status"))
        status_counts[status] = status_counts.get(status, 0) + 1
    summary = {
        "schema_version": "saber-auditbench-llm-consistency-summary-v1",
        "review_count": len(records),
        "completed_count": status_counts.get("completed", 0),
        "parsed_count": sum(1 for record in records if record.get("parse_status") == "parsed"),
        "status_counts": status_counts,
        "model": model or os.environ.get("BATTERYCLAW_LLM_MODEL", "phi4-mini"),
        "base_url": base_url or os.environ.get("OPENAI_BASE_URL", "http://localhost:11434/v1"),
        "factory_document_status": factory_document_evidence.get("status"),
        "label_visibility": "labels.jsonl is not provided to the LLM auditor",
    }
    return records, summary


def _render_auditbench_llm_audit_prompt(package: dict[str, Any], factory_document_evidence: dict[str, Any]) -> str:
    compact_package = {
        "case_id": package.get("case_id"),
        "metadata": package.get("metadata", {}),
        "battery_feature_profile": package.get("battery_feature_profile", {}),
        "event_evidence_summary": _summarize_events_for_prompt(package.get("event_evidence", [])),
        "synthetic_documents": package.get("synthetic_documents", []),
        "rule_flags": package.get("rule_flags", []),
        "missing_evidence": package.get("missing_evidence", []),
        "audit_instruction": package.get("audit_instruction", ""),
    }
    factory_boundary = {
        "status": factory_document_evidence.get("status"),
        "matched_factory_documents": factory_document_evidence.get("matched_factory_documents", []),
        "publication_level_specs": factory_document_evidence.get("publication_level_specs", {}),
        "missing_mapping_fields": factory_document_evidence.get("missing_mapping_fields", []),
        "audit_use": factory_document_evidence.get("audit_use"),
    }
    output_schema = {
        "case_id": "string",
        "supported_claims": ["claim_id"],
        "unsupported_claims": [{"claim_id": "string", "reason": "short grounded explanation"}],
        "conflicts": [{"claim_id": "string", "evidence_refs": ["event_id or feature/rule reference"], "reason": "short grounded explanation"}],
        "missing_evidence": ["string"],
        "audit_conclusion": "claim/evidence consistency only",
    }
    return (
        "You are the SABER-AuditBench LLM consistency auditor. Audit whether synthetic document claims are supported "
        "by battery feature profiles, event evidence, rule flags, and factory-document boundary evidence. Do not output "
        "a final reuse/further test/recycle/audit failed classification. Do not infer missing factory datasheets, "
        "vehicle model, pack model, cell supplier, OCV table, or ground-truth SOH. Return ONLY a JSON object matching "
        "the schema.\n\n"
        f"FACTORY_DOCUMENT_EVIDENCE:\n{json.dumps(factory_boundary, ensure_ascii=False, indent=2)}\n\n"
        f"EVIDENCE_PACKAGE:\n{json.dumps(compact_package, ensure_ascii=False, indent=2)}\n\n"
        f"REQUIRED_OUTPUT_SCHEMA:\n{json.dumps(output_schema, ensure_ascii=False, indent=2)}"
    )


def _summarize_events_for_prompt(events: list[dict[str, Any]], *, max_examples_per_type: int = 3) -> dict[str, Any]:
    by_type: dict[str, dict[str, Any]] = {}
    for event in events:
        event_type = str(event.get("event_type"))
        bucket = by_type.setdefault(event_type, {"count": 0, "examples": []})
        bucket["count"] += 1
        if len(bucket["examples"]) < max_examples_per_type:
            bucket["examples"].append(
                {
                    "event_id": event.get("event_id"),
                    "event_type": event.get("event_type"),
                    "severity": event.get("severity"),
                    "timestamp_start": event.get("timestamp_start"),
                    "timestamp_end": event.get("timestamp_end"),
                    "observed_value": event.get("observed_value"),
                    "threshold": event.get("threshold"),
                    "evidence_text": event.get("evidence_text"),
                }
            )
    return by_type


def _parse_llm_json_object(text: str) -> dict[str, Any] | None:
    stripped = text.strip()
    if not stripped:
        return None
    if stripped.startswith("```"):
        stripped = stripped.strip("` \n")
        if stripped.startswith("json"):
            stripped = stripped[4:].strip()
    start = stripped.find("{")
    end = stripped.rfind("}")
    if start >= 0 and end >= start:
        stripped = stripped[start : end + 1]
    try:
        value = json.loads(stripped)
    except json.JSONDecodeError:
        return None
    return value if isinstance(value, dict) else None


def _normalize_llm_audit_review(review: dict[str, Any], package: dict[str, Any]) -> dict[str, Any]:
    normalized = dict(review)
    normalized.setdefault("case_id", package.get("case_id") or (package.get("metadata") or {}).get("case_id"))
    for key in ("supported_claims", "unsupported_claims", "conflicts", "missing_evidence"):
        value = normalized.get(key)
        if not isinstance(value, list):
            normalized[key] = [] if value is None else [value]
    normalized.setdefault("audit_conclusion", "claim/evidence consistency only")
    return normalized


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Preprocess Liu vin93 BMS telemetry for evidence dashboards.")
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--sample-cycles", type=int, default=10)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--max-rows", type=int, default=None)
    parser.add_argument("--chunk-size", type=int, default=200_000)
    parser.add_argument("--run-llm-consistency", action="store_true")
    parser.add_argument("--llm-model", type=str, default=None)
    parser.add_argument("--llm-base-url", type=str, default=None)
    parser.add_argument("--audit-window-cycles", type=int, default=10)
    parser.add_argument("--audit-window-stride", type=int, default=1)
    parser.add_argument("--generate-synthetic-docs", choices=["template", "llm"], default="template")
    parser.add_argument("--doc-llm-model", type=str, default=None)
    parser.add_argument("--doc-llm-base-url", type=str, default=None)
    args = parser.parse_args(argv)

    result = preprocess_vin93(
        args.input,
        args.output_dir,
        sample_cycles=args.sample_cycles,
        seed=args.seed,
        max_rows=args.max_rows,
        chunk_size=args.chunk_size,
        run_llm_consistency=args.run_llm_consistency,
        llm_model=args.llm_model,
        llm_base_url=args.llm_base_url,
        audit_window_cycles=args.audit_window_cycles,
        audit_window_stride=args.audit_window_stride,
        generate_synthetic_docs=args.generate_synthetic_docs,
        doc_llm_model=args.doc_llm_model,
        doc_llm_base_url=args.doc_llm_base_url,
    )
    print(f"output_dir={result.output_dir}")
    print(f"rows={result.total_rows}")
    print(f"cycles={result.cycle_count}")
    print(f"sampled_cycles={result.sampled_cycle_count}")
    print(f"anomalies={result.anomaly_count}")
    print(f"missing_records={result.missing_record_count}")
    print(f"conflict_records={result.conflict_record_count}")
    print(f"audit_cases={result.audit_case_count}")
    return 0


def _sequence_count(value: object) -> int:
    if value is None or pd.isna(value):
        return 0
    text = str(value).strip()
    if not text:
        return 0
    return len([item for item in text.split("~") if item != ""])


def _sequence_numeric_stats(value: object) -> dict[str, float | None]:
    empty = {"mean": None, "std": None, "min": None, "max": None, "spread": None}
    if value is None or pd.isna(value):
        return empty
    text = str(value).strip()
    if not text:
        return empty
    values: list[float] = []
    for item in text.split("~"):
        if item == "":
            continue
        try:
            numeric = float(item)
        except ValueError:
            continue
        if math.isfinite(numeric):
            values.append(numeric)
    if not values:
        return empty
    array = np.asarray(values, dtype=float)
    return {
        "mean": _scalar(float(array.mean())),
        "std": _scalar(float(array.std(ddof=0))),
        "min": _scalar(float(array.min())),
        "max": _scalar(float(array.max())),
        "spread": _scalar(float(array.max() - array.min())),
    }


def _isolated_spike_mask(values: pd.Series, base_mask: pd.Series, *, min_abs: float) -> pd.Series:
    numeric = pd.to_numeric(values, errors="coerce")
    prev_values = numeric.shift(1)
    next_values = numeric.shift(-1)
    center = (prev_values + next_values) / 2.0
    residual = (numeric - center).abs()
    neighbor_delta = (next_values - prev_values).abs().fillna(0.0)
    diffs = numeric.diff().abs().dropna()
    mad = _median_absolute_deviation(diffs)
    threshold = max(min_abs, 8.0 * mad)
    mask = residual.gt(threshold) & residual.gt(neighbor_delta * 4.0 + min_abs * 0.25)
    return (mask | base_mask.fillna(False)).fillna(False)


def _median_absolute_deviation(values: pd.Series) -> float:
    if values.empty:
        return 0.0
    median = float(values.median())
    mad = float((values - median).abs().median())
    return mad if math.isfinite(mad) else 0.0


def _replace_with_neighbor_average(values: pd.Series, mask: pd.Series) -> pd.Series:
    numeric = pd.to_numeric(values, errors="coerce").astype(float)
    neighbor_average = (numeric.shift(1) + numeric.shift(-1)) / 2.0
    out = numeric.copy()
    out.loc[mask.fillna(False)] = neighbor_average.loc[mask.fillna(False)]
    return out.interpolate(limit_direction="both")


def _build_anomaly_records(frame: pd.DataFrame) -> list[dict[str, Any]]:
    checks = [
        ("totalcurrent", "current_sentinel", "current_sentinel"),
        ("totalcurrent", "totalcurrent_spike", "current_spike"),
        ("totalvoltage", "totalvoltage_zero", "totalvoltage_zero"),
        ("totalvoltage", "totalvoltage_spike", "totalvoltage_spike"),
        ("minvoltagebattery", "min_cell_voltage_zero", "min_cell_voltage_zero"),
        ("maxvoltagebattery", "max_cell_voltage_zero", "max_cell_voltage_zero"),
        ("soc", "soc_invalid", "soc_invalid"),
        ("chargestatus", "illegal_status", "illegal_status"),
        ("batteryvoltage", "sequence_missing", "sequence_missing"),
        ("batteryvoltage", "sequence_length_conflict", "sequence_length_conflict"),
    ]
    records: list[dict[str, Any]] = []
    for field, flag, reason in checks:
        if flag not in frame:
            continue
        flagged = frame[frame[flag].fillna(False)]
        for _, row in flagged.iterrows():
            records.append(
                {
                    "row_index": int(row["row_index"]),
                    "field": field,
                    "value": _scalar(row.get(field)),
                    "reason": reason,
                }
            )
    return records


def _build_missing_records(frame: pd.DataFrame) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for _, row in frame.iterrows():
        missing = [column for column in REQUIRED_COLUMNS if column in row and pd.isna(row[column])]
        if row.get("batteryvoltage_count", 1) == 0 and "batteryvoltage" not in missing:
            missing.append("batteryvoltage")
        if row.get("probetemperatures_count", 1) == 0 and "probetemperatures" not in missing:
            missing.append("probetemperatures")
        if missing:
            records.append({"row_index": int(row["row_index"]), "missing_fields": "|".join(sorted(missing))})
    return records


def _build_conflict_records(frame: pd.DataFrame) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    conflict_map = {
        "current_status_conflict": "current_direction_conflicts_with_status",
        "voltage_consistency_conflict": "pack_voltage_inconsistent_with_cell_bounds",
        "sequence_length_conflict": "sequence_length_not_nominal",
    }
    for flag, reason in conflict_map.items():
        flagged = frame[frame[flag].fillna(False)] if flag in frame else pd.DataFrame()
        for _, row in flagged.iterrows():
            records.append({"row_index": int(row["row_index"]), "reason": reason})
    return records


def _summarize_cycle(
    cycle_id: int,
    frame: pd.DataFrame,
    charge_indices: list[int],
    use_indices: list[int],
) -> dict[str, Any]:
    charge = frame.iloc[charge_indices].copy()
    use = frame.iloc[use_indices].copy()
    charge_capacity = _charge_capacity_ah(charge)
    soc_start = float(charge.iloc[0]["soc"])
    soc_end = float(charge.iloc[-1]["soc"])
    soc_delta = soc_end - soc_start
    bms_soc_capacity = _bms_soc_capacity_proxy(charge_capacity, soc_delta)
    bms_soc_soh = _bms_soc_soh_proxy(bms_soc_capacity)
    maxv = pd.to_numeric(charge["maxvoltagebattery_clean"], errors="coerce")
    minv = pd.to_numeric(charge["minvoltagebattery_clean"], errors="coerce")
    current = pd.to_numeric(charge["totalcurrent_clean"], errors="coerce")
    temps_min = pd.to_numeric(charge["mintemperaturevalue"], errors="coerce")
    temps_max = pd.to_numeric(charge["maxtemperaturevalue"], errors="coerce")

    return {
        "cycle_id": cycle_id,
        "charge_start_row": int(charge.iloc[0]["row_index"]),
        "charge_end_row": int(charge.iloc[-1]["row_index"]),
        "use_start_row": int(use.iloc[0]["row_index"]),
        "use_end_row": int(use.iloc[-1]["row_index"]),
        "charge_rows": int(len(charge)),
        "use_rows": int(len(use)),
        "terminaltime_start": _scalar(charge.iloc[0]["terminaltime"]),
        "terminaltime_end": _scalar(use.iloc[-1]["terminaltime"]),
        "soc_start": _scalar(soc_start),
        "soc_end": _scalar(soc_end),
        "soc_delta": _scalar(soc_delta),
        "odometer_start_km": _scalar(charge.iloc[0]["totalodometer"]),
        "odometer_end_km": _scalar(use.iloc[-1]["totalodometer"]),
        "charge_capacity_ah_proxy": _scalar(charge_capacity),
        "charge_capacity_reason": "integrated_abs_charge_current" if pd.notna(charge_capacity) else "insufficient_charge_rows",
        "bms_soc_capacity_ah_proxy": _scalar(bms_soc_capacity),
        "bms_soc_soh_proxy": _scalar(bms_soc_soh),
        "bms_soc_soh_proxy_status": "proxy_not_ground_truth" if pd.notna(bms_soc_soh) else "unavailable",
        "soh_status": "not_computed_no_ocv_table",
        "voltage_window_3900_4050_covered": bool(maxv.min() <= 3.90 and maxv.max() >= 4.05),
        "mean_charge_current_a": _scalar(current.mean()),
        "max_abs_charge_current_a": _scalar(current.abs().max()),
        "mean_cell_imbalance_v": _scalar((maxv - minv).mean()),
        "max_cell_imbalance_v": _scalar((maxv - minv).max()),
        "mean_temperature_c": _scalar(((temps_min + temps_max) / 2.0).mean()),
        "temperature_span_c": _scalar((temps_max - temps_min).max()),
        "anomaly_rows": int(
            charge[
                [
                    "soc_invalid",
                    "illegal_status",
                    "current_sentinel",
                    "totalvoltage_zero",
                    "totalcurrent_spike",
                    "totalvoltage_spike",
                    "current_status_conflict",
                    "voltage_consistency_conflict",
                ]
            ].any(axis=1).sum()
        ),
    }


def _charge_stress_reason(
    event_type: str,
    high_current_threshold_a: float,
    current_step_threshold_a: float,
    soc_rate_threshold_pct_per_min: float,
) -> str:
    if event_type == "instant_high_charge_current":
        return f"abs(clean charging current) >= {high_current_threshold_a:g} A"
    if event_type == "charge_current_step":
        return f"absolute current step between adjacent charge samples >= {current_step_threshold_a:g} A"
    if event_type == "rapid_soc_rise":
        return f"SOC rise rate during charging >= {soc_rate_threshold_pct_per_min:g} percentage points/min"
    return "charge stress rule"


def _charge_stress_severity(
    abs_current_a: Any,
    current_step_a: Any,
    soc_rate_pct_per_min: Any,
    *,
    high_current_threshold_a: float,
    current_step_threshold_a: float,
    soc_rate_threshold_pct_per_min: float,
) -> float:
    ratios = [
        _safe_ratio(abs_current_a, high_current_threshold_a),
        _safe_ratio(current_step_a, current_step_threshold_a),
        _safe_ratio(soc_rate_pct_per_min, soc_rate_threshold_pct_per_min),
    ]
    finite_ratios = [ratio for ratio in ratios if math.isfinite(ratio)]
    return max(finite_ratios) if finite_ratios else float("nan")


def _safe_ratio(value: Any, denominator: float) -> float:
    try:
        numerator = float(value)
        denominator = float(denominator)
    except (TypeError, ValueError):
        return float("nan")
    if not math.isfinite(numerator) or not math.isfinite(denominator) or denominator == 0:
        return float("nan")
    return numerator / denominator


def _delta_or_nan(next_value: Any, current_value: Any) -> float:
    try:
        next_float = float(next_value)
        current_float = float(current_value)
    except (TypeError, ValueError):
        return float("nan")
    if not math.isfinite(next_float) or not math.isfinite(current_float):
        return float("nan")
    return next_float - current_float


def _attach_charge_stress_to_cycles(
    cycles: list[dict[str, Any]],
    events: list[dict[str, Any]],
) -> None:
    events_by_cycle: dict[int, list[dict[str, Any]]] = {}
    for event in events:
        try:
            cycle_id = int(event["cycle_id"])
        except (KeyError, TypeError, ValueError):
            continue
        events_by_cycle.setdefault(cycle_id, []).append(event)

    for cycle in cycles:
        cycle_events = events_by_cycle.get(int(cycle["cycle_id"]), [])
        type_counts: dict[str, int] = {}
        for event in cycle_events:
            event_type = str(event.get("event_type", "unknown"))
            type_counts[event_type] = type_counts.get(event_type, 0) + 1
        event_frame = pd.DataFrame(cycle_events)
        severity = pd.to_numeric(event_frame.get("stress_severity", pd.Series(dtype=float)), errors="coerce")
        abs_current = pd.to_numeric(event_frame.get("abs_charge_current_a", pd.Series(dtype=float)), errors="coerce")
        current_step = pd.to_numeric(event_frame.get("current_step_a", pd.Series(dtype=float)), errors="coerce")
        cycle["charge_stress_event_count"] = int(len(cycle_events))
        cycle["charge_stress_event_types"] = json.dumps(type_counts, ensure_ascii=False) if type_counts else "{}"
        cycle["max_charge_stress_severity"] = _scalar(severity.max()) if severity.notna().any() else None
        cycle["max_charge_stress_current_a"] = _scalar(abs_current.max()) if abs_current.notna().any() else None
        cycle["max_charge_current_step_a"] = _scalar(current_step.max()) if current_step.notna().any() else None


def _charge_capacity_ah(charge: pd.DataFrame) -> float:
    if len(charge) < 2:
        return float("nan")
    time_seconds = pd.to_numeric(charge["terminaltime"], errors="coerce").to_numpy(dtype=float)
    current = pd.to_numeric(charge["totalcurrent_clean"], errors="coerce").abs().to_numpy(dtype=float)
    valid = np.isfinite(time_seconds) & np.isfinite(current)
    if valid.sum() < 2:
        return float("nan")
    return float(np.trapezoid(current[valid], time_seconds[valid]) / 3600.0)


def _bms_soc_capacity_proxy(charge_capacity_ah: float, soc_delta: float) -> float:
    if not math.isfinite(charge_capacity_ah) or not math.isfinite(soc_delta) or soc_delta <= 0:
        return float("nan")
    return float(charge_capacity_ah / (soc_delta / 100.0))


def _bms_soc_soh_proxy(capacity_proxy_ah: float) -> float:
    if not math.isfinite(capacity_proxy_ah) or capacity_proxy_ah < 0:
        return float("nan")
    return float(min(capacity_proxy_ah / NOMINAL_CAPACITY_AH, 1.0))


def _sample_cycle_records(cycles: list[dict[str, Any]], *, sample_cycles: int, seed: int) -> list[dict[str, Any]]:
    if sample_cycles <= 0 or not cycles:
        return []
    if len(cycles) <= sample_cycles:
        return cycles
    rng = random.Random(seed)
    return [cycles[index] for index in sorted(rng.sample(range(len(cycles)), sample_cycles))]


def _rows_for_cycle(frame: pd.DataFrame, cycle: dict[str, Any]) -> pd.DataFrame:
    mask = frame["row_index"].between(cycle["charge_start_row"], cycle["use_end_row"], inclusive="both")
    columns = [
        "row_index",
        "terminaltime",
        "soc",
        "speed",
        "totalodometer",
        "chargestatus",
        "totalvoltage",
        "totalvoltage_clean",
        "totalcurrent",
        "totalcurrent_clean",
        "minvoltagebattery",
        "minvoltagebattery_clean",
        "maxvoltagebattery",
        "maxvoltagebattery_clean",
        "mintemperaturevalue",
        "maxtemperaturevalue",
        "soc_invalid",
        "illegal_status",
        "current_sentinel",
        "totalvoltage_zero",
        "totalcurrent_spike",
        "totalvoltage_spike",
        "current_status_conflict",
        "voltage_consistency_conflict",
    ]
    return frame.loc[mask, [column for column in columns if column in frame.columns]].reset_index(drop=True)


def _build_evidence_package(
    source: Path,
    frame: pd.DataFrame,
    cycles: list[dict[str, Any]],
    anomalies: list[dict],
    missing: list[dict],
    conflicts: list[dict],
    charge_stress_events: list[dict],
    documents: list[dict],
) -> dict[str, Any]:
    total_rows = len(frame)
    cycle_df = pd.DataFrame(cycles)
    charge_capacity = pd.to_numeric(cycle_df.get("charge_capacity_ah_proxy", pd.Series(dtype=float)), errors="coerce")
    data_quality = {
        "total_rows": total_rows,
        "cycle_count": len(cycles),
        "missing_record_count": len(missing),
        "missing_record_rate": _rate(len(missing), total_rows),
        "anomaly_count": len(anomalies),
        "anomaly_rate": _rate(len(anomalies), total_rows),
        "conflict_count": len(conflicts),
        "conflict_rate": _rate(len(conflicts), total_rows),
        "sequence_missing_count": int(frame.get("sequence_missing", pd.Series(dtype=bool)).sum()),
        "illegal_status_count": int(frame.get("illegal_status", pd.Series(dtype=bool)).sum()),
        "soc_invalid_count": int(frame.get("soc_invalid", pd.Series(dtype=bool)).sum()),
    }
    health = {
        "soc": {
            "min": _scalar(frame["soc"].min()) if not frame.empty else None,
            "max": _scalar(frame["soc"].max()) if not frame.empty else None,
        },
        "odometer_km": {
            "start": _scalar(frame["totalodometer"].iloc[0]) if not frame.empty else None,
            "end": _scalar(frame["totalodometer"].iloc[-1]) if not frame.empty else None,
        },
        "charge_capacity_ah_proxy": {
            "available_count": int(charge_capacity.notna().sum()),
            "min": _scalar(charge_capacity.min()) if charge_capacity.notna().any() else None,
            "median": _scalar(charge_capacity.median()) if charge_capacity.notna().any() else None,
            "max": _scalar(charge_capacity.max()) if charge_capacity.notna().any() else None,
        },
        "bms_soc_capacity_ah_proxy": {
            "available_count": int(pd.to_numeric(cycle_df.get("bms_soc_capacity_ah_proxy", pd.Series(dtype=float)), errors="coerce").notna().sum())
            if not cycle_df.empty
            else 0,
            "median": _scalar(pd.to_numeric(cycle_df.get("bms_soc_capacity_ah_proxy", pd.Series(dtype=float)), errors="coerce").median())
            if not cycle_df.empty
            else None,
        },
        "voltage_window_3900_4050": {
            "covered_cycle_count": int(cycle_df.get("voltage_window_3900_4050_covered", pd.Series(dtype=bool)).sum())
            if not cycle_df.empty
            else 0
        },
        "cell_consistency": {
            "mean_max_cell_imbalance_v": _scalar(cycle_df["max_cell_imbalance_v"].mean())
            if "max_cell_imbalance_v" in cycle_df
            else None,
            "max_cell_imbalance_v": _scalar(cycle_df["max_cell_imbalance_v"].max())
            if "max_cell_imbalance_v" in cycle_df
            else None,
        },
        "temperature": {
            "mean_temperature_c": _scalar(cycle_df["mean_temperature_c"].mean())
            if "mean_temperature_c" in cycle_df
            else None,
            "max_temperature_span_c": _scalar(cycle_df["temperature_span_c"].max())
            if "temperature_span_c" in cycle_df
            else None,
        },
    }
    danger = {
        "overvoltage_rows": int((frame.get("maxvoltagebattery_clean", pd.Series(dtype=float)) > 4.25).sum()),
        "undervoltage_rows": int((frame.get("minvoltagebattery_clean", pd.Series(dtype=float)) < 2.50).sum()),
        "high_temperature_rows": int((frame.get("maxtemperaturevalue", pd.Series(dtype=float)) > 60).sum()),
        "temperature_span_risk_rows": int(
            ((frame.get("maxtemperaturevalue", pd.Series(dtype=float)) - frame.get("mintemperaturevalue", pd.Series(dtype=float))) > 10).sum()
        ),
        "current_spike_rows": int(frame.get("totalcurrent_spike", pd.Series(dtype=bool)).sum()),
        "voltage_spike_rows": int(frame.get("totalvoltage_spike", pd.Series(dtype=bool)).sum()),
        "illegal_status_rows": int(frame.get("illegal_status", pd.Series(dtype=bool)).sum()),
    }
    return {
        "source_file": str(source),
        "dataset": {
            "name": "Liu/IVST vin93 EV field telemetry",
            "local_file": source.name,
            "required_columns": REQUIRED_COLUMNS,
            "chemistry": "NCM lithium-ion",
            "nominal_capacity_ah": NOMINAL_CAPACITY_AH,
            "nominal_pack_cells": NOMINAL_PACK_CELLS,
            "nominal_temperature_probes": NOMINAL_TEMP_PROBES,
            "sampling_frequency_hz": 0.1,
            "method_voltage_window_v": [3.90, 4.05],
            "paper_doi": SOURCE_DOI,
        },
        "publication_specs": {
            "source": "Liu et al. 2025 Nature Communications and IVST dataset page",
            "chemistry": "NCM lithium-ion",
            "nominal_capacity_ah": NOMINAL_CAPACITY_AH,
            "series_cells": NOMINAL_PACK_CELLS,
            "temperature_probe_count": NOMINAL_TEMP_PROBES,
            "sampling_interval_seconds": 10,
            "method_voltage_window_v": [3.90, 4.05],
            "ocv_table_status": "not_publicly_disclosed",
            "note": "These are publication/dataset-level specs, not per-row raw or cleaned telemetry.",
        },
        "soh": {
            "status": "not_computed_no_ocv_table",
            "value": None,
            "reason": "vin93.csv has no SOH column and the OCV-SOC table required by Liu et al. is not publicly disclosed.",
        },
        "soh_proxy": _build_soh_proxy_summary(cycle_df),
        "charge_stress": _build_charge_stress_summary(charge_stress_events, cycle_df),
        "data_quality": data_quality,
        "health_indicators": health,
        "danger_indicators": danger,
        "document_evidence": {
            "record_count": len(documents),
            "tier1_count": sum(1 for document in documents if document.get("evidence_tier") == "tier1"),
            "records": documents,
        },
        "limitations": [
            "Specific vehicle model, pack model, and cell supplier are not present in vin93.csv.",
            "Factory datasheets cannot be matched per vehicle without an external mapping file.",
            "Capacity proxy is not a true SOH label.",
        ],
    }


def _write_csv(path: Path, records: list[dict[str, Any]]) -> None:
    if records:
        pd.DataFrame(records).to_csv(path, index=False)
    else:
        pd.DataFrame().to_csv(path, index=False)


def _write_summary_csv(path: Path, evidence: dict[str, Any]) -> None:
    rows: list[dict[str, Any]] = []

    def visit(prefix: str, value: Any) -> None:
        if isinstance(value, dict):
            for key, nested in value.items():
                visit(f"{prefix}.{key}" if prefix else str(key), nested)
        elif isinstance(value, list):
            rows.append({"metric": prefix, "value": json.dumps(_json_safe(value), ensure_ascii=False)})
        else:
            rows.append({"metric": prefix, "value": _scalar(value)})

    for section in (
        "dataset",
        "soh",
        "soh_proxy",
        "charge_stress",
        "data_quality",
        "health_indicators",
        "danger_indicators",
        "llm_consistency",
        "limitations",
    ):
        visit(section, evidence.get(section))
    pd.DataFrame(rows).to_csv(path, index=False)


def _build_charge_stress_summary(events: list[dict[str, Any]], cycle_df: pd.DataFrame) -> dict[str, Any]:
    event_df = pd.DataFrame(events)
    if event_df.empty:
        return {
            "status": "no_charge_stress_events_detected",
            "event_count": 0,
            "affected_cycle_count": 0,
            "event_type_counts": {},
            "method": "charge rows checked for high clean current, current steps, and rapid SOC rise",
            "interpretation_boundary": "absence of detected events is not proof of no degradation mechanism",
        }

    type_counts = event_df["event_type"].value_counts(dropna=False).to_dict() if "event_type" in event_df else {}
    next_delta = pd.to_numeric(event_df.get("soh_proxy_delta_to_next_cycle", pd.Series(dtype=float)), errors="coerce")
    severity = pd.to_numeric(event_df.get("stress_severity", pd.Series(dtype=float)), errors="coerce")
    cycle_event_count = (
        pd.to_numeric(cycle_df.get("charge_stress_event_count", pd.Series(dtype=float)), errors="coerce")
        if not cycle_df.empty
        else pd.Series(dtype=float)
    )
    return {
        "status": "charge_stress_events_detected",
        "event_count": int(len(event_df)),
        "affected_cycle_count": int(event_df["cycle_id"].nunique()) if "cycle_id" in event_df else 0,
        "event_type_counts": {str(key): int(value) for key, value in type_counts.items()},
        "max_abs_charge_current_a": _scalar(
            pd.to_numeric(event_df.get("abs_charge_current_a", pd.Series(dtype=float)), errors="coerce").max()
        ),
        "max_current_step_a": _scalar(
            pd.to_numeric(event_df.get("current_step_a", pd.Series(dtype=float)), errors="coerce").max()
        ),
        "max_stress_severity": _scalar(severity.max()) if severity.notna().any() else None,
        "cycles_with_events": int((cycle_event_count.fillna(0) > 0).sum()) if not cycle_event_count.empty else 0,
        "median_next_cycle_soh_proxy_delta": _scalar(next_delta.median()) if next_delta.notna().any() else None,
        "method": "charge rows checked for high clean current, current steps, and rapid SOC rise",
        "interpretation_boundary": (
            "Events are explanatory risk evidence for apparent capacity/SOH-proxy movement, "
            "not proof that fast charging caused true SOH degradation."
        ),
    }


def _build_soh_proxy_summary(cycle_df: pd.DataFrame) -> dict[str, Any]:
    proxy = pd.to_numeric(cycle_df.get("bms_soc_soh_proxy", pd.Series(dtype=float)), errors="coerce")
    capacity = pd.to_numeric(cycle_df.get("bms_soc_capacity_ah_proxy", pd.Series(dtype=float)), errors="coerce")
    return {
        "method": "bms_soc_capacity_proxy_over_155ah",
        "status": "proxy_not_ground_truth",
        "nominal_capacity_ah": NOMINAL_CAPACITY_AH,
        "available_count": int(proxy.notna().sum()),
        "min": _scalar(proxy.min()) if proxy.notna().any() else None,
        "median": _scalar(proxy.median()) if proxy.notna().any() else None,
        "max": _scalar(proxy.max()) if proxy.notna().any() else None,
        "capacity_proxy_median_ah": _scalar(capacity.median()) if capacity.notna().any() else None,
        "caveat": "Derived from BMS SOC delta and charge current integration; not an OCV-calibrated SOH label.",
    }


def _detect_llm_consistency_conflicts(
    evidence: dict[str, Any],
    cycles: list[dict[str, Any]],
    charge_stress_events: list[dict[str, Any]],
    conflicts: list[dict[str, Any]],
    anomalies: list[dict[str, Any]],
    documents: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    detected: list[dict[str, Any]] = []

    def add(
        conflict_id: str,
        *,
        conflict_type: str,
        severity: str,
        claim_to_check: str,
        evidence_refs: list[str],
        resolution: str,
        topic_relevance: str,
        count: int | None = None,
    ) -> None:
        row = {
            "conflict_id": conflict_id,
            "conflict_type": conflict_type,
            "severity": severity,
            "claim_to_check": claim_to_check,
            "evidence_refs": "|".join(evidence_refs),
            "resolution": resolution,
            "topic_relevance": topic_relevance,
        }
        if count is not None:
            row["count"] = int(count)
        detected.append(row)

    soh_status = (evidence.get("soh", {}) or {}).get("status")
    if soh_status != "computed_ground_truth":
        add(
            "C-SOH-001",
            conflict_type="missing_ground_truth_label",
            severity="high",
            claim_to_check="vin93.csv contains true SOH labels or an OCV-calibrated SOH curve",
            evidence_refs=["evidence.soh", "evidence.publication_specs.ocv_table_status"],
            resolution="Use bms_soc_soh_proxy only with proxy_not_ground_truth boundary; do not report it as true SOH.",
            topic_relevance="RQ2",
        )

    if documents and not any(document.get("mentions_vin93") and document.get("mentions_battery_specs") for document in documents):
        add(
            "C-DOC-001",
            conflict_type="unmatched_factory_datasheet",
            severity="medium",
            claim_to_check="the exact vin93 vehicle model, pack model, or cell supplier datasheet has been identified",
            evidence_refs=["evidence.document_evidence.records", "evidence.limitations"],
            resolution="Keep publication-level specs only; require external vehicle/pack/supplier mapping before datasheet matching.",
            topic_relevance="RQ3",
        )

    add(
        "C-RAW-001",
        conflict_type="source_scope_boundary",
        severity="medium",
        claim_to_check="factory or publication documents provide raw-vs-clean per-second telemetry values",
        evidence_refs=["evidence.publication_specs.note", "evidence.data_quality", "anomaly_records.csv"],
        resolution="Raw/clean comparisons must come from vin93.csv cleaning output; documents only constrain specs and methods.",
        topic_relevance="data_quality",
    )

    if conflicts:
        add(
            "C-DATA-001",
            conflict_type="telemetry_conflict",
            severity="medium",
            claim_to_check="all current/voltage telemetry rows are internally consistent after cleaning",
            evidence_refs=["conflict_records.csv", "evidence.data_quality.conflict_count"],
            resolution="Report remaining current/status and pack/cell voltage conflicts as evidence quality limitations.",
            topic_relevance="data_quality",
            count=len(conflicts),
        )

    if anomalies:
        add(
            "C-DATA-002",
            conflict_type="telemetry_anomaly",
            severity="medium",
            claim_to_check="cleaned data has no current, voltage, SOC, or status anomalies",
            evidence_refs=["anomaly_records.csv", "evidence.data_quality.anomaly_count"],
            resolution="Keep raw values and anomaly flags visible; use clean values only for plotting/proxies.",
            topic_relevance="data_quality",
            count=len(anomalies),
        )

    if charge_stress_events:
        add(
            "C-STRESS-001",
            conflict_type="causality_boundary",
            severity="high",
            claim_to_check="instant charging events prove true SOH degradation",
            evidence_refs=["charge_stress_events.csv", "evidence.charge_stress", "evidence.soh_proxy"],
            resolution=(
                "Treat events as mechanism-level risk evidence linked to same/next-cycle proxy movement; causal SOH claims need "
                "validated SOH labels, OCV table, or lab confirmation."
            ),
            topic_relevance="safety_risk",
            count=len(charge_stress_events),
        )
    elif cycles:
        add(
            "C-STRESS-002",
            conflict_type="absence_boundary",
            severity="low",
            claim_to_check="no detected charging stress means charging had no impact on degradation",
            evidence_refs=["evidence.charge_stress", "cycle_summary.csv"],
            resolution="Absence of rule-detected events is not a negative causal result; it only means thresholds were not crossed.",
            topic_relevance="safety_risk",
        )

    return detected


def _build_llm_review_claims(
    evidence: dict[str, Any],
    charge_stress_events: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    return [
        {
            "claim_id": "L-C001",
            "claim": "vin93 is pack-level vehicle BMS telemetry with cell-voltage and temperature-probe detail.",
            "expected_support_status": "supported",
            "evidence_refs": ["evidence.dataset.required_columns", "evidence.publication_specs"],
            "topic_relevance": "RQ2",
        },
        {
            "claim_id": "L-C002",
            "claim": "true SOH should not be plotted as a ground-truth label for vin93.csv.",
            "expected_support_status": "supported",
            "evidence_refs": ["evidence.soh", "evidence.publication_specs.ocv_table_status"],
            "topic_relevance": "RQ2",
        },
        {
            "claim_id": "L-C003",
            "claim": "the dashboard may plot BMS-SOC capacity/SOH proxy when the proxy boundary is shown.",
            "expected_support_status": "supported",
            "evidence_refs": ["evidence.soh_proxy", "cycle_summary.csv.bms_soc_soh_proxy"],
            "topic_relevance": "RQ2",
        },
        {
            "claim_id": "L-C004",
            "claim": "instant charge-current events can be used as risk evidence associated with apparent SOH-proxy changes.",
            "expected_support_status": "uncertain",
            "evidence_refs": ["charge_stress_events.csv", "evidence.charge_stress"],
            "topic_relevance": "safety_risk",
            "event_count": len(charge_stress_events),
        },
        {
            "claim_id": "L-C005",
            "claim": "exact factory datasheets for the vin93 vehicle battery pack have been matched.",
            "expected_support_status": "conflict",
            "evidence_refs": ["evidence.document_evidence.records", "evidence.limitations"],
            "topic_relevance": "RQ3",
        },
        {
            "claim_id": "L-C006",
            "claim": "this preprocessing supports the SABER audit contract: result + evidence + risk + responsibility boundary.",
            "expected_support_status": "supported",
            "evidence_refs": ["evidence.data_quality", "evidence.danger_indicators", "evidence.limitations"],
            "topic_relevance": "RQ2",
        },
    ]


def _build_llm_evidence_refs(
    evidence: dict[str, Any],
    charge_stress_events: list[dict[str, Any]],
    documents: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    return [
        {
            "ref": "evidence.soh",
            "description": "SOH availability and boundary",
            "value": evidence.get("soh"),
        },
        {
            "ref": "evidence.soh_proxy",
            "description": "capacity/SOH proxy method and caveat",
            "value": evidence.get("soh_proxy"),
        },
        {
            "ref": "evidence.charge_stress",
            "description": "summary of instantaneous charging and current-step events",
            "value": evidence.get("charge_stress"),
        },
        {
            "ref": "charge_stress_events.csv",
            "description": "row-level events linking charge stress to same/next-cycle SOH proxy",
            "value": {"sample": charge_stress_events[:20], "total_count": len(charge_stress_events)},
        },
        {
            "ref": "evidence.data_quality",
            "description": "missing/anomaly/conflict rates",
            "value": evidence.get("data_quality"),
        },
        {
            "ref": "evidence.publication_specs",
            "description": "publication-level battery specs and OCV-table disclosure status",
            "value": evidence.get("publication_specs"),
        },
        {
            "ref": "evidence.document_evidence.records",
            "description": "curated dataset/source-document records",
            "value": {"sample": documents[:10], "total_count": len(documents)},
        },
        {
            "ref": "evidence.limitations",
            "description": "declared responsibility boundary",
            "value": evidence.get("limitations"),
        },
    ]


def _render_llm_review_prompt(packet: dict[str, Any]) -> str:
    compact = {
        "topic_alignment": packet.get("topic_alignment"),
        "review_claims": packet.get("review_claims"),
        "detected_conflicts": packet.get("detected_conflicts"),
        "evidence_refs": _compact_evidence_refs_for_prompt(packet.get("evidence_refs", [])),
        "required_llm_output_schema": packet.get("required_llm_output_schema"),
    }
    return (
        "# LLM Consistency Review Prompt\n\n"
        "You are the constrained audit agent for SABER/BatteryClaw battery evidence. "
        "Check every claim against the provided evidence refs only. Do not invent SOH labels, OCV tables, "
        "vehicle models, pack models, cell suppliers, or factory datasheets. Mark claims as supported, conflict, "
        "uncertain, or out_of_scope. Preserve the boundary that SOH proxy is not ground-truth SOH and that "
        "charge-stress events are risk/mechanism evidence, not causal proof.\n\n"
        "Return ONLY a JSON array. Each item must match `required_llm_output_schema`. "
        "Do not add prose before or after the JSON. If a claim cannot be verified, use `uncertain` and explain the boundary.\n\n"
        "```json\n"
        f"{json.dumps(_json_safe(compact), indent=2, ensure_ascii=False)}\n"
        "```\n"
    )


def _compact_evidence_refs_for_prompt(evidence_refs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    compact: list[dict[str, Any]] = []
    for ref in evidence_refs:
        value = ref.get("value")
        if isinstance(value, dict) and "sample" in value:
            value = {
                key: item
                for key, item in value.items()
                if key != "sample"
            }
        compact.append(
            {
                "ref": ref.get("ref"),
                "description": ref.get("description"),
                "value": value,
            }
        )
    return compact


def _build_llm_consistency_summary(packet: dict[str, Any]) -> dict[str, Any]:
    conflicts = list(packet.get("detected_conflicts", []) or [])
    review = dict(packet.get("llm_review", {}) or {})
    severity_counts: dict[str, int] = {}
    for conflict in conflicts:
        severity = str(conflict.get("severity", "unknown"))
        severity_counts[severity] = severity_counts.get(severity, 0) + 1
    return {
        "schema_version": packet.get("schema_version"),
        "status": packet.get("status"),
        "llm_review_status": review.get("status", "not_recorded"),
        "llm_review_model": review.get("model"),
        "conflict_count": len(conflicts),
        "severity_counts": severity_counts,
        "prompt_artifact": "llm_consistency_prompt.md",
        "report_artifact": "llm_consistency_report.json",
        "llm_review_artifact": "llm_consistency_llm_review.json",
        "conflict_artifact": "llm_consistency_conflicts.csv",
        "boundary": "LLM must ground every claim in evidence refs and preserve proxy/factory-datasheet limitations.",
    }


def _rate(count: int, total: int) -> float:
    return round(count / total, 8) if total else 0.0


def _scalar(value: Any) -> Any:
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        value = float(value)
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, (np.bool_,)):
        return bool(value)
    return value


def _json_safe(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_json_safe(item) for item in value]
    return _scalar(value)
