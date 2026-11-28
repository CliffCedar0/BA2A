from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import pandas as pd


DEFAULT_PREPROCESSED_DIR = Path("artifacts/liu_preprocessed/vin93")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Streamlit browser for Liu vin93 SABER-AuditBench artifacts.")
    parser.add_argument("--preprocessed-dir", type=Path, default=DEFAULT_PREPROCESSED_DIR)
    args, _ = parser.parse_known_args(argv)
    return args


def load_json(path: Path) -> dict[str, Any]:
    if not path.exists() or path.stat().st_size == 0:
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists() or path.stat().st_size == 0:
        return []
    records: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                records.append(json.loads(line))
    return records


def load_csv(path: Path, *, nrows: int | None = None) -> pd.DataFrame:
    if not path.exists() or path.stat().st_size == 0:
        return pd.DataFrame()
    try:
        return pd.read_csv(path, nrows=nrows)
    except pd.errors.EmptyDataError:
        return pd.DataFrame()


def main(argv: list[str] | None = None) -> None:
    import streamlit as st

    args = parse_args(argv)
    st.set_page_config(page_title="Liu vin93 SABER-AuditBench", layout="wide")
    st.title("Liu vin93 SABER-AuditBench")

    preprocessed_dir = Path(st.sidebar.text_input("Preprocessed directory", value=str(args.preprocessed_dir)))
    saber_dir = preprocessed_dir / "saber_auditbench"
    evidence = load_json(preprocessed_dir / "evidence_package.json")
    raw_path = saber_dir / "raw_ev_bms_data.csv"
    audit_cases = load_jsonl(saber_dir / "audit_cases.jsonl")
    feature_profiles = load_jsonl(saber_dir / "battery_feature_profiles.jsonl")
    event_evidence = load_jsonl(saber_dir / "event_evidence.jsonl")
    docs = load_jsonl(saber_dir / "synthetic_documents.jsonl")
    rule_flags = load_jsonl(saber_dir / "rule_flags.jsonl")
    packages = load_jsonl(saber_dir / "evidence_packages.jsonl")
    labels = load_jsonl(saber_dir / "labels.jsonl")
    splits = load_json(saber_dir / "splits.json")
    factory_documents = load_json(saber_dir / "factory_document_evidence.json")
    llm_reviews = load_jsonl(saber_dir / "llm_consistency_reviews.jsonl")
    llm_summary = load_json(saber_dir / "llm_consistency_summary.json")

    if not feature_profiles:
        st.warning("No SABER-AuditBench artifacts found. Run preprocessing first.")
        st.code(
            ".venv/bin/python scripts/preprocess_liu_vin93.py "
            "--input datasets/liu/vin93.csv "
            "--output-dir artifacts/liu_preprocessed/vin93 "
            "--audit-window-cycles 10 "
            "--audit-window-stride 1"
        )
        return

    feature_table = _feature_profiles_to_table(feature_profiles)
    st.caption(
        "Real EV/BMS Data -> Audit Case -> Event Evidence -> Battery Feature Profile -> "
        "Synthetic Documents -> Rule Flags -> Evidence Package -> LLM Consistency Review -> Labels"
    )
    cols = st.columns(6)
    cols[0].metric("Audit cases", f"{len(audit_cases):,}")
    cols[1].metric("Feature profiles", f"{len(feature_profiles):,}")
    cols[2].metric("Event evidence", f"{len(event_evidence):,}")
    cols[3].metric("Synthetic claims", f"{len(docs):,}")
    cols[4].metric("Rule flags", f"{len(rule_flags):,}")
    cols[5].metric("Labels", f"{len(labels):,}")

    (
        overview_tab,
        raw_tab,
        cases_tab,
        features_tab,
        events_tab,
        docs_tab,
        factory_tab,
        flags_tab,
        package_tab,
        llm_tab,
        labels_tab,
        splits_tab,
    ) = st.tabs(
        [
            "Overview",
            "Raw EV/BMS Data",
            "Audit Cases",
            "Battery Feature Profiles",
            "Event Evidence",
            "Synthetic Documents",
            "Factory Documents",
            "Rule Flags",
            "Evidence Packages",
            "LLM Consistency",
            "Labels",
            "Splits",
        ]
    )

    with overview_tab:
        st.subheader("SABER-AuditBench Overview")
        left, middle, right = st.columns(3)
        if not feature_table.empty:
            left.markdown("#### Classification Feature Signals")
            signal_cols = [
                column
                for column in (
                    "soh_proxy",
                    "voltage_spread_p95",
                    "temperature_spread_p95",
                    "sensor_outlier_ratio",
                )
                if column in feature_table.columns
            ]
            if signal_cols:
                left.line_chart(feature_table[["case_index", *signal_cols]].set_index("case_index"))
            middle.markdown("#### Safety Events")
            event_frame = pd.DataFrame(event_evidence)
            if not event_frame.empty:
                middle.bar_chart(event_frame["event_type"].value_counts())
            right.markdown("#### Feature Availability")
            availability = _availability_frame(feature_profiles)
            if not availability.empty:
                right.bar_chart(availability.set_index("status")["count"])

        st.markdown("#### Artifact Contract")
        st.dataframe(
            pd.DataFrame(
                [
                    {"file": "raw_ev_bms_data.csv", "role": "Cleaned real EV/BMS scalar telemetry with raw/clean voltage and current."},
                    {"file": "audit_cases.jsonl", "role": "vehicle_id + battery_id + 10-cycle diagnostic windows."},
                    {"file": "battery_feature_profiles.jsonl", "role": "Core retired-battery sorting features with value/status/source/reason."},
                    {"file": "event_evidence.jsonl", "role": "Rule-extracted overcharge, overdischarge, current, temperature, SOH proxy, and SOC conflict evidence."},
                    {"file": "synthetic_documents.jsonl", "role": "Synthetic battery passport, maintenance, incident, lab report, and transfer claims."},
                    {"file": "factory_document_evidence.json", "role": "Publication-level specs and explicit missing factory datasheet boundary."},
                    {"file": "rule_flags.jsonl", "role": "Rule-based audit clues, not final labels."},
                    {"file": "evidence_packages.jsonl", "role": "LLM input; labels are excluded."},
                    {"file": "llm_consistency_reviews.jsonl", "role": "Local LLM claim/evidence consistency reviews."},
                    {"file": "labels.jsonl", "role": "Evaluation-only ground truth."},
                    {"file": "splits.json", "role": "Time-contiguous train/dev/test split."},
                ]
            ),
            width="stretch",
        )
        if evidence:
            st.markdown("#### Preprocessing Summary")
            st.json(evidence.get("saber_auditbench", {}))

    with raw_tab:
        st.subheader("Raw EV/BMS Data")
        st.caption("Preview of cleaned scalar telemetry. This full time series is not passed directly to the LLM.")
        raw_preview = load_csv(raw_path, nrows=5000)
        if raw_preview.empty:
            st.info("No raw_ev_bms_data.csv found.")
        else:
            st.dataframe(raw_preview, width="stretch")

    with cases_tab:
        st.subheader("Audit Cases")
        case_frame = pd.DataFrame(audit_cases)
        if case_frame.empty:
            st.info("No audit_cases.jsonl found.")
        else:
            st.dataframe(_arrow_safe_frame(case_frame), width="stretch")

    with features_tab:
        st.subheader("Battery Feature Profiles")
        selected_case = st.selectbox("Audit case", feature_table["case_id"].tolist())
        selected_feature = next(profile for profile in feature_profiles if profile["case_id"] == selected_case)
        flat = _feature_flat(selected_feature)
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("SOH proxy", _format_number(flat.get("soh_proxy")))
        m2.metric("Voltage spread P95", _format_number(flat.get("voltage_spread_p95"), " V"))
        m3.metric("Safety events", _format_number(flat.get("safety_event_count")))
        m4.metric("Sensor outlier ratio", _format_number(flat.get("sensor_outlier_ratio")))
        st.markdown("#### Feature Table")
        st.dataframe(feature_table, width="stretch")
        st.markdown("#### Selected Feature Profile JSON")
        st.json(selected_feature)

    with events_tab:
        st.subheader("Event Evidence")
        st.caption("Event truth is rule-based; LLM audits whether documents conflict with these events.")
        events = pd.DataFrame(event_evidence)
        if events.empty:
            st.info("No event evidence found.")
        else:
            event_types = ["all", *sorted(events["event_type"].dropna().unique())]
            selected_type = st.selectbox("Event type", event_types)
            view = events if selected_type == "all" else events[events["event_type"] == selected_type]
            c1, c2 = st.columns(2)
            c1.markdown("#### Event Type Counts")
            c1.bar_chart(events["event_type"].value_counts())
            c2.markdown("#### Events by Case")
            c2.bar_chart(events.groupby("case_id").size().rename("events"))
            st.dataframe(_arrow_safe_frame(view), width="stretch")

    with docs_tab:
        st.subheader("Synthetic Documents")
        doc_frame = pd.DataFrame(docs)
        if doc_frame.empty:
            st.info("No synthetic document claims found.")
        else:
            case_filter = st.selectbox("Case", ["all", *feature_table["case_id"].tolist()], key="doc_case")
            view = doc_frame if case_filter == "all" else doc_frame[doc_frame["case_id"] == case_filter]
            st.dataframe(_arrow_safe_frame(view), width="stretch")

    with factory_tab:
        st.subheader("Factory Documents")
        if not factory_documents:
            st.info("No factory_document_evidence.json found.")
        else:
            st.warning(factory_documents.get("audit_use", ""))
            cols = st.columns(3)
            cols[0].metric("Status", str(factory_documents.get("status", "unknown")))
            cols[1].metric("Matched factory docs", len(factory_documents.get("matched_factory_documents", [])))
            cols[2].metric("Missing mapping fields", len(factory_documents.get("missing_mapping_fields", [])))
            st.markdown("#### Publication-Level Specs")
            st.json(factory_documents.get("publication_level_specs", {}))
            st.markdown("#### Source Documents")
            st.dataframe(_arrow_safe_frame(pd.DataFrame(factory_documents.get("source_documents", []))), width="stretch")

    with flags_tab:
        st.subheader("Rule Flags")
        flag_frame = pd.DataFrame(rule_flags)
        if flag_frame.empty:
            st.info("No rule flags found.")
        else:
            st.bar_chart(flag_frame["flag_type"].value_counts())
            st.dataframe(_arrow_safe_frame(flag_frame), width="stretch")

    with package_tab:
        st.subheader("Evidence Packages")
        package_cases = [package["metadata"]["case_id"] for package in packages]
        selected_package_case = st.selectbox("Package case", package_cases)
        package = next(item for item in packages if item["metadata"]["case_id"] == selected_package_case)
        st.info(package.get("audit_instruction", ""))
        st.json(package)

    with llm_tab:
        st.subheader("LLM Consistency")
        st.caption("Local LLM checks claim/evidence consistency only; it does not generate ground-truth labels.")
        st.json(llm_summary)
        if not llm_reviews:
            st.info(
                "No completed reviews yet. Run: "
                ".venv/bin/python scripts/run_liu_auditbench_llm_audit.py "
                "--auditbench-dir artifacts/liu_preprocessed/vin93/saber_auditbench --model qwen2.5:7b"
            )
        else:
            review_frame = pd.DataFrame(llm_reviews)
            st.bar_chart(review_frame["llm_review_status"].value_counts())
            st.dataframe(_arrow_safe_frame(review_frame.drop(columns=["raw_review_text"], errors="ignore")), width="stretch")

    with labels_tab:
        st.subheader("Labels")
        st.warning("Evaluation only: labels.jsonl is not included in evidence packages or LLM prompts.")
        label_frame = pd.DataFrame(labels)
        if label_frame.empty:
            st.info("No labels.jsonl found.")
        else:
            left, right = st.columns(2)
            left.markdown("#### Consistency Labels")
            left.bar_chart(label_frame["consistency_label"].value_counts())
            right.markdown("#### Classification Labels")
            right.bar_chart(label_frame["classification_label"].value_counts())
            st.dataframe(_arrow_safe_frame(label_frame), width="stretch")

    with splits_tab:
        st.subheader("Splits")
        st.caption("vin93 has one vehicle/battery, so v1 uses a time-contiguous split.")
        if not splits:
            st.info("No splits.json found.")
        else:
            split_rows = [{"split": key, "case_count": len(splits.get(key, []))} for key in ("train", "dev", "test")]
            st.dataframe(pd.DataFrame(split_rows), width="stretch")
            st.json(splits)


