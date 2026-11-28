#!/usr/bin/env python3
"""Focused 1000-sample source-domain ablation runner.

This runner avoids the legacy full benchmark path that also trains XGB(SABER)
and can hit a native XGBoost/Torch crash on macOS. It reuses the production
data loading, feature extraction, split, metrics and ThreeHeadPredictionSkill,
but reports only the RF-backed feature and predictor-head ablations needed for
the manuscript.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import time
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parent.parent
SOURCE_SCRIPT = ROOT / "scripts" / "a2a_vs_standalone.py"
DEFAULT_LU_ROOT = ROOT / "datasets" / "lu" / "battery_dataset1.tar" / "battery_dataset1"


def load_source_module():
    spec = spec_from_file_location("a2a_source_ablation", SOURCE_SCRIPT)
    module = module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def metric_row(name: str, metrics: dict, *, n_features: int | None = None, note: str = "") -> dict:
    row = {
        "Variant": name,
        "MAPE(%)": round(float(metrics["MAPE_%"]), 4),
        "RMSE": round(float(metrics["RMSE"]), 6),
        "Max AE": round(float(metrics["Max_AE"]), 6),
        "Note": note,
    }
    if n_features is not None:
        row["Features"] = int(n_features)
    return row


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--n", type=int, default=1000)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--lu-data-dir", type=Path, default=DEFAULT_LU_ROOT / "data")
    parser.add_argument("--lu-label-csv", type=Path, default=DEFAULT_LU_ROOT / "label" / "label.csv")
    args = parser.parse_args()

    out_dir = args.output_dir.resolve()
    summary_dir = out_dir / "summary"
    raw_dir = out_dir / "raw"
    for p in [out_dir, summary_dir, raw_dir]:
        p.mkdir(parents=True, exist_ok=True)

    os.environ["BATTERYCLAW_N_SAMPLES"] = str(args.n)
    os.environ["BATTERYCLAW_LU_DATA_DIR"] = str(args.lu_data_dir.resolve())
    os.environ["BATTERYCLAW_LU_LABEL_CSV"] = str(args.lu_label_csv.resolve())
    os.environ["SKIP_LLM"] = "1"
    os.environ["BATTERYCLAW_SKIP_SAMPLE_AUDITS"] = "1"
    os.environ["BATTERYCLAW_EXPORT_FULL_SOURCE_AUDITS"] = "0"

    a2a = load_source_module()
    from batteryclaw.prediction_skill import ThreeHeadPredictionSkill
    from sklearn.ensemble import RandomForestRegressor

    t0 = time.time()
    records, _ = a2a.load_dataset()
    train, val, test = a2a.split_records(records)

    X_raw_train = np.array([r["raw_features"] for r in train])
    X_raw_val = np.array([r["raw_features"] for r in val])
    X_raw_test = np.array([r["raw_features"] for r in test])
    X_saber_train = np.array([r["saber_features"] for r in train])
    X_saber_val = np.array([r["saber_features"] for r in val])
    X_saber_test = np.array([r["saber_features"] for r in test])
    y_train = np.array([r["soh_proxy"] for r in train])
    y_val = np.array([r["soh_proxy"] for r in val])
    y_test = np.array([r["soh_proxy"] for r in test])

    mech_names = [
        "capacity_decay_rate",
        "resistance_proxy",
        "charge_curve_slope",
        "voltage_trend_slope",
        "voltage_rolling_std",
        "ic_peak_height",
    ]
    mech_idx = [i for i, name in enumerate(a2a.FEATURE_NAMES_SABER) if name in mech_names]
    feature_names_hybrid = a2a.FEATURE_NAMES_RAW + [a2a.FEATURE_NAMES_SABER[i] for i in mech_idx]

    X_hybrid_train = np.hstack([X_raw_train, X_saber_train[:, mech_idx]])
    X_hybrid_val = np.hstack([X_raw_val, X_saber_val[:, mech_idx]])
    X_hybrid_test = np.hstack([X_raw_test, X_saber_test[:, mech_idx]])

    selector, _ = a2a.train_sklearn(
        RandomForestRegressor,
        X_hybrid_train,
        y_train,
        n_estimators=300,
        max_depth=10,
        random_state=42,
        n_jobs=a2a.get_rf_n_jobs(),
    )
    importance = selector.feature_importances_
    selected_mask = importance >= 0.005
    selected_features = [feature_names_hybrid[i] for i, keep in enumerate(selected_mask) if keep]
    dropped_features = [feature_names_hybrid[i] for i, keep in enumerate(selected_mask) if not keep]

    rf_params = {
        "n_estimators": 500,
        "max_depth": 12,
        "random_state": 42,
        "min_samples_leaf": 2,
        "min_samples_split": 4,
        "n_jobs": a2a.get_rf_n_jobs(),
    }

    def fit_predict_metrics(X_tr: np.ndarray, X_te: np.ndarray) -> dict:
        model, scaler = a2a.train_sklearn(RandomForestRegressor, X_tr, y_train, **rf_params)
        pred = a2a.predict_sklearn(model, scaler, X_te)
        return a2a.compute_metrics(y_test, pred)

    feature_configs = [
        ("Raw only", X_raw_train, X_raw_test, "15 raw charging-segment features"),
        ("Compensated only", X_saber_train[:, :15], X_saber_test[:, :15], "protocol/environment-compensated base features"),
        ("Mechanistic only", X_saber_train[:, mech_idx], X_saber_test[:, mech_idx], "six degradation/protocol-derived features"),
        ("Raw + Mechanistic", X_hybrid_train, X_hybrid_test, "raw features augmented with mechanistic features"),
        ("Compensated + Mechanistic", np.hstack([X_saber_train[:, :15], X_saber_train[:, mech_idx]]), np.hstack([X_saber_test[:, :15], X_saber_test[:, mech_idx]]), "compensated base features augmented with mechanistic features"),
        ("Selected hybrid", X_hybrid_train[:, selected_mask], X_hybrid_test[:, selected_mask], "importance-selected raw+mechanistic features"),
    ]
    feature_rows: list[dict] = []
    feature_metrics: dict[str, dict] = {}
    for name, X_tr, X_te, note in feature_configs:
        metrics = fit_predict_metrics(X_tr, X_te)
        feature_metrics[name] = metrics
        feature_rows.append(metric_row(name, metrics, n_features=X_tr.shape[1], note=note))

    mech_idx_prior = [i for i, name in enumerate(a2a.FEATURE_NAMES_SABER) if name in a2a.MECH_FEATURE_NAMES]
    X_mech_train = X_saber_train[:, mech_idx_prior]
    X_mech_val = X_saber_val[:, mech_idx_prior]
    X_mech_test = X_saber_test[:, mech_idx_prior]

    skill = ThreeHeadPredictionSkill(backbone_cls=RandomForestRegressor, backbone_params=rf_params)
    skill.fit(
        X_hybrid_train,
        X_raw_train,
        X_mech_train,
        y_train,
        X_hybrid_val,
        X_raw_val,
        X_mech_val,
        y_val,
        selected_mask,
    )
    blended_pred, ensemble_uncertainty, heads = skill.predict(X_hybrid_test, X_raw_test, X_mech_test)

    prior = np.asarray(heads["prior_pred"])
    tabular = np.asarray(heads["tabular_pred"])
    sequence = np.asarray(heads["sequence_pred"])
    blended = np.asarray(heads["blended_pred"])
    predictor_variants = [
        ("Prior only", prior, "ridge prior on six mechanistic features"),
        ("Tabular head only", tabular, "RF tabular head on selected hybrid features"),
        ("Sequence head only", sequence, "prior plus 1D-CNN residual on raw features"),
        ("Prior + Tabular", ((prior + tabular) / 2).clip(0.5, 1.0), "simple mean, no meta-learner"),
        ("Prior + Sequence", ((prior + sequence) / 2).clip(0.5, 1.0), "simple mean, no meta-learner"),
        ("Tabular + Sequence", ((tabular + sequence) / 2).clip(0.5, 1.0), "simple mean, no meta-learner"),
        ("All three ridge blend", blended, "validation-trained ridge meta-learner"),
    ]

    predictor_rows: list[dict] = []
    predictor_metrics: dict[str, dict] = {}
    for name, pred, note in predictor_variants:
        metrics = a2a.compute_metrics(y_test, pred)
        predictor_metrics[name] = metrics
        predictor_rows.append(metric_row(name, metrics, note=note))

    head_gap = np.max(
        np.abs(
            np.column_stack([prior, tabular, sequence])[:, :, None]
            - np.column_stack([prior, tabular, sequence])[:, None, :]
        ),
        axis=(1, 2),
    )

    output = {
        "run_type": "source_rf_ablation_1000",
        "sample_limit": args.n,
        "split": {
            "train_segments": len(train),
            "val_segments": len(val),
            "test_segments": len(test),
            "train_vehicles": len({r["car"] for r in train}),
            "val_vehicles": len({r["car"] for r in val}),
            "test_vehicles": len({r["car"] for r in test}),
        },
        "feature_selection": {
            "threshold": 0.005,
            "selected_count": int(selected_mask.sum()),
            "total_features": len(feature_names_hybrid),
            "selected_features": selected_features,
            "dropped_features": dropped_features,
        },
        "feature_ablation": feature_metrics,
        "predictor_head_ablation": predictor_metrics,
        "head_agreement": {
            "mean_max_head_gap": float(np.mean(head_gap)),
            "median_max_head_gap": float(np.median(head_gap)),
            "max_head_gap": float(np.max(head_gap)),
            "mean_ensemble_uncertainty": float(np.mean(ensemble_uncertainty)),
        },
        "elapsed_seconds": round(time.time() - t0, 3),
    }

    (raw_dir / "source_ablation_1000.json").write_text(json.dumps(output, indent=2), encoding="utf-8")
    write_csv(
        summary_dir / "source_feature_ablation_1000.csv",
        feature_rows,
        ["Variant", "Features", "MAPE(%)", "RMSE", "Max AE", "Note"],
    )
    write_csv(
        summary_dir / "source_predictor_head_ablation_1000.csv",
        predictor_rows,
        ["Variant", "MAPE(%)", "RMSE", "Max AE", "Note"],
    )
    print(json.dumps(output, indent=2))
    print(f"Saved: {raw_dir / 'source_ablation_1000.json'}")
    print(f"Saved: {summary_dir / 'source_feature_ablation_1000.csv'}")
    print(f"Saved: {summary_dir / 'source_predictor_head_ablation_1000.csv'}")


if __name__ == "__main__":
    main()
