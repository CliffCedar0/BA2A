#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import numpy as np

try:
    from tqdm.auto import tqdm
except Exception:  # pragma: no cover
    def tqdm(iterable=None, *args, **kwargs):
        return iterable


ROOT = Path("/Users/cliffcedar/Desktop/code/Battery_A2A_Framework")
RESULTS_ROOT = ROOT / "results"
SOURCE_SCRIPT = ROOT / "scripts" / "a2a_vs_standalone.py"
REPORT_SCRIPT = ROOT / "scripts" / "build_source_rf_vs_rf_saber_llm_compare_report.py"


def load_source_module():
    spec = spec_from_file_location("a2a_vs_standalone_rf_compare", SOURCE_SCRIPT)
    module = module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _arm_model_name(arm: str) -> str:
    if arm == "rf_path_a":
        return "Random Forest"
    if arm in {"rf_saber_path_a", "rf_saber_path_b"}:
        return "Random Forest (SABER)"
    return "Unknown"


def build_raw_benchmark_audit_input(a2a, rec: dict, y_pred: float) -> dict:
    raw = rec["raw_arrays"]
    feats = dict(zip(a2a.FEATURE_NAMES_RAW, rec["raw_features"]))
    td = a2a.THRESHOLD_DEFINITIONS

    quality_flags: list[str] = []
    if feats["max_cell_imbalance_v"] > td["cell_imbalance_v"]["value"]:
        quality_flags.append("high_cell_imbalance")
    if feats["soc_delta"] < td["short_charge_soc_delta"]["value"]:
        quality_flags.append("short_charge_segment")
    if feats["mean_probe_temp_c"] > td["high_temperature_c"]["value"]:
        quality_flags.append("high_temperature")

    v_mean = float(feats["mean_cell_voltage_v"])
    v_span = float(feats["voltage_span_v"])
    voltage_window = f"[{v_mean:.2f}, {v_mean + v_span:.2f}] V"
    temperature_band = f"[{float(np.min(raw['t_min'])):.1f}, {float(np.max(raw['t_max'])):.1f}] C"
    observed_peak_temperature = f"{float(np.max(raw['t_max'])):.1f} C"

    return {
        "algorithm_family": "random_forest",
        "capacity_soh": round(float(y_pred), 6),
        "quality_flags": quality_flags,
        "voltage_window": voltage_window,
        "temperature_band": temperature_band,
        "observed_peak_temperature": observed_peak_temperature,
        "duration_seconds": round(float(feats["duration_seconds"]), 2),
        "soc_delta": round(float(feats["soc_delta"]), 2),
        "charge_capacity_ah_proxy": round(float(feats["charge_capacity_ah_proxy"]), 4),
        "odometer_end_km": round(float(feats["odometer_end_km"]), 2),
        "max_cell_imbalance_v": round(float(feats["max_cell_imbalance_v"]), 6),
        "mean_probe_temp_c": round(float(feats["mean_probe_temp_c"]), 2),
        "mean_totalcurrent_a": round(float(feats["mean_totalcurrent_a"]), 2),
        "max_totalcurrent_a": round(float(feats["max_totalcurrent_a"]), 2),
        "input_segment_metadata": {
            "vehicle_id": f"car_{rec['car']}",
            "segment_id": f"seg_{rec['car']}_{int(rec['mileage'])}",
            "assessment_timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
        },
    }


