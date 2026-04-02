#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import shutil
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import numpy as np


ROOT = Path("/Users/cliffcedar/Desktop/code/Battery_A2A_Framework")
SOURCE_SCRIPT = ROOT / "scripts" / "a2a_vs_standalone.py"
COMPARE_SCRIPT = ROOT / "scripts" / "run_source_rf_vs_rf_saber_llm_compare.py"
REPORT_SCRIPT = ROOT / "scripts" / "build_source_rf_vs_rf_saber_llm_compare_report.py"


def _load_module(path: Path, name: str):
    spec = spec_from_file_location(name, path)
    module = module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _load_compare_module():
    return _load_module(COMPARE_SCRIPT, "run_source_rf_vs_rf_saber_llm_compare_recompute")


def _load_source_module():
    return _load_module(SOURCE_SCRIPT, "a2a_vs_standalone_recompute")


def _rebuild_inputs(n_samples: int):
    os.environ["BATTERYCLAW_N_SAMPLES"] = str(n_samples)
    os.environ["BATTERYCLAW_FORCE_AU_ONLY_POLICY"] = "1"

    compare = _load_compare_module()
    a2a = _load_source_module()

    from sklearn.ensemble import RandomForestRegressor
    from batteryclaw.prediction_skill import ThreeHeadPredictionSkill

    records, _ = a2a.load_dataset()
    train, val, test = a2a.split_records(records)
    if len(val) == 0:
        fallback = test if len(test) > 0 else train[: max(1, min(5, len(train)))]
        val = list(fallback)
    if len(test) == 0:
        fallback = val if len(val) > 0 else train[: max(1, min(5, len(train)))]
        test = list(fallback)

    X_raw_train = np.array([r["raw_features"] for r in train])
    X_raw_val = np.array([r["raw_features"] for r in val])
    y_train = np.array([r["soh_proxy"] for r in train])
    y_val = np.array([r["soh_proxy"] for r in val])

    m_rf_raw, s_rf_raw = a2a.train_sklearn(
        RandomForestRegressor,
        X_raw_train,
        y_train,
        n_estimators=200,
        max_depth=8,
        random_state=42,
    )
    _ = a2a.predict_sklearn(m_rf_raw, s_rf_raw, X_raw_val)

    mech_idx = [i for i, name in enumerate(a2a.FEATURE_NAMES_SABER) if name in [
        "capacity_decay_rate", "resistance_proxy", "charge_curve_slope",
        "voltage_trend_slope", "voltage_rolling_std", "ic_peak_height",
    ]]
    X_saber_train = np.array([r["saber_features"] for r in train])
    X_saber_val = np.array([r["saber_features"] for r in val])
    X_hybrid_train = np.hstack([X_raw_train, X_saber_train[:, mech_idx]])
    X_hybrid_val = np.hstack([X_raw_val, X_saber_val[:, mech_idx]])
    mech_idx_prior = [i for i, name in enumerate(a2a.FEATURE_NAMES_SABER) if name in a2a.MECH_FEATURE_NAMES]
    X_mech_train = X_saber_train[:, mech_idx_prior]
    X_mech_val = X_saber_val[:, mech_idx_prior]

    m_rf_hybrid_sel, _ = a2a.train_sklearn(
        RandomForestRegressor,
        X_hybrid_train,
        y_train,
        n_estimators=300,
        max_depth=10,
        random_state=42,
    )
    rf_importance_hybrid = m_rf_hybrid_sel.feature_importances_
    selected_mask = rf_importance_hybrid >= 0.005

    skill_rf = ThreeHeadPredictionSkill(
        backbone_cls=RandomForestRegressor,
        backbone_params={"n_estimators": 500, "max_depth": 12, "random_state": 42, "min_samples_leaf": 2, "min_samples_split": 4},
    )
    skill_rf.fit(
        X_hybrid_train, X_raw_train, X_mech_train, y_train,
        X_hybrid_val, X_raw_val, X_mech_val, y_val,
        selected_mask,
    )

    X_raw_all = np.array([r["raw_features"] for r in records])
    X_saber_all = np.array([r["saber_features"] for r in records])
    X_hybrid_all = np.hstack([X_raw_all, X_saber_all[:, mech_idx]])
    X_mech_all = X_saber_all[:, mech_idx_prior]

    y_pred_rf_all = a2a.predict_sklearn(m_rf_raw, s_rf_raw, X_raw_all)
    raw_benchmark_inputs = [
        compare.build_raw_benchmark_audit_input(a2a, records[i], y_pred_rf_all[i])
        for i in range(len(records))
    ]

    y_pred_rf_saber_all, y_std_rf_saber_all, heads_rf_all = skill_rf.predict(X_hybrid_all, X_raw_all, X_mech_all)
    predictor_bundles_all = []
    for i in range(len(y_pred_rf_saber_all)):
        predictor_bundles_all.append(
            a2a.build_predictor_bundle(
                prior_soh=heads_rf_all["prior_pred"][i],
                tabular_pred=heads_rf_all["tabular_pred"][i],
                seq_residual_pred=heads_rf_all["sequence_pred"][i] - heads_rf_all["prior_pred"][i],
                prior_for_seq=heads_rf_all["prior_pred"][i],
                y_std=heads_rf_all["ensemble_uncertainty"][i],
                final_soh=y_pred_rf_saber_all[i],
            )
        )

    rf_importance = skill_rf._tab_model.feature_importances_ if hasattr(skill_rf._tab_model, "feature_importances_") else None
    saber_evidence_all = [
        a2a.build_evidence_package(
            records[i],
            y_pred_rf_saber_all[i],
            y_std_rf_saber_all[i],
            "random_forest",
            rf_importance,
            rf_model=skill_rf._tab_model,
            rf_scaler=skill_rf._tab_scaler,
            selected_mask=selected_mask,
            fleet_records=records,
            predictor_bundle=predictor_bundles_all[i],
        )
        for i in range(len(records))
    ]

    return records, raw_benchmark_inputs, saber_evidence_all


