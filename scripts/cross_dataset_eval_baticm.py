"""Cross-dataset evaluation: train on Lu source -> test on BatICM target CSVs.

BatICM is treated as a second external target domain for generalization analysis.
This script keeps the existing A2A core unchanged and produces:
1. Target-side transfer behavior (Spread / Unique Ratio / Collapse)
2. Source-target shift diagnostics
3. BatICM audit admissibility summary
4. BatICM conditional process credibility summary

Usage:
    python scripts/cross_dataset_eval_baticm.py /path/to/baticm_csv_dir [--output-dir DIR]
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import pickle
import random
import sys
import time
import warnings
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
from tqdm import tqdm

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from batteryclaw.pipeline import AuditRequest, run_audit_pipeline
from batteryclaw.runtime_config import (
    apply_numeric_thread_env_defaults,
    configure_torch_cpu_threads,
    get_rf_n_jobs,
    get_xgb_n_jobs,
    resolve_torch_device,
)


DEFAULT_DATA_ROOT = ROOT / "data" / "battery_dataset1.tar" / "battery_dataset1"
LU_DATA_DIR = Path(
    os.environ.get(
        "BATTERYCLAW_LU_DATA_DIR",
        str(DEFAULT_DATA_ROOT / "data"),
    )
).resolve()
LU_LABEL_CSV = Path(
    os.environ.get(
        "BATTERYCLAW_LU_LABEL_CSV",
        str(DEFAULT_DATA_ROOT / "label" / "label.csv"),
    )
).resolve()
DEFAULT_CREDIBILITY_PROFILE = (
    ROOT / "results/20260403_source1000_credibility_no_llm/credibility_profile.json"
)
apply_numeric_thread_env_defaults()

FEATURE_NAMES_BASE = [
    "duration_seconds",
    "soc_start",
    "soc_end",
    "soc_delta",
    "odometer_end_km",
    "mean_totalcurrent_a",
    "max_totalcurrent_a",
    "mean_totalvoltage_v",
    "max_totalvoltage_v",
    "mean_cell_voltage_v",
    "voltage_span_v",
    "mean_probe_temp_c",
    "temp_span_c",
    "max_cell_imbalance_v",
    "charge_capacity_ah_proxy",
]

FEATURE_NAMES_NEW = [
    "capacity_decay_rate",
    "resistance_proxy",
    "charge_curve_slope",
    "voltage_trend_slope",
    "voltage_rolling_std",
    "ic_peak_height",
]

ALL_FEATURES = FEATURE_NAMES_BASE + FEATURE_NAMES_NEW

SOURCE_ALIGNED_CROSS_MODEL_ORDER = [
    "SVR",
    "Random Forest",
    "GPR",
    "CNN",
    "RNN",
    "LSTM",
    "3-Modal ResNet (Lu SOTA)",
    "Multi-modal (Liu SOTA)",
    "XGBoost",
    "SVR (SABER)",
    "Random Forest (SABER)",
    "GB (SABER)",
    "GPR (SABER)",
    "LSTM (SABER)",
    "XGB (SABER)",
]

PRIMARY_SABER_TRANSFER_MODEL = "Random Forest (SABER)"
BATICM_REQUIRED_COLUMNS = [
    "number",
    "record_time",
    "soc",
    "pack_voltage",
    "charge_current",
    "max_cell_voltage",
    "min_cell_voltage",
    "max_temperature",
    "min_temperature",
    "available_energy",
    "available_capacity",
]

_BATICM_COLUMN_ALIASES = {
    "Unnamed: 0": "number",
    "number": "number",
    "record_time": "record_time",
    "soc": "soc",
    "pack_voltage (V)": "pack_voltage",
    "pack_voltage": "pack_voltage",
    "charge_current (A)": "charge_current",
    "charge_current": "charge_current",
    "max_cell_voltage (V)": "max_cell_voltage",
    "max_cell_voltage": "max_cell_voltage",
    "min_cell_voltage (V)": "min_cell_voltage",
    "min_cell_voltage": "min_cell_voltage",
    "max_temperature (℃)": "max_temperature",
    "max_temperature": "max_temperature",
    "min_temperature (℃)": "min_temperature",
    "min_temperature": "min_temperature",
    "available_energy (kw)": "available_energy",
    "available_energy": "available_energy",
    "available_capacity (Ah)": "available_capacity",
    "available_capacity": "available_capacity",
}


def choose_sample_indices(total_count: int, sample_limit: int | None, seed: int = 42) -> list[int]:
    if sample_limit is None or sample_limit >= total_count:
        return list(range(total_count))
    rng = random.Random(seed)
    return sorted(rng.sample(range(total_count), sample_limit))


def _parse_optional_sample_limit(raw: str | None) -> int | None:
    if raw is None:
        return None
    raw = str(raw).strip()
    if raw == "":
        return None
    value = int(raw)
    if value <= 0:
        raise ValueError("sample limit must be a positive integer when set")
    return value


# ── Ablation / env-var overrides ──────────────────────────────────────────────
BATICM_MAX_SEGMENTS = _parse_optional_sample_limit(
    os.environ.get("BATTERYCLAW_BATICM_MAX_SEGMENTS")
)
DISABLE_MMD = os.environ.get("BATTERYCLAW_DISABLE_MMD", "").strip().lower() in {
    "1", "true", "yes", "on"
}
DISABLE_OT = os.environ.get("BATTERYCLAW_DISABLE_OT", "").strip().lower() in {
    "1", "true", "yes", "on"
}
# backwards compat alias
DISABLE_CORAL = DISABLE_OT


def load_lu_pkl(filepath):
    with open(filepath, "rb") as fp:
        objs = []
        try:
            while True:
                objs.append(pickle.load(fp))
        except EOFError:
            pass
    return objs[3][0], dict(objs[3][1])


def extract_lu_features(arr, meta, max_mileage):
    soc = arr[:, 2]
    v_pack = arr[:, 0]
    v_max = arr[:, 3]
    v_min = arr[:, 4]
    i_charge = np.abs(arr[:, 1])
    t_max = arr[:, 5]
    t_min = arr[:, 6]
    record_time = arr[:, 7]
    mileage = float(meta.get("mileage", 0))

    dt = np.diff(record_time)
    dt = np.maximum(dt, 1e-6)
    charge_ah = float(i_charge[:-1].dot(dt) / 3600)

    base = [
        float(record_time[-1] - record_time[0]),
        float(soc[0]),
        float(soc[-1]),
        float(soc[-1] - soc[0]),
        mileage,
        float(i_charge.mean()),
        float(i_charge.max()),
        float(v_pack.mean() * 22),
        float(v_pack.max() * 22),
        float(v_pack.mean()),
        float(v_max.max() - v_min.min()),
        float((t_max + t_min).mean() / 2),
        float(t_max.max() - t_min.min()),
        float((v_max - v_min).max()),
        charge_ah,
    ]

    capacity_decay_rate = charge_ah / max(mileage, 1) * 1000
    imbalance = (v_max - v_min).max()
    resistance_proxy = imbalance / max(i_charge.mean(), 0.01)
    dv = np.diff(v_pack)
    dsoc = np.diff(soc)
    dsoc_safe = np.where(np.abs(dsoc) < 0.01, 0.01, dsoc)
    slopes = dv / dsoc_safe
    charge_curve_slope = float(np.median(slopes))
    n_windows = 4
    win_size = max(len(v_pack) // n_windows, 2)
    win_means = [v_pack[i * win_size:(i + 1) * win_size].mean() for i in range(n_windows)]
    if len(win_means) >= 2:
        voltage_trend_slope = float(np.polyfit(range(len(win_means)), win_means, 1)[0])
    else:
        voltage_trend_slope = 0.0
    voltage_rolling_std = float(np.std(win_means)) if win_means else 0.0
    dq = np.abs(i_charge[:-1] * dt / 3600)
    dv_nonzero = np.where(np.abs(dv) < 1e-6, 1e-6, dv)
    ic = np.abs(dq / dv_nonzero)
    ic_peak_height = float(np.percentile(ic, 95)) if len(ic) > 0 else 0.0
    new = [
        capacity_decay_rate,
        resistance_proxy,
        charge_curve_slope,
        voltage_trend_slope,
        voltage_rolling_std,
        ic_peak_height,
    ]
    return np.array(base + new)


def construct_soh_proxy(mileage, imbalance, label, max_mileage, charge_ah=5.0):
    soh = (
        1.0
        - (mileage / max_mileage) * 0.15
        - min(imbalance, 0.2) * 1.5
        - label * 0.10
        + min(charge_ah, 5) / 5 * 0.05
    )
    return max(0.5, min(1.0, soh))


def load_baticm_vehicle_csv(path: Path) -> pd.DataFrame:
    frame = pd.read_csv(path)
    frame = frame.rename(columns={col: _BATICM_COLUMN_ALIASES.get(col, col) for col in frame.columns})
    missing = [col for col in BATICM_REQUIRED_COLUMNS if col not in frame.columns]
    if missing:
        raise ValueError(f"{path.name}: missing required columns {missing}")
    frame = frame[BATICM_REQUIRED_COLUMNS].copy()
    raw_record_time = frame["record_time"].astype(str)
    parsed = pd.to_datetime(raw_record_time, format="%Y%m%d%H%M%S", errors="coerce")
    fallback_mask = parsed.isna()
    if fallback_mask.any():
        parsed.loc[fallback_mask] = pd.to_datetime(raw_record_time.loc[fallback_mask], errors="coerce")
    frame["record_time"] = parsed
    frame = frame.dropna(subset=["record_time"]).reset_index(drop=True)
    return frame.sort_values("record_time").reset_index(drop=True)


def extract_baticm_segments_from_frame(
    frame: pd.DataFrame,
    *,
    vehicle_id: str,
    gap_seconds: int = 10,
    min_rows: int = 100,
) -> list[pd.DataFrame]:
    if frame.empty:
        return []
    deltas = frame["record_time"].diff().dt.total_seconds()
    segment_ids = (deltas > gap_seconds).fillna(False).cumsum()
    segments: list[pd.DataFrame] = []
    for _, seg in frame.groupby(segment_ids):
        seg = seg.reset_index(drop=True)
        if len(seg) < min_rows:
            continue
        dif_soc = seg["soc"].diff().dropna()
        if ((dif_soc > 2.0) | (dif_soc < -0.1)).any():
            continue
        seg.attrs["vehicle_id"] = vehicle_id
        segments.append(seg)
    return segments


def sample_target_segments(
    records: list[dict[str, object]],
    *,
    sample_limit: int | None = None,
    per_vehicle_cap: int = 200,
    seed: int = 42,
) -> list[dict[str, object]]:
    grouped: dict[str, list[dict[str, object]]] = defaultdict(list)
    for record in records:
        grouped[str(record["vehicle_id"])].append(record)

    rng = random.Random(seed)
    capped: list[dict[str, object]] = []
    for vehicle_id in sorted(grouped):
        rows = list(grouped[vehicle_id])
        if len(rows) > per_vehicle_cap:
            rows = [rows[i] for i in sorted(rng.sample(range(len(rows)), per_vehicle_cap))]
        capped.extend(rows)

    if sample_limit is None or len(capped) <= sample_limit:
        return sorted(capped, key=lambda row: str(row["segment_id"]))
    chosen = sorted(rng.sample(range(len(capped)), sample_limit))
    return sorted((capped[i] for i in chosen), key=lambda row: str(row["segment_id"]))


def extract_baticm_features(
    seg_df: pd.DataFrame,
    *,
    vehicle_id: str,
    odometer_end_km: float,
) -> tuple[np.ndarray, dict[str, object]]:
    soc = seg_df["soc"].astype(float).to_numpy()
    total_v = seg_df["pack_voltage"].astype(float).to_numpy()
    total_i = np.abs(seg_df["charge_current"].astype(float).to_numpy())
    v_max = seg_df["max_cell_voltage"].astype(float).to_numpy()
    v_min = seg_df["min_cell_voltage"].astype(float).to_numpy()
    t_max = seg_df["max_temperature"].astype(float).to_numpy()
    t_min = seg_df["min_temperature"].astype(float).to_numpy()
    timestamps = pd.to_datetime(seg_df["record_time"])
    time_s = (timestamps - timestamps.iloc[0]).dt.total_seconds().astype(float).to_numpy()

    dt = np.diff(time_s)
    dt = np.maximum(dt, 1e-6)
    charge_ah = float(total_i[:-1].dot(dt) / 3600) if len(total_i) > 1 else 0.0
    n_cells = 90
    mean_cell_v = total_v / n_cells

    base = [
        float(time_s[-1] - time_s[0]),
        float(soc[0]),
        float(soc[-1]),
        float(soc[-1] - soc[0]),
        float(odometer_end_km),
        float(total_i.mean()),
        float(total_i.max()),
        float(total_v.mean()),
        float(total_v.max()),
        float(mean_cell_v.mean()),
        float(v_max.max() - v_min.min()),
        float((t_max + t_min).mean() / 2),
        float(t_max.max() - t_min.min()),
        float((v_max - v_min).max()),
        charge_ah,
    ]

    capacity_decay_rate = charge_ah / max(float(odometer_end_km), 1.0) * 1000
    imbalance = (v_max - v_min).max()
    resistance_proxy = imbalance / max(total_i.mean(), 0.01)
    dv = np.diff(mean_cell_v)
    dsoc = np.diff(soc)
    dsoc_safe = np.where(np.abs(dsoc) < 0.01, 0.01, dsoc)
    slopes = dv / dsoc_safe
    charge_curve_slope = float(np.median(slopes)) if len(slopes) else 0.0
    n_windows = 4
    win_size = max(len(mean_cell_v) // n_windows, 2)
    win_means = [mean_cell_v[i * win_size:(i + 1) * win_size].mean() for i in range(n_windows)]
    if len(win_means) >= 2:
        voltage_trend_slope = float(np.polyfit(range(len(win_means)), win_means, 1)[0])
    else:
        voltage_trend_slope = 0.0
    voltage_rolling_std = float(np.std(win_means)) if win_means else 0.0
    dq = np.abs(total_i[:-1] * dt / 3600)
    dv_cell = np.diff(mean_cell_v)
    dv_nonzero = np.where(np.abs(dv_cell) < 1e-6, 1e-6, dv_cell)
    ic = np.abs(dq / dv_nonzero) if len(dq) else np.array([])
    ic_peak_height = float(np.percentile(ic, 95)) if len(ic) > 0 else 0.0

    new = [
        capacity_decay_rate,
        resistance_proxy,
        charge_curve_slope,
        voltage_trend_slope,
        voltage_rolling_std,
        ic_peak_height,
    ]
    metadata = {
        "vehicle_id": vehicle_id,
        "mileage_km": float(odometer_end_km),
        "mileage_imputed": True,
        "soc_start": float(soc[0]),
        "soc_end": float(soc[-1]),
        "t_max": float(t_max.max()),
        "t_min": float(t_min.min()),
        "imbalance": float(imbalance),
        "n_rows": len(seg_df),
    }
    return np.array(base + new), metadata


def baticm_segment_to_liu_df(seg_df: pd.DataFrame, *, odometer_end_km: float) -> pd.DataFrame:
    timestamps = pd.to_datetime(seg_df["record_time"])
    time_s = (timestamps - timestamps.iloc[0]).dt.total_seconds().astype(float).to_numpy()
    total_v = seg_df["pack_voltage"].astype(float).to_numpy()
    total_i = np.abs(seg_df["charge_current"].astype(float).to_numpy())
    soc = seg_df["soc"].astype(float).to_numpy()
    v_max = seg_df["max_cell_voltage"].astype(float).to_numpy()
    v_min = seg_df["min_cell_voltage"].astype(float).to_numpy()
    t_max = seg_df["max_temperature"].astype(float).to_numpy()
    t_min = seg_df["min_temperature"].astype(float).to_numpy()
    mean_cell_v = total_v / 90.0

    battery_voltage = []
    probe_temperatures = []
    for idx in range(len(seg_df)):
        v_mid = float(np.clip(mean_cell_v[idx], v_min[idx], v_max[idx]))
        v_lo = float(v_min[idx])
        v_hi = float(v_max[idx])
        battery_voltage.append(
            "~".join(
                f"{value:.4f}"
                for value in (
                    v_lo,
                    v_mid - (v_hi - v_lo) * 0.15,
                    v_mid + (v_hi - v_lo) * 0.15,
                    v_hi,
                )
            )
        )
        t_lo = float(t_min[idx])
        t_hi = float(t_max[idx])
        probe_temperatures.append(
            "~".join(
                f"{value:.1f}"
                for value in (
                    t_lo,
                    t_lo + (t_hi - t_lo) * 0.33,
                    t_lo + (t_hi - t_lo) * 0.67,
                    t_hi,
                )
            )
        )

    return pd.DataFrame(
        {
            "terminaltime": time_s,
            "soc": np.round(soc, 2),
            "speed": np.zeros(len(seg_df)),
            "totalodometer": np.full(len(seg_df), float(odometer_end_km)),
            "chargestatus": np.ones(len(seg_df), dtype=int),
            "totalvoltage": np.round(total_v, 4),
            "totalcurrent": np.round(total_i, 4),
            "minvoltagebattery": np.round(v_min, 4),
            "maxvoltagebattery": np.round(v_max, 4),
            "mintemperaturevalue": np.round(t_min, 2),
            "maxtemperaturevalue": np.round(t_max, 2),
            "batteryvoltage": battery_voltage,
            "probetemperatures": probe_temperatures,
        }
    )


def _train_source_models(sample_limit: int | None = None) -> tuple[dict[str, tuple[str, object, object, object]], np.ndarray, float]:
    from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
    from sklearn.gaussian_process import GaussianProcessRegressor
    from sklearn.gaussian_process.kernels import ConstantKernel, RBF, WhiteKernel
    from sklearn.preprocessing import StandardScaler
    from sklearn.svm import SVR
    from xgboost import XGBRegressor
    import torch
    import torch.nn as nn

    from batteryclaw.prediction_skill import ThreeHeadPredictionSkill, _predict_torch_ensemble

    # On this macOS/Python 3.12/Torch stack, the full multi-model source-training
    # pass can segfault in low-level kernels unless thread fan-out is constrained.
    configure_torch_cpu_threads(torch)
    try:
        torch.backends.mkldnn.enabled = False
    except Exception:
        pass

    sample_scope = "full source dataset" if sample_limit is None else f"{sample_limit} sampled source segments"
    print(f"[source-train] loading Lu source data ({sample_scope})...", flush=True)
    labels = pd.read_csv(LU_LABEL_CSV)
    label_map = dict(zip(labels["car"], labels["label"]))
    pkl_files = sorted(LU_DATA_DIR.glob("*.pkl"), key=lambda x: int(x.stem))
    indices = choose_sample_indices(len(pkl_files), sample_limit, seed=42)

    mileages = []
    for idx in tqdm(indices, desc="[source-train] scan mileage", unit="file", dynamic_ncols=True):
        _, meta = load_lu_pkl(str(pkl_files[idx]))
        mileages.append(float(meta.get("mileage", 0)))
    max_mileage = max(mileages) if mileages else 1.0

    all_records = []
    for idx in tqdm(indices, desc="[source-train] load features", unit="file", dynamic_ncols=True):
        arr, meta = load_lu_pkl(str(pkl_files[idx]))
        feat = extract_lu_features(arr, meta, max_mileage)
        car = int(meta["car"])
        mileage = float(meta.get("mileage", 0))
        imbalance = float((arr[:, 3] - arr[:, 4]).max())
        label = label_map.get(car, 0)
        charge_ah = float(feat[14])
        all_records.append(
            {
                "car": car,
                "feat": feat,
                "mileage": mileage,
                "imbalance": imbalance,
                "label": label,
                "charge_ah": charge_ah,
            }
        )

    vehicle_segments = defaultdict(list)
    for row in all_records:
        vehicle_segments[row["car"]].append(row)
    vehicles = sorted(vehicle_segments.keys())
    rng = np.random.RandomState(42)
    rng.shuffle(vehicles)
    n_v = len(vehicles)
    train_vehicles = set(vehicles[: int(n_v * 0.7)])
    val_vehicles = set(vehicles[int(n_v * 0.7): int(n_v * 0.85)])

    train_recs = [r for r in all_records if r["car"] in train_vehicles]
    val_recs = [r for r in all_records if r["car"] in val_vehicles]
    max_mileage = max(r["mileage"] for r in train_recs) if train_recs else 1.0

    for row in all_records:
        row["soh"] = construct_soh_proxy(
            row["mileage"],
            row["imbalance"],
            row["label"],
            max_mileage,
            charge_ah=row.get("charge_ah", 5.0),
        )

    X_train = np.array([r["feat"] for r in train_recs])
    y_train = np.array([r["soh"] for r in train_recs])
    X_val = np.array([r["feat"] for r in val_recs])
    y_val = np.array([r["soh"] for r in val_recs])

    print(f"[source-train] train/val records ready: train={len(X_train)} val={len(X_val)}", flush=True)
    scaler_saber = StandardScaler()
    X_tr_saber = scaler_saber.fit_transform(X_train)
    rf_sel = RandomForestRegressor(
        n_estimators=300,
        max_depth=10,
        random_state=42,
        n_jobs=get_rf_n_jobs(),
    )
    rf_sel.fit(X_tr_saber, y_train)
    importances = rf_sel.feature_importances_
    selected_mask = importances >= 0.005

    scaler_raw = StandardScaler()
    X_tr_raw = scaler_raw.fit_transform(X_train[:, :15])

    models: dict[str, tuple[str, object, object, object]] = {}

    print("[source-train] fitting standalone sklearn models...", flush=True)
    for name, cls, kwargs in [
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
    ]:
        model = cls(**kwargs)
        model.fit(X_tr_raw, y_train)
        models[name] = ("standalone", model, scaler_raw, list(range(15)))
        print(f"  - {name} done", flush=True)

    def train_torch_ensemble(model_fn, X_tr, y_tr, *, epochs=200, n_ensemble=3, lr=1e-3):
        configure_torch_cpu_threads(torch)
        device = resolve_torch_device(torch)
        all_models = []
        for seed in range(n_ensemble):
            torch.manual_seed(seed)
            np.random.seed(seed)
            model = model_fn().to(device)
            optimizer = torch.optim.Adam(model.parameters(), lr=lr, weight_decay=1e-4)
            loss_fn = nn.MSELoss()
            X_t = torch.tensor(X_tr, dtype=torch.float32, device=device)
            y_t = torch.tensor(y_tr, dtype=torch.float32, device=device).unsqueeze(-1)
            model.train()
            for _ in range(epochs):
                optimizer.zero_grad()
                pred = model(X_t)
                loss = loss_fn(pred, y_t)
                loss.backward()
                optimizer.step()
            all_models.append(model)
        return all_models

    def predict_torch_ensemble(models_list, X_te):
        configure_torch_cpu_threads(torch)
        device = resolve_torch_device(torch)
        X_t = torch.tensor(X_te, dtype=torch.float32, device=device)
        preds = []
        for model in models_list:
            model = model.to(device)
            model.eval()
            with torch.no_grad():
                pred = model(X_t).squeeze(-1).detach().cpu().numpy()
                preds.append(pred)
        return np.mean(preds, axis=0).clip(0.5, 1.0)

    n_feat = 15

    def build_cnn():
        return nn.Sequential(
            nn.Unflatten(1, (1, n_feat)),
            nn.Conv1d(1, 32, 3, padding=1),
            nn.ReLU(),
            nn.BatchNorm1d(32),
            nn.Conv1d(32, 64, 3, padding=1),
            nn.ReLU(),
            nn.BatchNorm1d(64),
            nn.AdaptiveAvgPool1d(1),
            nn.Flatten(),
            nn.Linear(64, 32),
            nn.ReLU(),
            nn.Dropout(0.2),
            nn.Linear(32, 1),
        )

    class RNNModel(nn.Module):
        def __init__(self):
            super().__init__()
            self.rnn = nn.RNN(1, 64, batch_first=True, num_layers=2, dropout=0.1)
            self.fc = nn.Sequential(nn.Linear(64, 32), nn.ReLU(), nn.Linear(32, 1))

        def forward(self, x):
            x = x.unsqueeze(-1)
            _, h = self.rnn(x)
            return self.fc(h[-1])

    class LSTMModel(nn.Module):
        def __init__(self):
            super().__init__()
            self.lstm = nn.LSTM(1, 64, batch_first=True, num_layers=2, dropout=0.1)
            self.fc = nn.Sequential(nn.Linear(64, 32), nn.ReLU(), nn.Linear(32, 1))

        def forward(self, x):
            x = x.unsqueeze(-1)
            _, (h, _) = self.lstm(x)
            return self.fc(h[-1])

    class ResBlock(nn.Module):
        def __init__(self, dim):
            super().__init__()
            self.net = nn.Sequential(nn.Linear(dim, dim), nn.ReLU(), nn.Linear(dim, dim))
            self.act = nn.ReLU()

        def forward(self, x):
            return self.act(self.net(x) + x)

    class ResNet3M(nn.Module):
        def __init__(self):
            super().__init__()
            self.branch_a = nn.Sequential(nn.Linear(n_feat, 64), nn.ReLU(), ResBlock(64), ResBlock(64))
            self.branch_b = nn.Sequential(nn.Linear(n_feat, 32), nn.ReLU(), ResBlock(32))
            self.branch_c = nn.Sequential(nn.Linear(n_feat, 32), nn.ReLU(), ResBlock(32))
            self.fusion = nn.Sequential(nn.Linear(128, 64), nn.ReLU(), nn.Dropout(0.2), nn.Linear(64, 1))

        def forward(self, x):
            return self.fusion(torch.cat([self.branch_a(x), self.branch_b(x), self.branch_c(x)], dim=-1))

    class MultiModalModel(nn.Module):
        def __init__(self):
            super().__init__()
            self.branch_v = nn.Sequential(nn.Linear(n_feat, 64), nn.ReLU(), nn.Linear(64, 32), nn.ReLU())
            self.branch_i = nn.Sequential(nn.Linear(n_feat, 32), nn.ReLU(), nn.Linear(32, 16), nn.ReLU())
            self.branch_t = nn.Sequential(nn.Linear(n_feat, 32), nn.ReLU(), nn.Linear(32, 16), nn.ReLU())
            self.fusion = nn.Sequential(nn.Linear(64, 32), nn.ReLU(), nn.Dropout(0.2), nn.Linear(32, 1))

        def forward(self, x):
            return self.fusion(torch.cat([self.branch_v(x), self.branch_i(x), self.branch_t(x)], dim=-1))

    print("[source-train] fitting standalone deep models...", flush=True)
    for dl_name, dl_fn, dl_epochs in [
        ("CNN", build_cnn, 200),
        ("RNN", lambda: RNNModel(), 200),
        ("LSTM", lambda: LSTMModel(), 200),
        ("3-Modal ResNet (Lu SOTA)", lambda: ResNet3M(), 300),
        ("Multi-modal (Liu SOTA)", lambda: MultiModalModel(), 200),
    ]:
        ensemble = train_torch_ensemble(dl_fn, X_tr_raw, y_train, epochs=dl_epochs, n_ensemble=3)
        models[dl_name] = ("standalone_dl", ensemble, scaler_raw, list(range(15)))
        print(f"  - {dl_name} done", flush=True)

    X_raw_train = X_train[:, :15]
    X_raw_val = X_val[:, :15]
    X_mech_train = X_train[:, 15:]
    X_mech_val = X_val[:, 15:]

    def fit_standard_saber_skill(name, cls, kwargs, feature_mask):
        skill = ThreeHeadPredictionSkill(backbone_cls=cls, backbone_params=kwargs)
        skill.fit(
            X_train,
            X_raw_train,
            X_mech_train,
            y_train,
            X_val,
            X_raw_val,
            X_mech_val,
            y_val,
            feature_mask,
        )
        models[name] = ("saber_skill", skill, None, None)

    def fit_lstm_saber_skill(feature_mask):
        lstm_models = train_torch_ensemble(
            lambda: LSTMModel(),
            X_train[:, feature_mask],
            y_train,
            epochs=300,
            n_ensemble=3,
        )
        skill = ThreeHeadPredictionSkill(
            backbone_cls=RandomForestRegressor,
            backbone_params={"n_estimators": 10, "random_state": 42, "n_jobs": get_rf_n_jobs()},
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
            feature_mask,
        )

        lstm_tab_val = predict_torch_ensemble(lstm_models, X_val[:, feature_mask])
        prior_val = skill._predict_prior(X_mech_val)
        seq_res_val, _ = _predict_torch_ensemble(skill._seq_models, skill._seq_scaler, X_raw_val)
        seq_val = (prior_val + seq_res_val).clip(0.5, 1.0)
        X_blend_val = np.column_stack([prior_val, lstm_tab_val, seq_val])

        from sklearn.linear_model import Ridge
        from sklearn.preprocessing import StandardScaler as BlendScaler

        skill._blend_scaler = BlendScaler().fit(X_blend_val)
        skill._blender = Ridge(alpha=0.1)
        skill._blender.fit(skill._blend_scaler.transform(X_blend_val), y_val)

        class _LSTMTabularWrapper:
            def __init__(self, fitted_models):
                self._models = fitted_models

            def predict(self, X_scaled):
                configure_torch_cpu_threads(torch)
                device = resolve_torch_device(torch)
                X_t = torch.tensor(X_scaled, dtype=torch.float32, device=device)
                preds = []
                for model in self._models:
                    model = model.to(device)
                    model.eval()
                    with torch.no_grad():
                        pred = model(X_t).squeeze(-1).detach().cpu().numpy()
                        preds.append(pred)
                return np.mean(preds, axis=0).clip(0.5, 1.0)

        class _IdentityScaler:
            @staticmethod
            def transform(X):
                return X

        skill._tab_model = _LSTMTabularWrapper(lstm_models)
        skill._tab_scaler = _IdentityScaler()
        models["LSTM (SABER)"] = ("saber_skill", skill, None, None)

    print("[source-train] fitting SABER models...", flush=True)
    for name, cls, kwargs in [
        ("SVR (SABER)", SVR, {"kernel": "rbf", "C": 50.0, "epsilon": 0.002}),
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
            "GB (SABER)",
            GradientBoostingRegressor,
            {
                "n_estimators": 500,
                "max_depth": 4,
                "learning_rate": 0.03,
                "min_samples_leaf": 3,
                "random_state": 42,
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
    ]:
        fit_standard_saber_skill(name, cls, kwargs, selected_mask)
        print(f"  - {name} done", flush=True)

    fit_lstm_saber_skill(selected_mask)
    print("  - LSTM (SABER) done", flush=True)

    xgb_model = XGBRegressor(
        n_estimators=500,
        max_depth=6,
        learning_rate=0.03,
        subsample=0.8,
        colsample_bytree=0.8,
        random_state=42,
        verbosity=0,
        n_jobs=get_xgb_n_jobs(),
    )
    xgb_model.fit(X_tr_raw, y_train)
    models["XGBoost"] = ("standalone", xgb_model, scaler_raw, list(range(15)))
    print("  - XGBoost done", flush=True)

    fit_standard_saber_skill(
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
        },
        selected_mask,
    )
    print("  - XGB (SABER) done", flush=True)

    source_odometer_median_km = float(np.median(X_train[:, FEATURE_NAMES_BASE.index("odometer_end_km")]))
    print("[source-train] complete", flush=True)
    return models, X_train, y_train, X_val, y_val, selected_mask, source_odometer_median_km


def _predict_transfer(models, X_target: np.ndarray) -> tuple[dict[str, dict[str, object]], dict[str, list[float]]]:
    results: dict[str, dict[str, object]] = {}
    predictions: dict[str, list[float]] = {}

    def predict_torch_ensemble(models_list, X_te):
        import torch

        configure_torch_cpu_threads(torch)
        device = resolve_torch_device(torch)
        X_t = torch.tensor(X_te, dtype=torch.float32, device=device)
        preds = []
        for model in models_list:
            model = model.to(device)
            model.eval()
            with torch.no_grad():
                pred = model(X_t).squeeze(-1).detach().cpu().numpy()
                preds.append(pred)
        return np.mean(preds, axis=0).clip(0.5, 1.0)

    for name, (framework, model, scaler, feat_idx) in models.items():
        if framework == "saber_skill":
            X_target_raw = X_target[:, :15]
            X_target_mech = X_target[:, 15:]
            y_pred, _, _ = model.predict(X_target, X_target_raw, X_target_mech)
        elif framework == "standalone_dl":
            X_test = X_target[:, feat_idx]
            X_test_scaled = scaler.transform(X_test)
            y_pred = predict_torch_ensemble(model, X_test_scaled)
        else:
            X_test = X_target[:, feat_idx]
            X_test_scaled = scaler.transform(X_test)
            y_pred = model.predict(X_test_scaled).clip(0.5, 1.0)

        predictions[name] = y_pred.tolist()
        soh_spread = float(y_pred.max() - y_pred.min())
        soh_std = float(y_pred.std())
        unique_ratio = len(np.unique(np.round(y_pred, 4))) / max(len(y_pred), 1)
        collapse_flag = (soh_std < 0.005 and soh_spread < 0.01) or unique_ratio < 0.05

        results[name] = {
            "framework": framework,
            "n_segments": len(y_pred),
            "soh_mean": round(float(y_pred.mean()), 4),
            "soh_std": round(soh_std, 4),
            "soh_min": round(float(y_pred.min()), 4),
            "soh_max": round(float(y_pred.max()), 4),
            "soh_q25": round(float(np.percentile(y_pred, 25)), 4),
            "soh_q50": round(float(np.percentile(y_pred, 50)), 4),
            "soh_q75": round(float(np.percentile(y_pred, 75)), 4),
            "prediction_spread": round(soh_spread, 4),
            "collapse_flag": collapse_flag,
            "unique_prediction_ratio": round(unique_ratio, 4),
        }

    return results, predictions


def _shift_report(X_source: np.ndarray, X_target: np.ndarray) -> dict[str, dict[str, float]]:
    source_means = X_source.mean(axis=0)
    source_stds = X_source.std(axis=0)
    source_stds = np.where(source_stds < 1e-9, 1.0, source_stds)
    target_means = X_target.mean(axis=0)
    z_shifts = np.abs((target_means - source_means) / source_stds)
    report = {}
    for idx, name in enumerate(ALL_FEATURES):
        report[name] = {
            "z_score": round(float(z_shifts[idx]), 2),
            "source_mean": round(float(source_means[idx]), 4),
            "target_mean": round(float(target_means[idx]), 4),
        }
    return report


def _extract_process_payload(evidence: dict[str, object]) -> tuple[dict[str, object], dict[str, object]]:
    chain = dict(evidence.get("agent_chain", {}) or {})
    audit_agent = dict(chain.get("audit_agent", {}) or {})
    effective = dict(audit_agent.get("effective_evidence_package", {}) or {})
    admissibility = dict(effective.get("audit_admissibility", {}) or audit_agent.get("audit_admissibility", {}) or {})
    process = dict(effective.get("process_credibility", {}) or {})
    return admissibility, process


def summarize_audit_admissibility(rows: list[dict[str, object]], *, samples: int, errors: int, elapsed_seconds: float) -> dict[str, object]:
    status_counts = Counter(str(row.get("audit_admissibility_status", "block")) for row in rows)
    bottlenecks = Counter(str(row.get("bottleneck_stage") or "triage") for row in rows)
    block_reasons = Counter()
    for row in rows:
        if row.get("audit_admissibility_status") == "block":
            for reason in row.get("audit_admissibility_reasons", []):
                block_reasons[str(reason)] += 1
    dominant_stage, dominant_count = (None, 0)
    if bottlenecks:
        dominant_stage, dominant_count = bottlenecks.most_common(1)[0]
    return {
        "samples": samples,
        "completed": len(rows),
        "errors": errors,
        "pass": status_counts.get("pass", 0),
        "restricted": status_counts.get("restricted", 0),
        "block": status_counts.get("block", 0),
        "dominant_bottleneck_stage": dominant_stage,
        "dominant_bottleneck_count": dominant_count,
        "top_block_reasons": [
            {"reason": reason, "count": count}
            for reason, count in block_reasons.most_common(3)
        ],
        "elapsed_seconds": round(elapsed_seconds, 3),
    }


def summarize_conditional_process_credibility(rows: list[dict[str, object]], *, elapsed_seconds: float) -> dict[str, object]:
    evaluable = [row for row in rows if row.get("evaluable")]
    if not evaluable:
        return {
            "evaluable_samples": 0,
            "overall_level_counts": {},
            "mean_overall_credibility": None,
            "mean_perception_credibility": None,
            "mean_computation_credibility": None,
            "mean_audit_credibility": None,
            "dominant_bottleneck_stage": None,
            "top_reasons": [],
            "elapsed_seconds": round(elapsed_seconds, 3),
        }
    level_counts = Counter(str(row.get("overall_level")) for row in evaluable)
    bottlenecks = Counter(str(row.get("bottleneck_stage")) for row in evaluable if row.get("bottleneck_stage"))
    reason_counts = Counter()
    for row in evaluable:
        for reason in row.get("top_reasons", []):
            reason_counts[str(reason)] += 1
    dominant_stage = bottlenecks.most_common(1)[0][0] if bottlenecks else None
    return {
        "evaluable_samples": len(evaluable),
        "overall_level_counts": dict(level_counts),
        "mean_overall_credibility": round(float(np.mean([row["overall_score"] for row in evaluable])), 4),
        "mean_perception_credibility": round(float(np.mean([row["perception_score"] for row in evaluable])), 4),
        "mean_computation_credibility": round(float(np.mean([row["computation_score"] for row in evaluable])), 4),
        "mean_audit_credibility": round(float(np.mean([row["audit_score"] for row in evaluable])), 4),
        "dominant_bottleneck_stage": dominant_stage,
        "top_reasons": [
            {"reason": reason, "count": count}
            for reason, count in reason_counts.most_common(3)
        ],
        "elapsed_seconds": round(elapsed_seconds, 3),
    }


def _write_csv(path: Path, rows: list[dict[str, object]], fieldnames: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def run_baticm_audit_batch(
    selected_segments: list[dict[str, object]],
    *,
    output_dir: Path,
    credibility_profile_path: Path | None,
    mmd_distance: float = 0.0,
    coral_applied: bool = False,
    domain_shift_factor: float = 1.0,
) -> tuple[dict[str, object], dict[str, object]]:
    from concurrent.futures import ThreadPoolExecutor, as_completed
    from batteryclaw.runtime_config import get_audit_sample_workers

    input_dir = output_dir / "input_csv_segments"
    batch_dir = output_dir / "batch_run"
    summary_dir = output_dir / "summary"
    input_dir.mkdir(parents=True, exist_ok=True)
    batch_dir.mkdir(parents=True, exist_ok=True)
    summary_dir.mkdir(parents=True, exist_ok=True)

    n_total = len(selected_segments)
    started = time.time()

    def _run_one(pos_record: tuple[int, dict[str, object]]) -> tuple[int, dict | None]:
        pos, record = pos_record
        segment_id = str(record["segment_id"])
        liu_df = baticm_segment_to_liu_df(
            record["segment_df"],
            odometer_end_km=float(record["odometer_end_km"]),
        )
        csv_path = input_dir / f"{segment_id}.csv"
        liu_df.to_csv(csv_path, index=True, index_label="index")
        try:
            result = run_audit_pipeline(
                AuditRequest(
                    dataset_root=input_dir,
                    vehicle_file=csv_path,
                    task_type="audit",
                    report_mode="audit",
                    model_checkpoint=None,
                    ocv_table_path=None,
                    language="en",
                    output_dir=batch_dir / segment_id,
                    strict=True,
                    credibility_profile_path=credibility_profile_path,
                    mmd_distance=mmd_distance,
                    coral_applied=coral_applied,
                    domain_shift_factor=domain_shift_factor,
                )
            )
            admissibility, process = _extract_process_payload(result.evidence)
            summary = dict(process.get("summary", {}) or {})
            perception = dict(process.get("perception", {}) or {})
            computation = dict(process.get("computation", {}) or {})
            audit = dict(process.get("audit", {}) or {})
            return pos, {
                "vehicle_id": segment_id,
                "audit_admissibility_status": str(admissibility.get("status", "block")),
                "audit_admissibility_reasons": list(admissibility.get("reasons", []) or []),
                "evaluable": bool(summary.get("evaluable")),
                "overall_score": summary.get("overall_score"),
                "overall_level": summary.get("overall_level"),
                "bottleneck_stage": summary.get("bottleneck_stage"),
                "top_reasons": list(summary.get("top_reasons", []) or []),
                "perception_score": perception.get("score"),
                "computation_score": computation.get("score"),
                "audit_score": audit.get("score"),
            }
        except Exception:
            return pos, None

    max_workers = get_audit_sample_workers()
    print(f"[audit-batch] running {n_total} segments with {max_workers} workers...", flush=True)

    ordered: dict[int, dict | None] = {}
    errors = 0
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = {
            pool.submit(_run_one, (i, rec)): i
            for i, rec in enumerate(selected_segments)
        }
        with tqdm(total=n_total, desc="[audit-batch]", unit="seg", dynamic_ncols=True) as pbar:
            for future in as_completed(futures):
                pos, row = future.result()
                ordered[pos] = row
                if row is None:
                    errors += 1
                pbar.update(1)
                pbar.set_postfix(errors=errors)

    rows = [ordered[i] for i in range(n_total) if ordered.get(i) is not None]

    elapsed_seconds = time.time() - started
    admissibility_summary = summarize_audit_admissibility(
        rows,
        samples=len(selected_segments),
        errors=errors,
        elapsed_seconds=elapsed_seconds,
    )
    conditional_summary = summarize_conditional_process_credibility(
        rows,
        elapsed_seconds=elapsed_seconds,
    )

    (summary_dir / "baticm_audit_admissibility_summary.json").write_text(
        json.dumps(admissibility_summary, indent=2),
        encoding="utf-8",
    )
    (summary_dir / "baticm_conditional_process_credibility_summary.json").write_text(
        json.dumps(conditional_summary, indent=2),
        encoding="utf-8",
    )
    _write_csv(
        summary_dir / "baticm_audit_admissibility_rows.csv",
        [
            {
                "vehicle_id": row["vehicle_id"],
                "audit_admissibility_status": row["audit_admissibility_status"],
                "audit_admissibility_reasons": "; ".join(row["audit_admissibility_reasons"]),
                "evaluable": row["evaluable"],
                "overall_level": row["overall_level"],
                "bottleneck_stage": row["bottleneck_stage"],
            }
            for row in rows
        ],
        [
            "vehicle_id",
            "audit_admissibility_status",
            "audit_admissibility_reasons",
            "evaluable",
            "overall_level",
            "bottleneck_stage",
        ],
    )
    return admissibility_summary, conditional_summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Cross-dataset transfer: Lu source -> BatICM target")
    parser.add_argument("--baticm-csv-dir", type=Path, required=True, help="Directory containing extracted BatICM vehicle CSV files.")
    parser.add_argument("--lu-data-dir", type=Path)
    parser.add_argument("--lu-label-csv", type=Path)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=ROOT / "results/cross_dataset_baticm",
    )
    parser.add_argument("--max-segments", type=int)
    parser.add_argument("--per-vehicle-cap", type=int, default=200)
    parser.add_argument("--credibility-profile-path", type=Path, default=DEFAULT_CREDIBILITY_PROFILE)
    args = parser.parse_args()

    # env-var fallback for segment cap
    if args.max_segments is None:
        args.max_segments = BATICM_MAX_SEGMENTS

    global LU_DATA_DIR, LU_LABEL_CSV
    if args.lu_data_dir is not None:
        LU_DATA_DIR = args.lu_data_dir.resolve()
    if args.lu_label_csv is not None:
        LU_LABEL_CSV = args.lu_label_csv.resolve()

    if not args.baticm_csv_dir.exists():
        raise SystemExit(f"BatICM CSV directory not found: {args.baticm_csv_dir}")

    output_dir = args.output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    t_total = time.time()
    print("=" * 90, flush=True)
    print("Cross-Dataset Evaluation: Train on Lu -> Test on BatICM", flush=True)
    print("=" * 90, flush=True)
    source_sample_limit = _parse_optional_sample_limit(os.environ.get("BATTERYCLAW_N_SAMPLES"))
    models, X_source, y_source, X_val, y_val, selected_mask, source_odometer_median_km = _train_source_models(sample_limit=source_sample_limit)

    csv_files = sorted(args.baticm_csv_dir.glob("*.csv"))
    if not csv_files:
        raise SystemExit(f"No CSV files found in {args.baticm_csv_dir}")
    print(f"[target] discovered {len(csv_files)} BatICM vehicle CSV files", flush=True)

    segment_records: list[dict[str, object]] = []
    for csv_path in csv_files:
        vehicle_id = csv_path.stem
        frame = load_baticm_vehicle_csv(csv_path)
        segments = extract_baticm_segments_from_frame(frame, vehicle_id=vehicle_id)
        print(f"[target] {vehicle_id}: {len(segments)} eligible charging segments", flush=True)
        for idx, seg_df in enumerate(segments):
            features, metadata = extract_baticm_features(
                seg_df,
                vehicle_id=vehicle_id,
                odometer_end_km=source_odometer_median_km,
            )
            if np.any(np.isnan(features)) or np.any(np.isinf(features)):
                continue
            segment_records.append(
                {
                    "vehicle_id": vehicle_id,
                    "segment_id": f"{vehicle_id}_seg{idx:04d}",
                    "segment_df": seg_df,
                    "features": features,
                    "metadata": metadata,
                    "odometer_end_km": source_odometer_median_km,
                }
            )

    selected_segments = sample_target_segments(
        segment_records,
        sample_limit=args.max_segments,
        per_vehicle_cap=args.per_vehicle_cap,
        seed=42,
    )
    if not selected_segments:
        raise SystemExit("No eligible BatICM charging segments found after filtering.")
    print(
        f"[target] selected {len(selected_segments)} segments across "
        f"{len({row['vehicle_id'] for row in selected_segments})} vehicles",
        flush=True,
    )

    X_target = np.array([row["features"] for row in selected_segments])
    target_metas = [row["metadata"] | {"segment_id": row["segment_id"]} for row in selected_segments]

    transfer_started = time.time()
    print("[transfer] predicting target-side SOH distributions...", flush=True)
    results, predictions = _predict_transfer(models, X_target)
    shift_report = _shift_report(X_source, X_target)
    transfer_elapsed = time.time() - transfer_started
    print("[transfer] complete", flush=True)

    # ── Layer 3 C1: MMD domain shift analysis ──
    mmd_dict = {}
    domain_shift_result = None
    if not DISABLE_MMD:
        print("[mmd] computing population-level MMD (Layer 3 C1)...", flush=True)
        try:
            from batteryclaw.generalization import analyze_domain_shift
            src_mean = X_source.mean(axis=0)
            src_std  = np.where(X_source.std(axis=0) < 1e-9, 1.0, X_source.std(axis=0))
            S_std = (X_source - src_mean) / src_std
            T_std = (X_target - src_mean) / src_std
            domain_shift_result = analyze_domain_shift(S_std, T_std)
            mmd_dict = domain_shift_result.to_dict()
            mmd_dict["feature_names"] = list(ALL_FEATURES)
            print(f"  MMD distance: {domain_shift_result.mmd_distance:.4f}  "
                  f"(alert: {domain_shift_result.alert_level})", flush=True)
            print(f"  Epistemic inflation: {domain_shift_result.uncertainty_inflation:.4f}×", flush=True)
        except Exception as _e:
            print(f"  WARNING: MMD failed ({_e})", flush=True)
    else:
        print("[mmd] skipped (BATTERYCLAW_DISABLE_MMD=1)", flush=True)

    # ── Layer 3 C2: Optimal Transport alignment ──
    coral_report = {}
    coral_results = {}
    coral_predictions = {}
    X_target_coral = None
    if not DISABLE_OT:
        print("[ot] applying Optimal Transport domain alignment (Layer 3 C2 — DAEI)...", flush=True)
        try:
            from batteryclaw.generalization import ot_align, ot_mmd_improvement
            X_src_sel = X_source[:, selected_mask]
            X_tgt_sel = X_target[:, selected_mask]
            sel_mean = X_src_sel.mean(axis=0)
            sel_std  = np.where(X_src_sel.std(axis=0) < 1e-9, 1.0, X_src_sel.std(axis=0))
            S_sel_std = (X_src_sel - sel_mean) / sel_std
            T_sel_std = (X_tgt_sel - sel_mean) / sel_std
            T_ot_std = ot_align(S_sel_std, T_sel_std)
            coral_report = ot_mmd_improvement(S_sel_std, T_sel_std, T_ot_std)
            X_target_coral = X_target.copy()
            X_target_coral[:, selected_mask] = T_ot_std * sel_std + sel_mean
            coral_results_raw, coral_predictions = _predict_transfer(models, X_target_coral)
            # Keep only SABER models in ot_results for table clarity
            coral_results = {k: v for k, v in coral_results_raw.items() if "(SABER)" in k}
            print(f"  MMD {coral_report['mmd_before']:.4f}({coral_report['alert_before']})"
                  f" → {coral_report['mmd_after']:.4f}({coral_report['alert_after']})"
                  f"  [{coral_report['reduction_pct']:.1f}% reduction]", flush=True)
        except Exception as _e:
            print(f"  WARNING: OT alignment failed ({_e})", flush=True)
    else:
        print("[ot] skipped (BATTERYCLAW_DISABLE_OT=1)", flush=True)

    # ── Prediction calibration (temperature scaling on source validation) ──
    print("[calibration] fitting prediction interval calibration on source val set...", flush=True)
    cal_results = {}
    cal_kfold = {}
    BASE_SIGMA = 0.015
    TARGET_COV  = 0.90
    try:
        X_val_raw  = X_val[:, :15]
        X_val_mech = X_val[:, 15:]
        for name, (framework, model, scaler, feat_idx) in models.items():
            if framework != "saber_skill":
                continue
            try:
                y_val_pred, _, _ = model.predict(X_val, X_val_raw, X_val_mech)
            except Exception:
                continue
            residuals = np.abs(y_val_pred - y_val)
            q_target = float(np.quantile(residuals, TARGET_COV))
            cal_factor = max(q_target / BASE_SIGMA, 0.5)
            cov_orig = float(np.mean(residuals <= BASE_SIGMA))
            cov_cal  = float(np.mean(residuals <= BASE_SIGMA * cal_factor))
            cal_results[name] = {
                "val_mae":             round(float(residuals.mean()), 4),
                "calibration_factor":  round(cal_factor, 4),
                "original_sigma":      BASE_SIGMA,
                "calibrated_sigma":    round(BASE_SIGMA * cal_factor, 4),
                "coverage_original":   round(cov_orig, 4),
                "coverage_calibrated": round(cov_cal, 4),
                "target_coverage":     TARGET_COV,
            }
        print(f"  Calibrated {len(cal_results)} SABER models", flush=True)
    except Exception as _e:
        print(f"  WARNING: Calibration failed ({_e})", flush=True)

    # ── Calibration ground-truth validation: 5-fold CV on combined source data ──
    # Uses the already-trained model (inference only, no retraining per fold).
    # Each fold yields an independent calibration factor; mean±std shows stability.
    print("[calibration-kfold] 5-fold CV calibration stability (source train+val)...", flush=True)
    try:
        from sklearn.model_selection import KFold
        K = 5
        X_src_all = np.vstack([X_source, X_val])
        y_src_all = np.concatenate([y_source, y_val])
        kf = KFold(n_splits=K, shuffle=True, random_state=42)
        for name, (framework, model, scaler, feat_idx) in models.items():
            if framework != "saber_skill":
                continue
            fold_factors: list[float] = []
            fold_covs_base: list[float] = []
            fold_covs_cal: list[float] = []
            for _, test_idx in kf.split(X_src_all):
                X_fold = X_src_all[test_idx]
                y_fold = y_src_all[test_idx]
                try:
                    y_fold_pred, _, _ = model.predict(
                        X_fold, X_fold[:, :15], X_fold[:, 15:]
                    )
                except Exception:
                    break
                res = np.abs(y_fold_pred - y_fold)
                q = float(np.quantile(res, TARGET_COV))
                f = max(q / BASE_SIGMA, 0.5)
                fold_factors.append(round(f, 4))
                fold_covs_base.append(round(float(np.mean(res <= BASE_SIGMA)), 4))
                fold_covs_cal.append(round(float(np.mean(res <= BASE_SIGMA * f)), 4))
            if len(fold_factors) == K:
                cal_kfold[name] = {
                    "k": K,
                    "fold_factors":      fold_factors,
                    "factor_mean":       round(float(np.mean(fold_factors)), 4),
                    "factor_std":        round(float(np.std(fold_factors)), 4),
                    "coverage_base_mean":  round(float(np.mean(fold_covs_base)), 4),
                    "coverage_cal_mean":   round(float(np.mean(fold_covs_cal)), 4),
                }
        if cal_kfold:
            print(f"  k-fold complete for {len(cal_kfold)} models", flush=True)
    except Exception as _e:
        print(f"  WARNING: k-fold calibration validation failed ({_e})", flush=True)

    # ── Resolve final MMD/CORAL params for audit pipeline ──
    # If CORAL was applied, use post-CORAL MMD; otherwise use original MMD.
    audit_mmd_distance = 0.0
    audit_domain_shift_factor = 1.0
    audit_coral_applied = False
    if coral_report and not DISABLE_OT:
        audit_mmd_distance = float(coral_report.get("mmd_after", 0.0))
        audit_coral_applied = True
        try:
            from batteryclaw.generalization import inflation_factor_from_mmd
            audit_domain_shift_factor = inflation_factor_from_mmd(audit_mmd_distance)
        except Exception:
            pass
    elif domain_shift_result is not None and not DISABLE_MMD:
        audit_mmd_distance = float(domain_shift_result.mmd_distance)
        audit_domain_shift_factor = float(domain_shift_result.uncertainty_inflation)

    print("[audit-batch] running no-LLM A2A audit on BatICM target segments...", flush=True)
    admissibility_summary, conditional_summary = run_baticm_audit_batch(
        selected_segments,
        output_dir=output_dir,
        credibility_profile_path=args.credibility_profile_path,
        mmd_distance=audit_mmd_distance,
        coral_applied=audit_coral_applied,
        domain_shift_factor=audit_domain_shift_factor,
    )
    print("[audit-batch] complete", flush=True)

    # ── TABLE 4: CORAL comparison ──
    if coral_results:
        print("\n" + "=" * 90, flush=True)
        print("TABLE 4: CORAL Alignment — Before vs After (SABER models, BatICM target)", flush=True)
        print("=" * 90, flush=True)
        print(f"{'Model':<26} {'──── Before ────':^34} {'──── After (CORAL) ────':^34}", flush=True)
        print(f"{'':26} {'Mean':>8} {'Std':>8} {'Spread':>8} {'Collapse':>8}  "
              f"{'Mean':>8} {'Std':>8} {'Spread':>8} {'Collapse':>8}", flush=True)
        print("-" * 90, flush=True)
        for name in coral_results:
            orig  = results.get(name, {})
            coral = coral_results[name]
            print(f"  {name:<24} "
                  f"{orig.get('soh_mean',0):>8.4f} {orig.get('soh_std',0):>8.4f} "
                  f"{orig.get('prediction_spread',0):>8.4f} "
                  f"{'YES' if orig.get('collapse_flag') else 'no':>8}  "
                  f"{coral['soh_mean']:>8.4f} {coral['soh_std']:>8.4f} "
                  f"{coral['prediction_spread']:>8.4f} "
                  f"{'YES' if coral['collapse_flag'] else 'no':>8}", flush=True)
        if coral_report:
            print(f"\n  MMD: {coral_report['mmd_before']:.4f}({coral_report['alert_before']})"
                  f" → {coral_report['mmd_after']:.4f}({coral_report['alert_after']})"
                  f"  [{coral_report['reduction_pct']:.1f}% reduction]", flush=True)

    # ── TABLE 5: Calibration ──
    if cal_results:
        print("\n" + "=" * 90, flush=True)
        print("TABLE 5: Prediction Interval Calibration (source val, 90% coverage target)", flush=True)
        print("=" * 90, flush=True)
        print(f"{'Model':<26} {'Val MAE':>9} {'Base σ':>9} {'Cal σ':>9} {'Cal Factor':>11} "
              f"{'Cov(base)':>10} {'Cov(cal)':>9}", flush=True)
        print("-" * 90, flush=True)
        for name, c in cal_results.items():
            print(f"  {name:<24} {c['val_mae']:>9.4f} {c['original_sigma']:>9.4f} "
                  f"{c['calibrated_sigma']:>9.4f} {c['calibration_factor']:>11.4f} "
                  f"{c['coverage_original']:>10.1%} {c['coverage_calibrated']:>9.1%}", flush=True)

    # ── TABLE 6: Calibration k-fold CV stability ──
    if cal_kfold:
        print("\n" + "=" * 90, flush=True)
        print("TABLE 6: Calibration Factor Stability — 5-fold CV on Source Train+Val", flush=True)
        print("=" * 90, flush=True)
        print(f"{'Model':<26} {'Factor Mean':>12} {'Factor Std':>11} "
              f"{'Cov(base)':>10} {'Cov(cal)':>9} {'Fold Factors'}", flush=True)
        print("-" * 90, flush=True)
        for name, kf in cal_kfold.items():
            folds_str = "[" + ", ".join(f"{f:.3f}" for f in kf["fold_factors"]) + "]"
            print(f"  {name:<24} {kf['factor_mean']:>12.4f} {kf['factor_std']:>11.4f} "
                  f"{kf['coverage_base_mean']:>10.1%} {kf['coverage_cal_mean']:>9.1%} "
                  f"{folds_str}", flush=True)

    # ── Ablation flags summary ──
    if DISABLE_MMD or DISABLE_OT:
        print("\n[ablation] flags active:", flush=True)
        if DISABLE_MMD:
            print("  BATTERYCLAW_DISABLE_MMD=1  (MMD domain shift skipped)", flush=True)
        if DISABLE_OT:
            print("  BATTERYCLAW_DISABLE_OT=1  (OT alignment skipped)", flush=True)

    payload = {
        "experiment": "cross_dataset_lu_to_baticm",
        "train_dataset": f"Lu et al. (battery_dataset1, {len(X_source)} source segments)",
        "test_dataset": "BatICM extracted vehicle CSVs (external target, no labels)",
        "target_vehicle_count": len({row["vehicle_id"] for row in selected_segments}),
        "test_segments": len(selected_segments),
        "target_max_segments": args.max_segments,
        "timestamp": datetime.now().isoformat(),
        "results": results,
        "predictions": predictions,
        "target_segment_metadata": target_metas,
        "source_target_shift": shift_report,
        "ablation_flags": {"disable_mmd": DISABLE_MMD, "disable_ot": DISABLE_OT},
        "mmd_domain_shift": mmd_dict if mmd_dict else None,
        "coral_alignment": coral_report if coral_report else None,
        "coral_results": coral_results if coral_results else None,
        "calibration": cal_results if cal_results else None,
        "calibration_kfold": cal_kfold if cal_kfold else None,
        "comparison_policy": {
            "target_has_ground_truth": False,
            "allow_accuracy_claim": False,
            "result_type": "transfer_behavior",
        },
        "timing_summary": {
            "transfer_time_s": round(transfer_elapsed, 3),
            "audit_time_s": admissibility_summary["elapsed_seconds"],
            "total_time_s": round(time.time() - t_total, 3),
        },
    }
    (output_dir / "baticm_cross_dataset_results.json").write_text(
        json.dumps(payload, indent=2, default=str),
        encoding="utf-8",
    )
    (output_dir / "baticm_timing_summary.json").write_text(
        json.dumps(payload["timing_summary"], indent=2),
        encoding="utf-8",
    )

    print(f"Selected BatICM target segments: {len(selected_segments)}")
    print(f"Transfer results: {output_dir / 'baticm_cross_dataset_results.json'}")
    print(f"Admissibility summary: {output_dir / 'summary' / 'baticm_audit_admissibility_summary.json'}")
    print(
        "Conditional process credibility summary: "
        f"{output_dir / 'summary' / 'baticm_conditional_process_credibility_summary.json'}"
    )


if __name__ == "__main__":
    main()