def _feature_profiles_to_table(feature_profiles: list[dict[str, Any]]) -> pd.DataFrame:
    rows = []
    for index, profile in enumerate(feature_profiles):
        rows.append({"case_index": index, "case_id": profile["case_id"], **_feature_flat(profile)})
    return pd.DataFrame(rows)


def _feature_flat(profile: dict[str, Any]) -> dict[str, Any]:
    groups = profile.get("feature_groups", {})
    health = groups.get("health", {})
    consistency = groups.get("consistency", {})
    safety = groups.get("safety", {})
    usage = groups.get("usage", {})
    soc = groups.get("soc_behavior", {})
    audit = groups.get("audit_credibility", {})
    safety_event_count = sum(
        _feature_value(safety.get(name), default=0)
        for name in ("overcharge_count", "overdischarge_count", "current_spike_count")
    )
    return {
        "soh_proxy": _feature_value(health.get("soh_proxy")),
        "available_capacity_ah_proxy": _feature_value(health.get("available_capacity_ah_proxy")),
        "cycle_count": _feature_value(health.get("cycle_count")),
        "voltage_spread_p95": _feature_value(consistency.get("voltage_spread_p95")),
        "voltage_std_p95": _feature_value(consistency.get("voltage_std_p95")),
        "temperature_spread_p95": _feature_value(consistency.get("temperature_spread_p95")),
        "temperature_std_p95": _feature_value(consistency.get("temperature_std_p95")),
        "safety_event_count": safety_event_count,
        "high_temp_duration_min": _feature_value(safety.get("high_temp_duration_min")),
        "fast_charge_ratio": _feature_value(usage.get("fast_charge_ratio")),
        "soc_jump_count": _feature_value(soc.get("soc_jump_count")),
        "data_coverage_ratio": _feature_value(audit.get("data_coverage_ratio")),
        "sensor_outlier_ratio": _feature_value(audit.get("sensor_outlier_ratio")),
        "missing_critical_fields_count": _feature_value(audit.get("missing_critical_fields_count")),
    }