def _enrich_saber_evidence(records: list[dict], saber_evidence_all: list[dict], sample_indices: list[int]) -> dict[int, dict]:
    from batteryclaw.audit_agent import run_audit_agent
    from batteryclaw.retrieval import build_evidence_index
    from batteryclaw.policy_retrieval import build_australian_corpus

    retrieval_index = build_evidence_index(records, vehicle_id_field="car")
    policy_corpus = build_australian_corpus()
    enriched: dict[int, dict] = {}
    for idx in sorted(set(sample_indices)):
        meta = saber_evidence_all[idx].get("input_segment_metadata", {}) or {}
        vid = meta.get("vehicle_id", f"sample_{idx}")
        result = run_audit_agent(
            saber_evidence_all[idx],
            vid,
            status="ok",
            retrieval_index=retrieval_index,
            policy_corpus=policy_corpus,
            retrieval_enabled=True,
            policy_enabled=True,
            audit_mode="path_b_full",
            policy_routing_mode="jurisdiction_routed",
            path_a_input_mode="saber_evidence",
            report_kind="path_b_only",
        )
        enriched[idx] = result["effective_evidence_package"]
    return enriched


def recompute_validation(input_dir: Path, output_dir: Path) -> Path:
    from batteryclaw.audit_validation import aggregate_battery_audit_metrics, compute_battery_audit_metrics

    input_dir = input_dir.resolve()
    output_dir = output_dir.resolve()
    source_json = input_dir / "raw" / "source" / "a2a_vs_standalone.json"
    manifest_path = input_dir / "raw" / "source" / "audit_reports" / "audit_manifest.json"

    base_payload = json.loads(source_json.read_text(encoding="utf-8"))
    manifest_rows = json.loads(manifest_path.read_text(encoding="utf-8"))
    unique_indices = sorted({int(row["sample_index"]) for row in manifest_rows})
    n_samples = len(unique_indices)

    records, raw_benchmark_inputs, saber_evidence_all = _rebuild_inputs(n_samples)
    saber_indices = [int(row["sample_index"]) for row in manifest_rows if row["arm"] != "rf_path_a"]
    enriched_saber = _enrich_saber_evidence(records, saber_evidence_all, saber_indices)

    metric_rows = []
    for row in manifest_rows:
        idx = int(row["sample_index"])
        arm = row["arm"]
        report_text = Path(row["report_file"]).read_text(encoding="utf-8")
        evidence_package = raw_benchmark_inputs[idx] if arm == "rf_path_a" else enriched_saber[idx]
        metrics = compute_battery_audit_metrics(report=report_text, evidence_package=evidence_package, arm=arm)
        metrics.update(
            {
                "arm": arm,
                "model": row["model"],
                "vehicle_id": row["vehicle_id"],
                "sample_index": idx,
                "report_file": row["report_file"],
            }
        )
        metric_rows.append(metrics)

    validation_tables = aggregate_battery_audit_metrics(metric_rows)

    raw_source_dir = output_dir / "raw" / "source"
    audit_dir = raw_source_dir / "audit_reports"
    summary_dir = output_dir / "summary"
    report_dir = output_dir / "report"
    for path in [raw_source_dir, audit_dir, summary_dir, report_dir]:
        path.mkdir(parents=True, exist_ok=True)

    manifest_copy_path = audit_dir / "audit_manifest.json"
    manifest_copy_path.write_text(json.dumps(manifest_rows, indent=2, ensure_ascii=False), encoding="utf-8")

    payload = dict(base_payload)
    payload.update(
        {
            "battery_audit_factuality": validation_tables["battery_audit_factuality"],
            "battery_audit_grounding": validation_tables["battery_audit_grounding"],
            "battery_audit_governance": validation_tables["battery_audit_governance"],
            "evidence_package_consumption": validation_tables["evidence_package_consumption"],
            "battery_audit_credibility": validation_tables["battery_audit_credibility"],
            "battery_audit_metric_rows": metric_rows,
            "battery_audit_metric_rows_path": str(summary_dir / "battery_audit_metric_rows.csv"),
            "audit_manifest_path": str(manifest_copy_path),
            "validation_recompute_source_dir": str(input_dir),
        }
    )

    new_source_json = raw_source_dir / "a2a_vs_standalone.json"
    new_source_json.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    report_module = _load_module(REPORT_SCRIPT, "build_source_rf_vs_rf_saber_llm_compare_report_recompute")
    report_module.build_compare_report(
        source_json_path=new_source_json,
        report_dir=report_dir,
        summary_dir=summary_dir,
        report_title="RF vs RF(SABER) LLM Audit Comparison",
    )

    run_manifest = {
        "mode": "source-rf-vs-rf-saber-validation-recompute",
        "input_result_dir": str(input_dir),
        "source_json": str(new_source_json),
        "audit_manifest": str(manifest_copy_path),
        "report_md": str(report_dir / "experiment_report.md"),
        "appendix_md": str(report_dir / "experiment_appendix_tables.md"),
    }
    (output_dir / "run_manifest.json").write_text(json.dumps(run_manifest, indent=2), encoding="utf-8")
    return output_dir


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input-dir", type=Path, required=True)
    parser.add_argument("--result-dir", type=Path, required=True)
    args = parser.parse_args()
    out = recompute_validation(args.input_dir, args.result_dir)
    print(f"Results written to: {out}")


if __name__ == "__main__":
    main()