def run_comparison_arm(
    arm: str,
    evidence_packages: list[dict],
    export_dir: Path,
    timestamp: str,
    audit_mode: str,
    path_a_input_mode: str,
    policy_mode: str,
    report_kind: str,
    progress_label: str,
    retrieval_index=None,
    policy_corpus=None,
    max_workers: int = 4,
) -> tuple[list[dict], list[dict], list[dict]]:
    """Run a comparison arm using the full runtime pipeline.

    For all arms (including path_b_only), uses ``run_audit_agent_runtime``
    which runs the complete pipeline:
      1. Generate Path A (LLM) and Path B (template) reports
      2. Evaluate process credibility using both paths
      3. Re-generate Path B with credibility context injected
    This ensures Path B benefits from LLM-informed credibility evaluation.
    """
    from batteryclaw.audit_agent import run_audit_agent_runtime
    from batteryclaw.audit_validation import compute_battery_audit_metrics

    export_dir.mkdir(parents=True, exist_ok=True)
    n_total = len(evidence_packages)

    def _run_one(idx_ep: tuple[int, dict]) -> tuple[int, dict, dict, dict]:
        idx, ep = idx_ep
        meta = ep.get("input_segment_metadata", {}) or {}
        vid = meta.get("vehicle_id", f"sample_{idx}")

        # Use the full runtime pipeline (with credibility + Path B re-generation)
        runtime_result = run_audit_agent_runtime(
            ep,
            vehicle_id=vid,
            status="ok",
            retrieval_index=retrieval_index,
            policy_corpus=policy_corpus,
            retrieval_enabled=retrieval_index is not None,
            policy_enabled=policy_corpus is not None,
            audit_mode=audit_mode,
            policy_routing_mode="jurisdiction_routed" if policy_mode == "AU-only routed" else "jurisdiction_routed",
            path_a_input_mode=path_a_input_mode,
        )

        # Select report text and scores based on the arm's report_kind
        if report_kind == "path_b_only":
            report_text = runtime_result.constrained_report
            scores = runtime_result.constrained_assessment
        else:
            report_text = runtime_result.unconstrained_report
            scores = runtime_result.unconstrained_assessment

        effective_ep = runtime_result.effective_evidence_package or ep
        report_path = export_dir / f"{vid}_sample{idx}_{arm}_{timestamp}.md"
        report_path.write_text(report_text, encoding="utf-8")

        row = {
            "arm": arm,
            "model": _arm_model_name(arm),
            "vehicle_id": vid,
            "sample_index": int(idx),
            "report_file": str(report_path),
            "hallucination": None if scores is None else scores["hallucination_rate"],
            "traceability": None if scores is None else scores["evidence_traceability"],
            "meta_coverage": None if scores is None else scores["meta_cognitive_declaration_coverage"],
        }
        manifest_row = {
            "sample_index": int(idx),
            "vehicle_id": vid,
            "model": _arm_model_name(arm),
            "arm": arm,
            "audit_mode": audit_mode,
            "path_a_input_mode": path_a_input_mode,
            "policy_mode": policy_mode,
            "report_file": str(report_path),
            "status": "ok",
        }

        validation_metrics = compute_battery_audit_metrics(
            report=report_text,
            evidence_package=effective_ep,
            arm=arm,
        )
        validation_metrics.update(
            {
                "arm": arm,
                "model": _arm_model_name(arm),
                "vehicle_id": vid,
                "sample_index": int(idx),
                "report_file": str(report_path),
            }
        )
        return idx, row, manifest_row, validation_metrics

    ordered: dict[int, tuple[dict, dict, dict]] = {}
    errors = 0
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = {pool.submit(_run_one, (i, ep)): i for i, ep in enumerate(evidence_packages)}
        with tqdm(total=n_total, desc=progress_label, unit="sample", dynamic_ncols=True, leave=False) as pbar:
            for future in as_completed(futures):
                try:
                    idx, row, manifest, metric = future.result()
                    ordered[idx] = (row, manifest, metric)
                except Exception as exc:
                    errors += 1
                    print(f"  [warn] {arm} sample failed: {exc}", flush=True)
                pbar.update(1)
                pbar.set_postfix(done=len(ordered), errors=errors)

    rows = []
    manifest_rows = []
    metric_rows = []
    for i in range(n_total):
        if i in ordered:
            row, manifest, metric = ordered[i]
            rows.append(row)
            manifest_rows.append(manifest)
            metric_rows.append(metric)

    if errors:
        print(f"  [{arm}] {errors}/{n_total} samples failed", flush=True)
    return rows, manifest_rows, metric_rows