def _feature_value(feature: Any, default: Any = None) -> Any:
    if not isinstance(feature, dict):
        return default
    value = feature.get("value")
    return default if value is None else value


def _availability_frame(feature_profiles: list[dict[str, Any]]) -> pd.DataFrame:
    counts: dict[str, int] = {}
    for profile in feature_profiles:
        for status, count in profile.get("feature_availability", {}).items():
            counts[status] = counts.get(status, 0) + int(count)
    return pd.DataFrame([{"status": key, "count": value} for key, value in sorted(counts.items())])


def _format_number(value: Any, suffix: str = "") -> str:
    try:
        if pd.isna(value):
            return "n/a"
        return f"{float(value):,.3f}{suffix}"
    except (TypeError, ValueError):
        return "n/a"


def _arrow_safe_frame(frame: pd.DataFrame) -> pd.DataFrame:
    out = frame.copy()
    for column in out.columns:
        if out[column].dtype == "object":
            out[column] = out[column].map(_display_cell)
    return out


def _display_cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    try:
        if pd.isna(value):
            return ""
    except (TypeError, ValueError):
        pass
    return str(value)


def add_visual_diagnostics(frame: pd.DataFrame) -> pd.DataFrame:
    out = frame.copy()
    anomaly_columns = [
        column
        for column in (
            "soc_invalid",
            "illegal_status",
            "current_sentinel",
            "totalvoltage_zero",
            "totalcurrent_spike",
            "totalvoltage_spike",
            "current_status_conflict",
            "voltage_consistency_conflict",
        )
        if column in out.columns
    ]
    out["has_anomaly"] = out[anomaly_columns].any(axis=1) if anomaly_columns else False
    out["current_delta"] = out.get("totalcurrent", pd.Series(dtype=float)) - out.get(
        "totalcurrent_clean", pd.Series(dtype=float)
    )
    out["voltage_delta"] = out.get("totalvoltage", pd.Series(dtype=float)) - out.get(
        "totalvoltage_clean", pd.Series(dtype=float)
    )
    out["abs_visual_delta"] = out[["current_delta", "voltage_delta"]].abs().max(axis=1)
    return out


def best_cycle_default_index(samples: pd.DataFrame, sample_labels: list[str]) -> int:
    if samples.empty or not sample_labels:
        return 0
    scores: dict[str, float] = {}
    for label, group in samples.groupby("sample_file"):
        diagnostics = add_visual_diagnostics(group)
        scores[str(label)] = float(diagnostics["has_anomaly"].sum()) * 1000.0 + float(
            diagnostics["abs_visual_delta"].fillna(0).max()
        )
    best_label = max(sample_labels, key=lambda label: scores.get(label, 0.0))
    return sample_labels.index(best_label)


if __name__ == "__main__":
    main()
