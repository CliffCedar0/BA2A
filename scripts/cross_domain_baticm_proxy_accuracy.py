"""Proxy-labelled cross-domain accuracy: Lu/Tsinghua source -> BatICM target.

BatICM does not provide the same target-side SOH label used by the Lu/Tsinghua
source split. This script therefore constructs a conservative target-domain
capacity-SOH proxy from BatICM BMS fields:

    full_capacity_proxy_ah = available_capacity_ah / (SOC / 100)

The segment proxy is the robust median full-capacity estimate within a charging
segment, normalized by a high quantile reference capacity from the sampled
target records. The resulting MAPE/RMSE/Max AE values are proxy-alignment
metrics under domain shift, not factory SOH accuracy.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
from tqdm import tqdm

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
SCRIPTS = ROOT / "scripts"
for candidate in (SRC, SCRIPTS):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

import cross_dataset_eval_baticm as baticm

from batteryclaw.prediction_skill import ThreeHeadPredictionSkill
from batteryclaw.runtime_config import (
    apply_numeric_thread_env_defaults,
    configure_torch_cpu_threads,
    get_rf_n_jobs,
    get_xgb_n_jobs,
)


SOURCE_MODELS = [
    "SVR",
    "Random Forest",
    "GPR",
    "XGBoost",
    "SVR (SABER)",
    "Random Forest (SABER)",
    "GPR (SABER)",
    "XGB (SABER)",
]


def _metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, float]:
    err = np.abs(y_pred - y_true)
    return {
        "MAPE_%": round(float(np.mean(err / np.maximum(y_true, 1e-6))) * 100.0, 4),
        "RMSE": round(float(np.sqrt(np.mean(err ** 2))), 6),
        "Max_AE": round(float(np.max(err)), 6),
        "Mean_AE": round(float(np.mean(err)), 6),
    }


def _write_csv(path: Path, rows: list[dict[str, object]], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def _estimate_segment_full_capacity_ah(seg_df: pd.DataFrame) -> float | None:
    soc = seg_df["soc"].astype(float).to_numpy()
    cap = seg_df["available_capacity"].astype(float).to_numpy()
    mask = (
        np.isfinite(soc)
        & np.isfinite(cap)
        & (soc >= 5.0)
        & (soc <= 98.0)
        & (cap > 0.0)
    )
    if int(mask.sum()) < 20:
        return None

    full_capacity = cap[mask] / np.maximum(soc[mask] / 100.0, 1e-6)
    full_capacity = full_capacity[np.isfinite(full_capacity)]
    if len(full_capacity) < 20:
        return None

    lo, hi = np.percentile(full_capacity, [5, 95])
    full_capacity = full_capacity[(full_capacity >= lo) & (full_capacity <= hi)]
    if len(full_capacity) < 10:
        return None
    return float(np.median(full_capacity))


def _load_source_records(sample_limit: int | None) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, float]:
    labels = pd.read_csv(baticm.LU_LABEL_CSV)
    label_map = dict(zip(labels["car"], labels["label"]))
    pkl_files = sorted(baticm.LU_DATA_DIR.glob("*.pkl"), key=lambda x: int(x.stem))
    if not pkl_files:
        raise FileNotFoundError(f"No Lu/Tsinghua PKL files found in {baticm.LU_DATA_DIR}")

    indices = baticm.choose_sample_indices(len(pkl_files), sample_limit, seed=42)
    mileages = []
    for idx in tqdm(indices, desc="[source] scan mileage", unit="file", dynamic_ncols=True):
        _, meta = baticm.load_lu_pkl(str(pkl_files[idx]))
        mileages.append(float(meta.get("mileage", 0.0)))
    scan_max_mileage = max(mileages) if mileages else 1.0

    rows: list[dict[str, object]] = []
    for idx in tqdm(indices, desc="[source] load features", unit="file", dynamic_ncols=True):
        arr, meta = baticm.load_lu_pkl(str(pkl_files[idx]))
        feat = baticm.extract_lu_features(arr, meta, scan_max_mileage)
        car = int(meta["car"])
        rows.append(
            {
                "car": car,
                "feat": feat,
                "mileage": float(meta.get("mileage", 0.0)),
                "imbalance": float((arr[:, 3] - arr[:, 4]).max()),
                "label": int(label_map.get(car, 0)),
                "charge_ah": float(feat[14]),
            }
        )

    by_vehicle: dict[int, list[dict[str, object]]] = {}
    for row in rows:
        by_vehicle.setdefault(int(row["car"]), []).append(row)
    vehicles = sorted(by_vehicle)
    rng = np.random.RandomState(42)
    rng.shuffle(vehicles)
    n_v = len(vehicles)
    train_vehicles = set(vehicles[: int(n_v * 0.7)])
    val_vehicles = set(vehicles[int(n_v * 0.7): int(n_v * 0.85)])

    train_rows = [row for row in rows if int(row["car"]) in train_vehicles]
    val_rows = [row for row in rows if int(row["car"]) in val_vehicles]
    train_max_mileage = max(float(row["mileage"]) for row in train_rows) if train_rows else 1.0

    for row in rows:
        row["soh"] = baticm.construct_soh_proxy(
            float(row["mileage"]),
            float(row["imbalance"]),
            int(row["label"]),
            train_max_mileage,
            charge_ah=float(row.get("charge_ah", 5.0)),
        )

    X_train = np.array([row["feat"] for row in train_rows])
    y_train = np.array([row["soh"] for row in train_rows])
    X_val = np.array([row["feat"] for row in val_rows])
    y_val = np.array([row["soh"] for row in val_rows])
    source_odometer_median_km = float(np.median(X_train[:, baticm.FEATURE_NAMES_BASE.index("odometer_end_km")]))
    return X_train, y_train, X_val, y_val, np.array(indices), source_odometer_median_km


def _train_selected_models(
    X_train: np.ndarray,
    y_train: np.ndarray,
    X_val: np.ndarray,
    y_val: np.ndarray,
    *,
    seq_epochs: int,
    seq_ens: int,
) -> tuple[dict[str, tuple[str, object, object, object]], np.ndarray]:
    from sklearn.ensemble import RandomForestRegressor
    from sklearn.gaussian_process import GaussianProcessRegressor
    from sklearn.gaussian_process.kernels import ConstantKernel, RBF, WhiteKernel
    from sklearn.preprocessing import StandardScaler
    from sklearn.svm import SVR
    from xgboost import XGBRegressor
    import torch

    apply_numeric_thread_env_defaults()
    configure_torch_cpu_threads(torch)
    try:
        torch.backends.mkldnn.enabled = False
    except Exception:
        pass

    models: dict[str, tuple[str, object, object, object]] = {}
    X_raw_train = X_train[:, :15]
    X_raw_val = X_val[:, :15]
    X_mech_train = X_train[:, 15:]
    X_mech_val = X_val[:, 15:]

    scaler_raw = StandardScaler()
    X_raw_train_scaled = scaler_raw.fit_transform(X_raw_train)

    print("[train] fitting standalone models...", flush=True)
    standalone_specs = [
        ("SVR", SVR, {"kernel": "rbf", "C": 10.0, "epsilon": 0.005}),
        (
            "Random Forest",
            RandomForestRegressor,
            {"n_estimators": 200, "max_depth": 8, "random_state": 42, "n_jobs": get_rf_n_jobs()},
        ),
        (
            "GPR",
            GaussianProcessRegressor,
            {
                "kernel": ConstantKernel(1.0) * RBF(1.0) + WhiteKernel(0.01),
                "n_restarts_optimizer": 2,
                "alpha": 1e-6,
            },
        ),
        (
            "XGBoost",
            XGBRegressor,
            {
                "n_estimators": 500,
                "max_depth": 6,
                "learning_rate": 0.03,
                "subsample": 0.8,
                "colsample_bytree": 0.8,
                "random_state": 42,
                "verbosity": 0,
                "n_jobs": get_xgb_n_jobs(),
                "tree_method": "hist",
            },
        ),
    ]
    for name, cls, kwargs in standalone_specs:
        model = cls(**kwargs)
        model.fit(X_raw_train_scaled, y_train)
        models[name] = ("standalone", model, scaler_raw, list(range(15)))
        print(f"  - {name}", flush=True)

    selector_scaler = StandardScaler()
    X_selector = selector_scaler.fit_transform(X_train)
    selector = RandomForestRegressor(
        n_estimators=300,
        max_depth=10,
        random_state=42,
        n_jobs=get_rf_n_jobs(),
    )
    selector.fit(X_selector, y_train)
    selected_mask = selector.feature_importances_ >= 0.005
    if int(selected_mask.sum()) < 3:
        selected_mask[:] = True
    selected_features = [name for name, keep in zip(baticm.ALL_FEATURES, selected_mask) if keep]
    print(f"[train] selected {len(selected_features)}/{len(selected_mask)} hybrid features", flush=True)

    print("[train] fitting EVA-Batt prediction skills...", flush=True)
    saber_specs = [
        (
            "SVR (SABER)",
            SVR,
            {"kernel": "rbf", "C": 10.0, "epsilon": 0.005},
        ),
        (
            "Random Forest (SABER)",
            RandomForestRegressor,
            {
                "n_estimators": 500,
                "max_depth": 12,
                "min_samples_leaf": 2,
                "min_samples_split": 4,
                "random_state": 42,
                "n_jobs": get_rf_n_jobs(),
            },
        ),
        (
            "GPR (SABER)",
            GaussianProcessRegressor,
            {
                "kernel": ConstantKernel(1.0) * RBF(1.0) + WhiteKernel(0.01),
                "n_restarts_optimizer": 3,
                "alpha": 1e-6,
            },
        ),
        (
            "XGB (SABER)",
            XGBRegressor,
            {
                "n_estimators": 500,
                "max_depth": 6,
                "learning_rate": 0.03,
                "subsample": 0.8,
                "colsample_bytree": 0.8,
                "random_state": 42,
                "verbosity": 0,
                "n_jobs": get_xgb_n_jobs(),
                "tree_method": "hist",
            },
        ),
    ]
    for name, cls, kwargs in saber_specs:
        skill = ThreeHeadPredictionSkill(
            backbone_cls=cls,
            backbone_params=kwargs,
            seq_epochs=seq_epochs,
            seq_n_ens=seq_ens,
        )
        skill.fit(
            X_train,
            X_raw_train,
            X_mech_train,
            y_train,
            X_val,
            X_raw_val,
            X_mech_val,
            y_val,
            selected_mask,
        )
        models[name] = ("saber_skill", skill, None, None)
        print(f"  - {name}", flush=True)

    return models, selected_mask


def _load_baticm_target(
    baticm_csv_dir: Path,
    *,
    odometer_end_km: float,
    sample_limit: int,
    per_vehicle_cap: int,
    seed: int,
) -> tuple[list[dict[str, object]], np.ndarray, np.ndarray, float, dict[str, float]]:
    csv_files = sorted(baticm_csv_dir.glob("*.csv"))
    if not csv_files:
        raise FileNotFoundError(f"No BatICM CSV files found in {baticm_csv_dir}")

    records: list[dict[str, object]] = []
    for csv_path in tqdm(csv_files, desc="[target] segment BatICM vehicles", unit="csv", dynamic_ncols=True):
        vehicle_id = csv_path.stem
        frame = baticm.load_baticm_vehicle_csv(csv_path)
        segments = baticm.extract_baticm_segments_from_frame(frame, vehicle_id=vehicle_id)
        for idx, seg_df in enumerate(segments):
            capacity_ah = _estimate_segment_full_capacity_ah(seg_df)
            if capacity_ah is None or not (20.0 <= capacity_ah <= 300.0):
                continue
            features, metadata = baticm.extract_baticm_features(
                seg_df,
                vehicle_id=vehicle_id,
                odometer_end_km=odometer_end_km,
            )
            if np.any(~np.isfinite(features)):
                continue
            records.append(
                {
                    "vehicle_id": vehicle_id,
                    "segment_id": f"{vehicle_id}_seg{idx:04d}",
                    "features": features,
                    "metadata": metadata,
                    "capacity_proxy_ah": capacity_ah,
                    "n_rows": len(seg_df),
                    "soc_start": metadata["soc_start"],
                    "soc_end": metadata["soc_end"],
                }
            )

    selected = baticm.sample_target_segments(
        records,
        sample_limit=sample_limit,
        per_vehicle_cap=per_vehicle_cap,
        seed=seed,
    )
    if len(selected) < sample_limit:
        raise RuntimeError(f"Only {len(selected)} labelled BatICM target segments available; requested {sample_limit}.")

    capacity_values = np.array([float(row["capacity_proxy_ah"]) for row in selected])
    reference_capacity = float(np.percentile(capacity_values, 95))
    if not np.isfinite(reference_capacity) or reference_capacity <= 0:
        raise RuntimeError("Invalid target reference capacity.")

    y_proxy = np.clip(capacity_values / reference_capacity, 0.5, 1.0)
    X_target = np.array([row["features"] for row in selected])
    label_summary = {
        "reference_capacity_ah_p95": round(reference_capacity, 6),
        "capacity_proxy_ah_p05": round(float(np.percentile(capacity_values, 5)), 6),
        "capacity_proxy_ah_p50": round(float(np.percentile(capacity_values, 50)), 6),
        "capacity_proxy_ah_p95": round(float(np.percentile(capacity_values, 95)), 6),
        "capacity_soh_proxy_mean": round(float(y_proxy.mean()), 6),
        "capacity_soh_proxy_std": round(float(y_proxy.std()), 6),
        "capacity_soh_proxy_min": round(float(y_proxy.min()), 6),
        "capacity_soh_proxy_max": round(float(y_proxy.max()), 6),
    }
    return selected, X_target, y_proxy, reference_capacity, label_summary


def _predict_models(models: dict[str, tuple[str, object, object, object]], X_target: np.ndarray) -> dict[str, np.ndarray]:
    predictions: dict[str, np.ndarray] = {}
    for name in SOURCE_MODELS:
        framework, model, scaler, feat_idx = models[name]
        if framework == "saber_skill":
            y_pred, _, _ = model.predict(X_target, X_target[:, :15], X_target[:, 15:])
        else:
            X_test = X_target[:, feat_idx]
            y_pred = model.predict(scaler.transform(X_test)).clip(0.5, 1.0)
        predictions[name] = np.asarray(y_pred, dtype=float)
    return predictions


def main() -> None:
    parser = argparse.ArgumentParser(description="Lu/Tsinghua -> BatICM proxy-labelled cross-domain accuracy.")
    parser.add_argument("--baticm-csv-dir", type=Path, default=ROOT / "datasets" / "baticm")
    parser.add_argument("--lu-data-dir", type=Path, default=ROOT / "datasets" / "lu" / "battery_dataset1.tar" / "battery_dataset1" / "data")
    parser.add_argument("--lu-label-csv", type=Path, default=ROOT / "datasets" / "lu" / "battery_dataset1.tar" / "battery_dataset1" / "label" / "label.csv")
    parser.add_argument("--output-dir", type=Path, default=None)
    parser.add_argument("--source-limit", type=int, default=1000)
    parser.add_argument("--target-limit", type=int, default=1000)
    parser.add_argument("--per-vehicle-cap", type=int, default=200)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--seq-epochs", type=int, default=150)
    parser.add_argument("--seq-ens", type=int, default=3)
    args = parser.parse_args()

    apply_numeric_thread_env_defaults()
    baticm.LU_DATA_DIR = args.lu_data_dir.resolve()
    baticm.LU_LABEL_CSV = args.lu_label_csv.resolve()

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_dir = (args.output_dir or ROOT / "results" / f"{timestamp}_baticm_proxy_accuracy_1000").resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    started = time.time()
    print("=" * 88, flush=True)
    print("Cross-domain proxy-labelled accuracy: Lu/Tsinghua source -> BatICM target", flush=True)
    print("=" * 88, flush=True)
    print(f"[config] source_limit={args.source_limit} target_limit={args.target_limit}", flush=True)
    print(f"[config] lu_data_dir={baticm.LU_DATA_DIR}", flush=True)
    print(f"[config] baticm_csv_dir={args.baticm_csv_dir.resolve()}", flush=True)

    X_train, y_train, X_val, y_val, source_indices, source_odometer_median_km = _load_source_records(args.source_limit)
    print(f"[source] train={len(X_train)} val={len(X_val)}", flush=True)

    models, selected_mask = _train_selected_models(
        X_train,
        y_train,
        X_val,
        y_val,
        seq_epochs=args.seq_epochs,
        seq_ens=args.seq_ens,
    )

    selected, X_target, y_proxy, reference_capacity, label_summary = _load_baticm_target(
        args.baticm_csv_dir.resolve(),
        odometer_end_km=source_odometer_median_km,
        sample_limit=args.target_limit,
        per_vehicle_cap=args.per_vehicle_cap,
        seed=args.seed,
    )
    print(f"[target] selected={len(selected)} reference_capacity_ah={reference_capacity:.4f}", flush=True)

    predictions = _predict_models(models, X_target)
    metric_rows = []
    prediction_rows = []
    for name in SOURCE_MODELS:
        met = _metrics(y_proxy, predictions[name])
        framework = "EVA-Batt" if "(SABER)" in name else "Standalone"
        model_label = name.replace(" (SABER)", "")
        metric_rows.append(
            {
                "Model": model_label,
                "Framework": framework,
                "Segments": len(y_proxy),
                "MAPE(%)": f"{met['MAPE_%']:.4f}",
                "RMSE": f"{met['RMSE']:.6f}",
                "Max AE": f"{met['Max_AE']:.6f}",
                "Mean AE": f"{met['Mean_AE']:.6f}",
            }
        )

    for i, row in enumerate(selected):
        record = {
            "segment_id": row["segment_id"],
            "vehicle_id": row["vehicle_id"],
            "capacity_proxy_ah": f"{float(row['capacity_proxy_ah']):.6f}",
            "capacity_soh_proxy": f"{float(y_proxy[i]):.6f}",
            "soc_start": f"{float(row['soc_start']):.4f}",
            "soc_end": f"{float(row['soc_end']):.4f}",
            "n_rows": int(row["n_rows"]),
        }
        for name in SOURCE_MODELS:
            record[f"pred_{name}"] = f"{float(predictions[name][i]):.6f}"
        prediction_rows.append(record)

    _write_csv(
        output_dir / "baticm_proxy_cross_domain_metrics.csv",
        metric_rows,
        ["Model", "Framework", "Segments", "MAPE(%)", "RMSE", "Max AE", "Mean AE"],
    )
    pred_fields = [
        "segment_id",
        "vehicle_id",
        "capacity_proxy_ah",
        "capacity_soh_proxy",
        "soc_start",
        "soc_end",
        "n_rows",
    ] + [f"pred_{name}" for name in SOURCE_MODELS]
    _write_csv(output_dir / "baticm_proxy_cross_domain_predictions.csv", prediction_rows, pred_fields)

    payload = {
        "experiment": "cross_domain_lu_to_baticm_proxy_accuracy",
        "timestamp": datetime.now().isoformat(),
        "source_dataset": "Lu/Tsinghua battery_dataset1",
        "target_dataset": "BatICM on-road EV charging data",
        "source_sample_limit": args.source_limit,
        "source_train_records": int(len(X_train)),
        "source_val_records": int(len(X_val)),
        "target_requested_records": args.target_limit,
        "target_records": int(len(y_proxy)),
        "target_vehicle_count": len({str(row["vehicle_id"]) for row in selected}),
        "target_label_type": "BMS available-capacity/SOC-derived capacity-SOH proxy",
        "target_label_boundary": (
            "Proxy labels are derived from BatICM BMS available_capacity and SOC fields "
            "and normalized by the sampled target-domain p95 full-capacity proxy. "
            "Metrics are proxy-alignment under domain shift, not factory SOH accuracy."
        ),
        "target_reference_capacity_ah": reference_capacity,
        "target_label_summary": label_summary,
        "selected_feature_names": [
            name for name, keep in zip(baticm.ALL_FEATURES, selected_mask.tolist()) if keep
        ],
        "metrics": metric_rows,
        "timing_seconds": round(time.time() - started, 3),
        "output_files": {
            "metrics_csv": str(output_dir / "baticm_proxy_cross_domain_metrics.csv"),
            "predictions_csv": str(output_dir / "baticm_proxy_cross_domain_predictions.csv"),
        },
    }
    (output_dir / "baticm_proxy_cross_domain_results.json").write_text(
        json.dumps(payload, indent=2, default=str),
        encoding="utf-8",
    )
    (output_dir / "README.md").write_text(
        "\n".join(
            [
                "# Lu/Tsinghua -> BatICM proxy-labelled cross-domain accuracy",
                "",
                "Target labels are BMS available-capacity/SOC-derived capacity-SOH proxies.",
                "They support a bounded proxy-alignment check, not a factory SOH accuracy claim.",
                "",
                f"- Target records: {len(y_proxy)}",
                f"- Reference capacity (target p95): {reference_capacity:.6f} Ah",
                f"- Runtime: {payload['timing_seconds']:.3f} s",
                "",
                "## Metrics",
                "",
                "| Model | Framework | Segments | MAPE(%) | RMSE | Max AE |",
                "|---|---:|---:|---:|---:|---:|",
                *[
                    f"| {r['Model']} | {r['Framework']} | {r['Segments']} | {r['MAPE(%)']} | {r['RMSE']} | {r['Max AE']} |"
                    for r in metric_rows
                ],
                "",
            ]
        ),
        encoding="utf-8",
    )

    print("\nModel                         Framework    N     MAPE(%)    RMSE      Max AE", flush=True)
    print("-" * 78, flush=True)
    for row in metric_rows:
        print(
            f"{row['Model']:<28} {row['Framework']:<10} {row['Segments']:>4}  "
            f"{row['MAPE(%)']:>8}  {row['RMSE']:>8}  {row['Max AE']:>8}",
            flush=True,
        )
    print(f"\nResults written to: {output_dir}", flush=True)


if __name__ == "__main__":
    main()