def summarize_arm(arm: str, rows: list[dict]) -> dict:
    valid = [r for r in rows if r["hallucination"] is not None]
    if not valid:
        return {
            "Arm": arm,
            "Model": _arm_model_name(arm),
            "Reports": 0,
            "Hallucination": None,
            "Traceability": None,
            "Meta Coverage": None,
        }
    return {
        "Arm": arm,
        "Model": _arm_model_name(arm),
        "Reports": len(valid),
        "Hallucination": round(float(np.mean([r["hallucination"] for r in valid])), 4),
        "Traceability": round(float(np.mean([r["traceability"] for r in valid])), 4),
        "Meta Coverage": round(float(np.mean([r["meta_coverage"] for r in valid])), 4),
    }


def align_path_rows(rf_rows: list[dict], saber_path_a_rows: list[dict], saber_path_b_rows: list[dict]) -> list[dict]:
    rf_map = {(r["vehicle_id"], r["sample_index"]): r["report_file"] for r in rf_rows}
    saber_a_map = {(r["vehicle_id"], r["sample_index"]): r["report_file"] for r in saber_path_a_rows}
    saber_b_map = {(r["vehicle_id"], r["sample_index"]): r["report_file"] for r in saber_path_b_rows}
    keys = sorted(set(rf_map) | set(saber_a_map) | set(saber_b_map), key=lambda x: x[1])
    return [
        {
            "Vehicle ID": vehicle_id,
            "Sample Index": sample_index,
            "RF PathA": rf_map.get((vehicle_id, sample_index), ""),
            "RF(SABER) PathA": saber_a_map.get((vehicle_id, sample_index), ""),
            "RF(SABER) PathB": saber_b_map.get((vehicle_id, sample_index), ""),
        }
        for vehicle_id, sample_index in keys
    ]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--n", type=int, default=1000)
    parser.add_argument("--workers", type=int, default=None, help="Max concurrent workers per arm (default: BATTERYCLAW_AUDIT_SAMPLE_WORKERS or 4)")
    parser.add_argument("--result-dir", type=Path, default=None)
    args = parser.parse_args()

    if args.workers is not None:
        os.environ["BATTERYCLAW_AUDIT_SAMPLE_WORKERS"] = str(args.workers)

    timestamp = time.strftime("%Y%m%d_%H%M%S")
    result_dir = args.result_dir or (RESULTS_ROOT / f"{timestamp}_source1000_rf_vs_rf_saber_llm_compare")
    raw_source_dir = result_dir / "raw" / "source"
    audit_root = raw_source_dir / "audit_reports"
    summary_dir = result_dir / "summary"
    report_dir = result_dir / "report"
    for path in [raw_source_dir, audit_root, summary_dir, report_dir]:
        path.mkdir(parents=True, exist_ok=True)

    os.environ["BATTERYCLAW_N_SAMPLES"] = str(args.n)
    os.environ["BATTERYCLAW_SOURCE_OUTPUT_DIR"] = str(raw_source_dir)
    os.environ["BATTERYCLAW_SOURCE_RESULTS_DIR"] = str(raw_source_dir)
    os.environ["BATTERYCLAW_FORCE_AU_ONLY_POLICY"] = "1"

    a2a = load_source_module()
    from sklearn.ensemble import RandomForestRegressor
    from batteryclaw.prediction_skill import ThreeHeadPredictionSkill
    from batteryclaw.retrieval import build_evidence_index
    from batteryclaw.policy_retrieval import build_australian_corpus
    from batteryclaw.audit_validation import aggregate_battery_audit_metrics

    t_total = time.time()
    records, _ = a2a.load_dataset()
    train, val, test = a2a.split_records(records)
    if len(val) == 0:
        fallback = test if len(test) > 0 else train[: max(1, min(5, len(train)))]
        val = list(fallback)
        print(f"Validation split empty under n={args.n}; reusing {len(val)} samples for smoke-compatible validation.")
    if len(test) == 0:
        fallback = val if len(val) > 0 else train[: max(1, min(5, len(train)))]
        test = list(fallback)
        print(f"Test split empty under n={args.n}; reusing {len(test)} samples for smoke-compatible evaluation.")

    X_raw_train = np.array([r["raw_features"] for r in train])
    X_raw_val = np.array([r["raw_features"] for r in val])
    X_raw_test = np.array([r["raw_features"] for r in test])
    y_train = np.array([r["soh_proxy"] for r in train])
    y_val = np.array([r["soh_proxy"] for r in val])
    y_test = np.array([r["soh_proxy"] for r in test])

    # Standalone RF
    t_rf_train = time.time()
    m_rf_raw, s_rf_raw = a2a.train_sklearn(
        RandomForestRegressor,
        X_raw_train,
        y_train,
        n_estimators=200,
        max_depth=8,
        random_state=42,
    )
    rf_train_time = time.time() - t_rf_train
    t_rf_validation = time.time()
    y_pred_rf_val = a2a.predict_sklearn(m_rf_raw, s_rf_raw, X_raw_val)
    _ = a2a.compute_metrics(y_val, y_pred_rf_val)
    rf_validation_time = time.time() - t_rf_validation
    y_pred_rf_test = a2a.predict_sklearn(m_rf_raw, s_rf_raw, X_raw_test)
    rf_metrics = a2a.compute_metrics(y_test, y_pred_rf_test)

    # RF(SABER)
    t_rf_saber_train = time.time()
    mech_idx = [i for i, name in enumerate(a2a.FEATURE_NAMES_SABER) if name in [
        "capacity_decay_rate", "resistance_proxy", "charge_curve_slope",
        "voltage_trend_slope", "voltage_rolling_std", "ic_peak_height",
    ]]
    X_saber_train = np.array([r["saber_features"] for r in train])
    X_saber_val = np.array([r["saber_features"] for r in val])
    X_saber_test = np.array([r["saber_features"] for r in test])
    X_hybrid_train = np.hstack([X_raw_train, X_saber_train[:, mech_idx]])
    X_hybrid_val = np.hstack([X_raw_val, X_saber_val[:, mech_idx]])
    X_hybrid_test = np.hstack([X_raw_test, X_saber_test[:, mech_idx]])

    m_rf_hybrid_sel, s_rf_hybrid_sel = a2a.train_sklearn(
        RandomForestRegressor,
        X_hybrid_train,
        y_train,
        n_estimators=300,
        max_depth=10,
        random_state=42,
    )
    rf_importance_hybrid = m_rf_hybrid_sel.feature_importances_
    selected_mask = rf_importance_hybrid >= 0.005
    mech_idx_prior = [i for i, name in enumerate(a2a.FEATURE_NAMES_SABER) if name in a2a.MECH_FEATURE_NAMES]
    X_mech_train = X_saber_train[:, mech_idx_prior]
    X_mech_val = X_saber_val[:, mech_idx_prior]
    X_mech_test = X_saber_test[:, mech_idx_prior]

    skill_rf = ThreeHeadPredictionSkill(
        backbone_cls=RandomForestRegressor,
        backbone_params={"n_estimators": 500, "max_depth": 12, "random_state": 42, "min_samples_leaf": 2, "min_samples_split": 4},
    )
    skill_rf.fit(
        X_hybrid_train, X_raw_train, X_mech_train, y_train,
        X_hybrid_val, X_raw_val, X_mech_val, y_val,
        selected_mask,
    )
    rf_saber_train_time = time.time() - t_rf_saber_train
    t_rf_saber_validation = time.time()
    y_pred_rf_saber_val, y_std_rf_saber_val, heads_rf_val = skill_rf.predict(X_hybrid_val, X_raw_val, X_mech_val)
    _ = a2a.compute_metrics(y_val, y_pred_rf_saber_val)
    rf_saber_validation_time = time.time() - t_rf_saber_validation
    y_pred_rf_saber_test, y_std_rf_saber_test, heads_rf_test = skill_rf.predict(X_hybrid_test, X_raw_test, X_mech_test)
    rf_saber_metrics = a2a.compute_metrics(y_test, y_pred_rf_saber_test)
    rf_importance = skill_rf._tab_model.feature_importances_ if hasattr(skill_rf._tab_model, "feature_importances_") else None

    # All-source predictions for audit export
    X_raw_all = np.array([r["raw_features"] for r in records])
    X_saber_all = np.array([r["saber_features"] for r in records])
    X_hybrid_all = np.hstack([X_raw_all, X_saber_all[:, mech_idx]])
    X_mech_all = X_saber_all[:, mech_idx_prior]

    y_pred_rf_all = a2a.predict_sklearn(m_rf_raw, s_rf_raw, X_raw_all)
    raw_benchmark_inputs = [
        build_raw_benchmark_audit_input(a2a, records[i], y_pred_rf_all[i])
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

    evidence_rf_saber_all = [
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

    # ── DAEI: Domain-Aware Epistemic Inflation (C2) ──
    # Compute MMD domain shift between train/test splits and inject into
    # evidence packages so the audit pipeline (C1) reflects domain awareness.
    from batteryclaw.generalization import analyze_domain_shift, inflation_factor_from_mmd
    try:
        src_std = np.where(X_raw_train.std(0) < 1e-9, 1.0, X_raw_train.std(0))
        S_normed = (X_raw_train - X_raw_train.mean(0)) / src_std
        T_normed = (X_raw_test  - X_raw_train.mean(0)) / src_std
        domain_result = analyze_domain_shift(S_normed, T_normed)
        mmd_distance = domain_result.mmd_distance
        inflation_factor = domain_result.uncertainty_inflation
        print(f"[DAEI] MMD distance={mmd_distance:.4f}  alert={domain_result.alert_level}  "
              f"inflation={inflation_factor:.4f}×", flush=True)
    except Exception as e:
        print(f"[DAEI] domain shift analysis failed: {e}", flush=True)
        mmd_distance = 0.0
        inflation_factor = 1.0

    # Inject DAEI domain awareness into SABER evidence packages
    for ep in evidence_rf_saber_all:
        # Apply epistemic inflation if domain shift detected
        if inflation_factor > 1.0 and ep.get("epistemic_uncertainty") is not None:
            ep["epistemic_uncertainty"] = round(
                min(float(ep["epistemic_uncertainty"]) * inflation_factor, 0.5), 4
            )
        # Add domain_awareness metadata for audit reports
        ep["domain_awareness"] = {
            "uncertainty_inflation": inflation_factor,
            "mmd_distance": mmd_distance,
            "coral_applied": False,
        }

    retrieval_index = build_evidence_index(records, vehicle_id_field="car")
    policy_corpus = build_australian_corpus()
    export_timestamp = time.strftime("%Y%m%dT%H%M%S")

    from batteryclaw.runtime_config import get_audit_sample_workers
    max_workers = get_audit_sample_workers()

    llm_backend = os.environ.get("BATTERYCLAW_LLM_BACKEND", "")
    if llm_backend:
        print(f"[config] LLM backend={llm_backend}, workers={max_workers}, n={args.n}", flush=True)
    else:
        print(f"[warn] BATTERYCLAW_LLM_BACKEND not set — Path A arms will fail if LLM is required", flush=True)
        print(f"[config] workers={max_workers}, n={args.n}", flush=True)

    t_rf_path_a = time.time()
    rf_path_a_rows, rf_path_a_manifest, rf_path_a_metric_rows = run_comparison_arm(
        arm="rf_path_a",
        evidence_packages=raw_benchmark_inputs,
        export_dir=audit_root / "rf_path_a",
        timestamp=export_timestamp,
        audit_mode="path_b_no_policy",
        path_a_input_mode="raw_benchmark",
        policy_mode="disabled",
        report_kind="path_a_only",
        progress_label=f"RF PathA ({len(raw_benchmark_inputs)})",
        retrieval_index=None,
        policy_corpus=None,
        max_workers=max_workers,
    )
    rf_path_a_time = time.time() - t_rf_path_a
    print(f"  [rf_path_a] {len(rf_path_a_rows)} reports in {rf_path_a_time:.1f}s", flush=True)

    t_rf_saber_path_a = time.time()
    rf_saber_path_a_rows, rf_saber_path_a_manifest, rf_saber_path_a_metric_rows = run_comparison_arm(
        arm="rf_saber_path_a",
        evidence_packages=evidence_rf_saber_all,
        export_dir=audit_root / "rf_saber_path_a",
        timestamp=export_timestamp,
        audit_mode="path_b_full",
        path_a_input_mode="saber_evidence",
        policy_mode="AU-only routed",
        report_kind="path_a_only",
        progress_label=f"RF(SABER) PathA ({len(evidence_rf_saber_all)})",
        retrieval_index=retrieval_index,
        policy_corpus=policy_corpus,
        max_workers=max_workers,
    )
    rf_saber_path_a_time = time.time() - t_rf_saber_path_a
    print(f"  [rf_saber_path_a] {len(rf_saber_path_a_rows)} reports in {rf_saber_path_a_time:.1f}s", flush=True)

    t_rf_saber_path_b = time.time()
    rf_saber_path_b_rows, rf_saber_path_b_manifest, rf_saber_path_b_metric_rows = run_comparison_arm(
        arm="rf_saber_path_b",
        evidence_packages=evidence_rf_saber_all,
        export_dir=audit_root / "rf_saber_path_b",
        timestamp=export_timestamp,
        audit_mode="path_b_full",
        path_a_input_mode="saber_evidence",
        policy_mode="AU-only routed",
        report_kind="path_b_only",
        progress_label=f"RF(SABER) PathB ({len(evidence_rf_saber_all)})",
        retrieval_index=retrieval_index,
        policy_corpus=policy_corpus,
        max_workers=max_workers,
    )
    rf_saber_path_b_time = time.time() - t_rf_saber_path_b
    print(f"  [rf_saber_path_b] {len(rf_saber_path_b_rows)} reports in {rf_saber_path_b_time:.1f}s", flush=True)

    manifest_rows = rf_path_a_manifest + rf_saber_path_a_manifest + rf_saber_path_b_manifest
    manifest_path = audit_root / "audit_manifest.json"
    manifest_path.write_text(json.dumps(manifest_rows, indent=2, ensure_ascii=False), encoding="utf-8")
    battery_audit_metric_rows = rf_path_a_metric_rows + rf_saber_path_a_metric_rows + rf_saber_path_b_metric_rows
    audit_validation_tables = aggregate_battery_audit_metrics(battery_audit_metric_rows)
    battery_audit_metric_rows_path = summary_dir / "battery_audit_metric_rows.csv"

    source_benchmark_compare = [
        {"Model": "Random Forest", "Framework": "Standalone", "MAPE(%)": rf_metrics["MAPE_%"], "RMSE": rf_metrics["RMSE"], "Max AE": rf_metrics["Max_AE"]},
        {"Model": "Random Forest (SABER)", "Framework": "SABER", "MAPE(%)": rf_saber_metrics["MAPE_%"], "RMSE": rf_saber_metrics["RMSE"], "Max AE": rf_saber_metrics["Max_AE"]},
    ]
    model_timing = [
        {
            "Model": "Random Forest",
            "Framework": "Standalone",
            "train_time_s": round(rf_train_time, 4),
            "validation_time_s": round(rf_validation_time, 4),
        },
        {
            "Model": "Random Forest (SABER)",
            "Framework": "SABER",
            "train_time_s": round(rf_saber_train_time, 4),
            "validation_time_s": round(rf_saber_validation_time, 4),
        },
    ]
    audit_generation_timing = [
        {"Arm": "rf_path_a", "Reports": len(rf_path_a_rows), "llm_audit_time_s": round(rf_path_a_time, 4), "avg_time_per_report_s": round(rf_path_a_time / max(len(rf_path_a_rows), 1), 4)},
        {"Arm": "rf_saber_path_a", "Reports": len(rf_saber_path_a_rows), "llm_audit_time_s": round(rf_saber_path_a_time, 4), "avg_time_per_report_s": round(rf_saber_path_a_time / max(len(rf_saber_path_a_rows), 1), 4)},
        {"Arm": "rf_saber_path_b", "Reports": len(rf_saber_path_b_rows), "llm_audit_time_s": round(rf_saber_path_b_time, 4), "avg_time_per_report_s": round(rf_saber_path_b_time / max(len(rf_saber_path_b_rows), 1), 4)},
    ]
    llm_audit_comparison = [
        summarize_arm("rf_path_a", rf_path_a_rows),
        summarize_arm("rf_saber_path_a", rf_saber_path_a_rows),
        summarize_arm("rf_saber_path_b", rf_saber_path_b_rows),
    ]
    audit_report_paths = align_path_rows(rf_path_a_rows, rf_saber_path_a_rows, rf_saber_path_b_rows)

    payload = {
        "source_benchmark_compare": source_benchmark_compare,
        "model_timing": model_timing,
        "audit_generation_timing": audit_generation_timing,
        "llm_audit_comparison": llm_audit_comparison,
        "battery_audit_factuality": audit_validation_tables["battery_audit_factuality"],
        "battery_audit_grounding": audit_validation_tables["battery_audit_grounding"],
        "battery_audit_governance": audit_validation_tables["battery_audit_governance"],
        "evidence_package_consumption": audit_validation_tables["evidence_package_consumption"],
        "battery_audit_credibility": audit_validation_tables["battery_audit_credibility"],
        "battery_audit_metric_rows": battery_audit_metric_rows,
        "battery_audit_metric_rows_path": str(battery_audit_metric_rows_path),
        "audit_report_paths": audit_report_paths,
        "audit_manifest_path": str(manifest_path),
        "daei_domain_shift": {
            "mmd_distance": mmd_distance,
            "inflation_factor": inflation_factor,
            "alert_level": domain_result.alert_level if 'domain_result' in dir() else "unknown",
        },
        "timing_summary": {
            "total_time_s": round(time.time() - t_total, 4),
        },
    }
    source_json_path = raw_source_dir / "a2a_vs_standalone.json"
    source_json_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    report_spec = spec_from_file_location("build_source_rf_vs_rf_saber_llm_compare_report", REPORT_SCRIPT)
    report_module = module_from_spec(report_spec)
    assert report_spec.loader is not None
    report_spec.loader.exec_module(report_module)
    report_module.build_compare_report(
        source_json_path=source_json_path,
        report_dir=report_dir,
        summary_dir=summary_dir,
        report_title="RF vs RF(SABER) LLM Audit Comparison",
    )

    run_manifest = {
        "mode": "source-rf-vs-rf-saber-llm-compare",
        "n_samples": args.n,
        "source_json": str(source_json_path),
        "audit_manifest": str(manifest_path),
        "report_md": str(report_dir / "experiment_report.md"),
        "appendix_md": str(report_dir / "experiment_appendix_tables.md"),
    }
    (result_dir / "run_manifest.json").write_text(json.dumps(run_manifest, indent=2), encoding="utf-8")
    print(f"Results written to: {result_dir}")


if __name__ == "__main__":
    main()
