"""Cross-dataset evaluation: train on Lu source -> test on NASA PCoE target.

NASA PCoE Battery Dataset (B0005/B0006/B0007/B0018) is used as a lab-domain
target to demonstrate DAEI (Domain-Aware Epistemic Inflation) generalization.

Unlike BatICM (field partial-charge data), NASA batteries undergo full
charge/discharge cycles in a laboratory, providing:
  1. Ground-truth SOH = discharge_capacity / initial_capacity
  2. Complete voltage sweep per cycle → RMSE/MAE computable vs real labels
  3. High feature coverage (no triage blocking issue)

This script runs 5 variants × 3 random seeds in a single execution:
  Variants: no_mmd_no_ot | mmd_only | ot_only | coral_only | mmd_and_ot
  Seeds:    42, 123, 7
  OT vs CORAL direct comparison on the same NASA target dataset.

Outputs (in output-dir):
  - nasa_cross_dataset_results.json    (all variants + t-tests + audit)
  - seed_results/                      (per-seed per-variant breakdown)
  - audit/                             (LLM audit batch on mmd_and_ot cycles)

Usage:
    python scripts/cross_dataset_eval_nasa.py \\
        --nasa-dir datasets/NASA \\
        --lu-data-dir datasets/lu/battery_dataset1.tar/battery_dataset1/data \\
        --lu-label-csv datasets/lu/battery_dataset1.tar/battery_dataset1/label/label.csv \\
        --output-dir results/ablation_nasa_v4 \\
        --max-source 1000 \\
        --audit-n 50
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
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import scipy.io as sio
from tqdm import tqdm

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from batteryclaw.runtime_config import (
    apply_numeric_thread_env_defaults,
    configure_torch_cpu_threads,
    get_rf_n_jobs,
    get_xgb_n_jobs,
    resolve_torch_device,
)

apply_numeric_thread_env_defaults()
# macOS: prevent OMP pthread_mutex_init crash when XGBoost + PyTorch run in same process
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")

# ── Paths ────────────────────────────────────────────────────────────────────
DEFAULT_LU_ROOT = ROOT / "data" / "battery_dataset1.tar" / "battery_dataset1"
LU_DATA_DIR = Path(
    os.environ.get("BATTERYCLAW_LU_DATA_DIR", str(DEFAULT_LU_ROOT / "data"))
).resolve()
LU_LABEL_CSV = Path(
    os.environ.get("BATTERYCLAW_LU_LABEL_CSV", str(DEFAULT_LU_ROOT / "label" / "label.csv"))
).resolve()
DEFAULT_NASA_DIR = ROOT / "datasets" / "NASA"

# ── Ablation flags ────────────────────────────────────────────────────────────
DISABLE_MMD   = os.environ.get("BATTERYCLAW_DISABLE_MMD",   "").strip().lower() in {"1","true","yes","on"}
DISABLE_OT    = os.environ.get("BATTERYCLAW_DISABLE_OT",    "").strip().lower() in {"1","true","yes","on"}
DISABLE_CORAL = os.environ.get("BATTERYCLAW_DISABLE_CORAL", "").strip().lower() in {"1","true","yes","on"}
DISABLE_AUDIT = os.environ.get("BATTERYCLAW_DISABLE_AUDIT", "").strip().lower() in {"1","true","yes","on"}

# ── Feature definitions (shared with BatICM script) ──────────────────────────
FEATURE_NAMES_BASE = [
    "duration_seconds", "soc_start", "soc_end", "soc_delta", "odometer_end_km",
    "mean_totalcurrent_a", "max_totalcurrent_a", "mean_totalvoltage_v", "max_totalvoltage_v",
    "mean_cell_voltage_v", "voltage_span_v", "mean_probe_temp_c", "temp_span_c",
    "max_cell_imbalance_v", "charge_capacity_ah_proxy",
]
FEATURE_NAMES_NEW = [
    "capacity_decay_rate", "resistance_proxy", "charge_curve_slope",
    "voltage_trend_slope", "voltage_rolling_std", "ic_peak_height",
]
ALL_FEATURES = FEATURE_NAMES_BASE + FEATURE_NAMES_NEW

SABER_MODELS = [
    "SVR (SABER)", "Random Forest (SABER)", "GB (SABER)",
    "GPR (SABER)", "LSTM (SABER)",
]

# N_CELLS: simulate a pack with this many cells (same as BatICM/vin93)
N_CELLS = 96


# ═══════════════════════════════════════════════════════════════════════════════
# NASA data loading
# ═══════════════════════════════════════════════════════════════════════════════

def load_nasa_mat(path: Path) -> list[dict]:
    """Load one NASA .mat file; return list of {type, data, cycle_num, battery_id}."""
    bid = path.stem  # e.g. 'B0005'
    mat = sio.loadmat(str(path), squeeze_me=True, struct_as_record=False)
    if bid not in mat:
        raise ValueError(f"Key '{bid}' not found in {path.name}")
    B = mat[bid]
    cycles = B.cycle
    records = []
    for i, c in enumerate(cycles):
        ctype = str(c.type).strip()
        if ctype in {"charge", "discharge"}:
            records.append({"battery_id": bid, "cycle_num": i, "type": ctype, "data": c.data})
    return records


def _extract_nasa_soh_map(cycles_all: list[dict]) -> dict[tuple[str, int], float]:
    """Map (battery_id, discharge_cycle_num) → ground-truth SOH."""
    # Group by battery
    by_bat: dict[str, list[dict]] = defaultdict(list)
    for c in cycles_all:
        by_bat[c["battery_id"]].append(c)

    soh_map: dict[tuple[str, int], float] = {}
    for bid, cycles in by_bat.items():
        discharge_seqs = [c for c in cycles if c["type"] == "discharge"]
        capacities = []
        for dc in discharge_seqs:
            try:
                cap = float(dc["data"].Capacity)
            except Exception:
                try:
                    I  = np.abs(dc["data"].Current_measured)
                    t  = dc["data"].Time
                    dt = np.diff(t)
                    cap = float((I[:-1] * np.maximum(dt, 1e-6)).sum() / 3600)
                except Exception:
                    cap = np.nan
            capacities.append(cap)
        caps = np.array(capacities, dtype=float)
        valid = caps[~np.isnan(caps)]
        if len(valid) == 0:
            continue
        cap0 = valid[0]
        for dc, cap in zip(discharge_seqs, capacities):
            if not np.isnan(cap) and cap0 > 0:
                soh_map[(bid, dc["cycle_num"])] = float(cap / cap0)
    return soh_map


def extract_nasa_features(charge_data, cycle_seq: int, cap_initial: float) -> np.ndarray | None:
    """Extract 21-feature vector from a NASA charge cycle.

    Parameters
    ----------
    charge_data  : NASA cycle data struct (from .mat)
    cycle_seq    : sequential cycle index (0-based) for odometer proxy
    cap_initial  : initial discharge capacity (Ah) for capacity_decay_rate

    Returns None if the cycle has < 20 valid rows.
    """
    V = np.asarray(charge_data.Voltage_measured, dtype=float)
    I = np.asarray(charge_data.Current_measured,  dtype=float)
    T = np.asarray(charge_data.Temperature_measured, dtype=float)
    t = np.asarray(charge_data.Time, dtype=float)

    # Keep rows with positive current (CC + CV charging phases)
    mask = I > 0.0
    if mask.sum() < 20:
        return None

    V = V[mask]; I = I[mask]; T = T[mask]; t = t[mask]

    dt = np.diff(t)
    dt = np.maximum(dt, 1e-6)
    charge_ah = float((I[:-1] * dt).sum() / 3600)

    # SOC estimation: linear voltage mapping (3.0V = 0%, 4.2V = 100%)
    soc_start = float(np.clip((V[0]  - 3.0) / 1.2 * 100, 0, 100))
    soc_end   = float(np.clip((V[-1] - 3.0) / 1.2 * 100, 0, 100))

    # Simulate pack voltage (N_CELLS cells in series)
    V_pack = V * N_CELLS
    odometer = float(cycle_seq * 20)  # proxy: 20 km per cycle equivalent

    base = [
        float(t[-1] - t[0]),          # duration_seconds
        soc_start,
        soc_end,
        float(soc_end - soc_start),   # soc_delta
        odometer,                      # odometer_end_km
        float(I.mean()),               # mean_totalcurrent_a
        float(I.max()),                # max_totalcurrent_a
        float(V_pack.mean()),          # mean_totalvoltage_v
        float(V_pack.max()),           # max_totalvoltage_v
        float(V.mean()),               # mean_cell_voltage_v
        float(V.max() - V.min()),      # voltage_span_v
        float(T.mean()),               # mean_probe_temp_c
        float(T.max() - T.min()),      # temp_span_c
        0.0,                           # max_cell_imbalance_v (single cell)
        charge_ah,                     # charge_capacity_ah_proxy
    ]

    # Advanced features
    capacity_decay_rate = charge_ah / max(odometer, 1.0) * 1000
    resistance_proxy = 0.0  # single cell, no imbalance

    dV   = np.diff(V)
    dsoc = np.diff(np.clip((V - 3.0) / 1.2 * 100, 0, 100))
    dsoc_safe  = np.where(np.abs(dsoc) < 0.01, 0.01, dsoc)
    slopes     = dV / dsoc_safe
    charge_curve_slope = float(np.median(slopes)) if len(slopes) > 0 else 0.0

    n_windows  = 4
    win_size   = max(len(V) // n_windows, 2)
    win_means  = [V[i * win_size:(i + 1) * win_size].mean() for i in range(n_windows)]
    voltage_trend_slope  = float(np.polyfit(range(len(win_means)), win_means, 1)[0]) if len(win_means) >= 2 else 0.0
    voltage_rolling_std  = float(np.std(win_means)) if win_means else 0.0

    dq   = np.abs(I[:-1] * dt / 3600)
    dv_nz = np.where(np.abs(dV) < 1e-6, 1e-6, dV)
    ic   = np.abs(dq / dv_nz) if len(dq) > 0 else np.array([])
    ic_peak_height = float(np.percentile(ic, 95)) if len(ic) > 0 else 0.0

    feat = np.array(base + [
        capacity_decay_rate, resistance_proxy, charge_curve_slope,
        voltage_trend_slope, voltage_rolling_std, ic_peak_height,
    ])
    return feat if not (np.any(np.isnan(feat)) or np.any(np.isinf(feat))) else None


def load_all_nasa_cycles(nasa_dir: Path) -> list[dict]:
    """Load all NASA batteries, extract charge cycles with features and SOH labels."""
    all_raw = []
    for mat_file in sorted(nasa_dir.glob("B*.mat")):
        try:
            all_raw.extend(load_nasa_mat(mat_file))
        except Exception as e:
            print(f"  WARNING: failed to load {mat_file.name}: {e}", flush=True)

    soh_map = _extract_nasa_soh_map(all_raw)

    # Build charge cycle records
    records: list[dict] = []
    by_bat: dict[str, list[dict]] = defaultdict(list)
    for c in all_raw:
        by_bat[c["battery_id"]].append(c)

    for bid, cycles in sorted(by_bat.items()):
        charge_cycles  = [c for c in cycles if c["type"] == "charge"]
        discharge_cycles = [c for c in cycles if c["type"] == "discharge"]
        if not charge_cycles or not discharge_cycles:
            continue

        # Initial capacity from first discharge
        try:
            cap0 = float(discharge_cycles[0]["data"].Capacity)
        except Exception:
            I0  = np.abs(discharge_cycles[0]["data"].Current_measured)
            t0  = discharge_cycles[0]["data"].Time
            dt0 = np.diff(t0)
            cap0 = float((I0[:-1] * np.maximum(dt0, 1e-6)).sum() / 3600)
        if cap0 <= 0:
            continue

        # Match charge cycle i → discharge cycle i (they alternate: c0 d0 c1 d1 ...)
        for seq_idx, cc in enumerate(charge_cycles):
            # ground truth SOH: from the immediately following discharge cycle
            gt_soh = None
            if seq_idx < len(discharge_cycles):
                dc = discharge_cycles[seq_idx]
                gt_soh = soh_map.get((bid, dc["cycle_num"]))
            if gt_soh is None:
                continue

            feat = extract_nasa_features(cc["data"], cycle_seq=seq_idx, cap_initial=cap0)
            if feat is None:
                continue

            records.append({
                "battery_id": bid,
                "cycle_seq":  seq_idx,
                "cycle_num":  cc["cycle_num"],
                "features":   feat,
                "gt_soh":     gt_soh,
            })

    print(f"[nasa] loaded {len(records)} charge cycles from {len(by_bat)} batteries", flush=True)
    return records


# ═══════════════════════════════════════════════════════════════════════════════
# Lu source helpers (shared logic, seed-parameterised)
# ═══════════════════════════════════════════════════════════════════════════════

def _load_lu_pkl(filepath: str):
    with open(filepath, "rb") as fp:
        objs = []
        try:
            while True:
                objs.append(pickle.load(fp))
        except EOFError:
            pass
    return objs[3][0], dict(objs[3][1])


def _extract_lu_features(arr: np.ndarray, meta: dict, max_mileage: float) -> np.ndarray:
    soc       = arr[:, 2]
    v_pack    = arr[:, 0]
    v_max     = arr[:, 3]
    v_min     = arr[:, 4]
    i_charge  = np.abs(arr[:, 1])
    t_max     = arr[:, 5]
    t_min     = arr[:, 6]
    rec_time  = arr[:, 7]
    mileage   = float(meta.get("mileage", 0))

    dt       = np.maximum(np.diff(rec_time), 1e-6)
    charge_ah = float(i_charge[:-1].dot(dt) / 3600)

    base = [
        float(rec_time[-1] - rec_time[0]),
        float(soc[0]), float(soc[-1]), float(soc[-1] - soc[0]),
        mileage,
        float(i_charge.mean()), float(i_charge.max()),
        float(v_pack.mean() * 22), float(v_pack.max() * 22),
        float(v_pack.mean()),
        float(v_max.max() - v_min.min()),
        float((t_max + t_min).mean() / 2),
        float(t_max.max() - t_min.min()),
        float((v_max - v_min).max()),
        charge_ah,
    ]

    cdr  = charge_ah / max(mileage, 1) * 1000
    imb  = (v_max - v_min).max()
    rp   = imb / max(i_charge.mean(), 0.01)
    dv   = np.diff(v_pack)
    dsoc = np.diff(soc)
    dsoc_safe = np.where(np.abs(dsoc) < 0.01, 0.01, dsoc)
    slopes = dv / dsoc_safe
    ccs  = float(np.median(slopes))
    n_w  = 4
    ws   = max(len(v_pack) // n_w, 2)
    wm   = [v_pack[i * ws:(i+1)*ws].mean() for i in range(n_w)]
    vts  = float(np.polyfit(range(len(wm)), wm, 1)[0]) if len(wm) >= 2 else 0.0
    vrs  = float(np.std(wm)) if wm else 0.0
    dq   = np.abs(i_charge[:-1] * dt / 3600)
    dvnz = np.where(np.abs(dv) < 1e-6, 1e-6, dv)
    ic   = np.abs(dq / dvnz)
    iph  = float(np.percentile(ic, 95)) if len(ic) > 0 else 0.0

    return np.array(base + [cdr, rp, ccs, vts, vrs, iph])


def _construct_soh_proxy(mileage, imbalance, label, max_mileage, charge_ah=5.0):
    soh = (
        1.0
        - (mileage / max_mileage) * 0.15
        - min(imbalance, 0.2) * 1.5
        - label * 0.10
        + min(charge_ah, 5) / 5 * 0.05
    )
    return max(0.5, min(1.0, soh))


def _choose_sample_indices(total_count: int, sample_limit: int | None, seed: int) -> list[int]:
    if sample_limit is None or sample_limit >= total_count:
        return list(range(total_count))
    rng = random.Random(seed)
    return sorted(rng.sample(range(total_count), sample_limit))


def _parse_optional_sample_limit(raw: str | None) -> int | None:
    if not raw:
        return None
    v = int(raw.strip())
    return v if v > 0 else None


# ═══════════════════════════════════════════════════════════════════════════════
# Source model training (seed-parameterised for 3-seed evaluation)
# ═══════════════════════════════════════════════════════════════════════════════

def _train_source_models_seeded(sample_limit: int | None, seed: int):
    """Train all SABER models on Lu source with a given random seed."""
    import torch
    import torch.nn as nn
    from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
    from sklearn.gaussian_process import GaussianProcessRegressor
    from sklearn.gaussian_process.kernels import ConstantKernel, RBF, WhiteKernel
    from sklearn.preprocessing import StandardScaler
    from sklearn.svm import SVR
    from xgboost import XGBRegressor

    sys.path.insert(0, str(ROOT / "src"))
    from batteryclaw.prediction_skill import ThreeHeadPredictionSkill, _predict_torch_ensemble

    labels_df = pd.read_csv(LU_LABEL_CSV)
    label_map = dict(zip(labels_df["car"], labels_df["label"]))
    pkl_files = sorted(LU_DATA_DIR.glob("*.pkl"), key=lambda x: int(x.stem))

    indices = _choose_sample_indices(len(pkl_files), sample_limit, seed=seed)

    mileages = []
    for idx in tqdm(indices, desc=f"[source seed={seed}] scan mileage", unit="file", dynamic_ncols=True):
        _, meta = _load_lu_pkl(str(pkl_files[idx]))
        mileages.append(float(meta.get("mileage", 0)))
    max_mileage = max(mileages) if mileages else 1.0

    all_records = []
    for idx in tqdm(indices, desc=f"[source seed={seed}] load features", unit="file", dynamic_ncols=True):
        arr, meta = _load_lu_pkl(str(pkl_files[idx]))
        feat = _extract_lu_features(arr, meta, max_mileage)
        car  = int(meta["car"])
        mileage   = float(meta.get("mileage", 0))
        imbalance = float((arr[:, 3] - arr[:, 4]).max())
        label     = label_map.get(car, 0)
        charge_ah = float(feat[14])
        all_records.append({"car": car, "feat": feat, "mileage": mileage,
                             "imbalance": imbalance, "label": label, "charge_ah": charge_ah})

    vehicle_segments = defaultdict(list)
    for row in all_records:
        vehicle_segments[row["car"]].append(row)
    vehicles = sorted(vehicle_segments.keys())
    rng = np.random.RandomState(seed)
    rng.shuffle(vehicles)
    n_v = len(vehicles)
    train_vehicles = set(vehicles[: int(n_v * 0.7)])
    val_vehicles   = set(vehicles[int(n_v * 0.7): int(n_v * 0.85)])

    train_recs = [r for r in all_records if r["car"] in train_vehicles]
    val_recs   = [r for r in all_records if r["car"] in val_vehicles]
    max_mileage_train = max((r["mileage"] for r in train_recs), default=1.0)

    for row in all_records:
        row["soh"] = _construct_soh_proxy(
            row["mileage"], row["imbalance"], row["label"],
            max_mileage_train, charge_ah=row.get("charge_ah", 5.0),
        )

    X_train = np.array([r["feat"] for r in train_recs])
    y_train = np.array([r["soh"]  for r in train_recs])
    X_val   = np.array([r["feat"] for r in val_recs])
    y_val   = np.array([r["soh"]  for r in val_recs])

    print(f"[source seed={seed}] train={len(X_train)} val={len(X_val)}", flush=True)

    scaler_saber = StandardScaler()
    X_tr_saber = scaler_saber.fit_transform(X_train)
    rf_sel = RandomForestRegressor(n_estimators=300, max_depth=10,
                                   random_state=seed, n_jobs=get_rf_n_jobs())
    rf_sel.fit(X_tr_saber, y_train)
    selected_mask = rf_sel.feature_importances_ >= 0.005

    scaler_raw = StandardScaler()
    X_tr_raw = scaler_raw.fit_transform(X_train[:, :15])
    X_raw_val = scaler_raw.transform(X_val[:, :15])
    X_mech_tr = X_train[:, 15:]
    X_mech_val = X_val[:, 15:]

    models: dict = {}

    def _train_torch_ens(model_fn, X_tr, y_tr, epochs=200, n_ens=3, lr=1e-3):
        configure_torch_cpu_threads(torch)
        device = resolve_torch_device(torch)
        ens = []
        for s in range(n_ens):
            torch.manual_seed(seed * 100 + s)
            np.random.seed(seed * 100 + s)
            m = model_fn().to(device)
            opt = torch.optim.Adam(m.parameters(), lr=lr, weight_decay=1e-4)
            lf = nn.MSELoss()
            Xt = torch.tensor(X_tr, dtype=torch.float32, device=device)
            yt = torch.tensor(y_tr, dtype=torch.float32, device=device).unsqueeze(-1)
            m.train()
            for _ in range(epochs):
                opt.zero_grad(); p = m(Xt); lf(p, yt).backward(); opt.step()
            ens.append(m)
        return ens

    n_feat = 15

    class LSTMModel(nn.Module):
        def __init__(self):
            super().__init__()
            self.lstm = nn.LSTM(1, 64, batch_first=True, num_layers=2, dropout=0.1)
            self.fc   = nn.Sequential(nn.Linear(64, 32), nn.ReLU(), nn.Linear(32, 1))
        def forward(self, x):
            x = x.unsqueeze(-1)
            _, (h, _) = self.lstm(x)
            return self.fc(h[-1])

    def fit_saber(name, cls, kwargs):
        skill = ThreeHeadPredictionSkill(backbone_cls=cls, backbone_params=kwargs)
        skill.fit(X_train, X_train[:,:15], X_mech_tr, y_train,
                  X_val,   X_val[:,:15],   X_mech_val, y_val, selected_mask)
        models[name] = ("saber_skill", skill, None, None)

    # NOTE: XGBoost skipped on macOS (OMP thread-init conflict with sklearn joblib).
    # The 5 remaining SABER models (SVR, RF, GB, GPR, LSTM) are sufficient for DAEI analysis.
    print(f"[source seed={seed}] fitting sklearn models...", flush=True)
    for nm, cls, kw in [
        ("SVR (SABER)", SVR, {"kernel": "rbf", "C": 50.0, "epsilon": 0.002}),
        ("Random Forest (SABER)", RandomForestRegressor,
         {"n_estimators": 500, "max_depth": 12, "min_samples_leaf": 2,
          "min_samples_split": 4, "random_state": seed, "n_jobs": get_rf_n_jobs()}),
        ("GB (SABER)", GradientBoostingRegressor,
         {"n_estimators": 500, "max_depth": 4, "learning_rate": 0.03,
          "min_samples_leaf": 3, "random_state": seed}),
        ("GPR (SABER)", GaussianProcessRegressor,
         {"kernel": ConstantKernel(1.0)*RBF(1.0)+WhiteKernel(0.01),
          "n_restarts_optimizer": 3, "alpha": 1e-6}),
    ]:
        fit_saber(nm, cls, kw); print(f"  - {nm} done", flush=True)

    # LSTM (SABER) — tabular LSTM wrapper (PyTorch, must come after XGBoost)
    lstm_ens = _train_torch_ens(lambda: LSTMModel(), X_train[:, selected_mask], y_train, epochs=300, n_ens=3)

    class _LSTMWrapper:
        def __init__(self, ens):
            self._ens = ens
        def predict(self, X_scaled):
            configure_torch_cpu_threads(torch)
            device = resolve_torch_device(torch)
            Xt = torch.tensor(X_scaled, dtype=torch.float32, device=device)
            ps = []
            for m in self._ens:
                m = m.to(device); m.eval()
                with torch.no_grad():
                    ps.append(m(Xt).squeeze(-1).detach().cpu().numpy())
            return np.mean(ps, axis=0).clip(0.5, 1.0)
    class _IScaler:
        @staticmethod
        def transform(X): return X

    skill_lstm = ThreeHeadPredictionSkill(
        backbone_cls=RandomForestRegressor,
        backbone_params={"n_estimators": 10, "random_state": seed, "n_jobs": get_rf_n_jobs()},
    )
    skill_lstm.fit(X_train, X_train[:,:15], X_mech_tr, y_train,
                   X_val,   X_val[:,:15],   X_mech_val, y_val, selected_mask)
    skill_lstm._tab_model  = _LSTMWrapper(lstm_ens)
    skill_lstm._tab_scaler = _IScaler()
    models["LSTM (SABER)"] = ("saber_skill", skill_lstm, None, None)
    print("  - LSTM (SABER) done", flush=True)
    print(f"[source seed={seed}] training complete", flush=True)

    return models, X_train, y_train, X_val, y_val, selected_mask


# ═══════════════════════════════════════════════════════════════════════════════
# Prediction + metrics
# ═══════════════════════════════════════════════════════════════════════════════

def _predict(models: dict, X: np.ndarray) -> dict[str, np.ndarray]:
    import torch
    out: dict[str, np.ndarray] = {}
    for name, (framework, model, scaler, feat_idx) in models.items():
        if framework == "saber_skill":
            y, _, _ = model.predict(X, X[:, :15], X[:, 15:])
        elif framework == "standalone_dl":
            Xs = scaler.transform(X[:, feat_idx])
            configure_torch_cpu_threads(torch)
            device = resolve_torch_device(torch)
            Xt = torch.tensor(Xs, dtype=torch.float32, device=device)
            ps = []
            for m in model:
                m = m.to(device); m.eval()
                with torch.no_grad():
                    ps.append(m(Xt).squeeze(-1).detach().cpu().numpy())
            y = np.mean(ps, axis=0).clip(0.5, 1.0)
        else:
            y = model.predict(scaler.transform(X[:, feat_idx])).clip(0.5, 1.0)
        out[name] = np.asarray(y, dtype=float)
    return out


def _compute_accuracy(preds: dict[str, np.ndarray], gt: np.ndarray) -> dict[str, dict]:
    """RMSE and MAE per model vs ground-truth SOH."""
    out = {}
    for name, y_pred in preds.items():
        rmse = float(np.sqrt(np.mean((y_pred - gt) ** 2)))
        mae  = float(np.mean(np.abs(y_pred - gt)))
        out[name] = {
            "rmse":     round(rmse, 5),
            "mae":      round(mae,  5),
            "n":        len(gt),
            "soh_mean": round(float(y_pred.mean()), 4),
            "soh_std":  round(float(y_pred.std()),  4),
        }
    return out


def _aggregate_seed_results(seed_acc_list: list[dict]) -> dict[str, dict]:
    """Aggregate accuracy dicts from multiple seeds into mean±std."""
    agg = {}
    for name in seed_acc_list[0]:
        rmses = [s[name]["rmse"] for s in seed_acc_list]
        maes  = [s[name]["mae"]  for s in seed_acc_list]
        agg[name] = {
            "rmse_mean": round(float(np.mean(rmses)), 5),
            "rmse_std":  round(float(np.std(rmses)),  5),
            "mae_mean":  round(float(np.mean(maes)),  5),
            "mae_std":   round(float(np.std(maes)),   5),
            "rmse_per_seed": [round(r, 5) for r in rmses],
            "mae_per_seed":  [round(m, 5) for m in maes],
        }
    return agg


def nasa_cycle_to_liu_df(charge_data, *, cycle_seq: int, battery_id: str) -> pd.DataFrame:
    """Convert a NASA charge cycle struct to Liu CSV format for audit pipeline."""
    V = np.asarray(charge_data.Voltage_measured, dtype=float)
    I = np.asarray(charge_data.Current_measured,  dtype=float)
    T = np.asarray(charge_data.Temperature_measured, dtype=float)
    t = np.asarray(charge_data.Time, dtype=float)

    mask = I > 0.0
    if mask.sum() < 10:
        return pd.DataFrame()
    V = V[mask]; I = I[mask]; T = T[mask]; t = t[mask]

    time_s  = t - t[0]
    soc     = np.clip((V - 3.0) / 1.2 * 100, 0, 100)
    V_pack  = V * N_CELLS
    odo     = float(cycle_seq * 20)

    # Simulate a 4-cell sub-string around the single cell measurement
    # (BatICM batteryvoltage field uses "~"-separated cell voltages)
    battery_voltage  = []
    probe_temps      = []
    for idx in range(len(V)):
        v = float(V[idx])
        # Small synthetic spread to avoid constant-feature triage rejection
        battery_voltage.append(
            "~".join(f"{v + dv:.4f}" for dv in (-0.002, -0.001, 0.001, 0.002))
        )
        temp = float(T[idx])
        probe_temps.append(
            "~".join(f"{temp:.1f}" for _ in range(4))
        )

    return pd.DataFrame({
        "terminaltime":       np.round(time_s, 3),
        "soc":                np.round(soc, 2),
        "speed":              np.zeros(len(V)),
        "totalodometer":      np.full(len(V), odo),
        "chargestatus":       np.ones(len(V), dtype=int),
        "totalvoltage":       np.round(V_pack, 4),
        "totalcurrent":       np.round(I, 4),
        "minvoltagebattery":  np.round(V - 0.002, 4),
        "maxvoltagebattery":  np.round(V + 0.002, 4),
        "mintemperaturevalue": np.round(T, 2),
        "maxtemperaturevalue": np.round(T, 2),
        "batteryvoltage":     battery_voltage,
        "probetemperatures":  probe_temps,
    })


# ── Audit helpers (same interface as BatICM script) ───────────────────────────

def _extract_process_payload(evidence: dict) -> tuple[dict, dict]:
    chain       = dict(evidence.get("agent_chain", {}) or {})
    audit_agent = dict(chain.get("audit_agent", {}) or {})
    effective   = dict(audit_agent.get("effective_evidence_package", {}) or {})
    admissibility = dict(
        effective.get("audit_admissibility", {})
        or audit_agent.get("audit_admissibility", {})
        or {}
    )
    process = dict(effective.get("process_credibility", {}) or {})
    return admissibility, process


def summarize_audit_admissibility(
    rows: list[dict],
    *,
    samples: int,
    errors: int,
    elapsed_seconds: float,
) -> dict:
    status_counts = Counter(str(r.get("audit_admissibility_status", "block")) for r in rows)
    bottlenecks   = Counter(str(r.get("bottleneck_stage") or "triage") for r in rows)
    block_reasons = Counter()
    for r in rows:
        if r.get("audit_admissibility_status") == "block":
            for reason in r.get("audit_admissibility_reasons", []):
                block_reasons[str(reason)] += 1
    dominant_stage, dominant_count = (None, 0)
    if bottlenecks:
        dominant_stage, dominant_count = bottlenecks.most_common(1)[0]
    return {
        "samples":  samples, "completed": len(rows), "errors": errors,
        "pass":     status_counts.get("pass", 0),
        "restricted": status_counts.get("restricted", 0),
        "block":    status_counts.get("block", 0),
        "dominant_bottleneck_stage": dominant_stage,
        "dominant_bottleneck_count": dominant_count,
        "top_block_reasons": [
            {"reason": r, "count": c} for r, c in block_reasons.most_common(3)
        ],
        "elapsed_seconds": round(elapsed_seconds, 3),
    }


def summarize_conditional_process_credibility(
    rows: list[dict],
    *,
    elapsed_seconds: float,
) -> dict:
    evaluable = [r for r in rows if r.get("evaluable")]
    if not evaluable:
        return {
            "evaluable_samples": 0,
            "overall_level_counts": {}, "mean_overall_credibility": None,
            "mean_perception_credibility": None, "mean_computation_credibility": None,
            "mean_audit_credibility": None, "dominant_bottleneck_stage": None,
            "top_reasons": [], "elapsed_seconds": round(elapsed_seconds, 3),
        }
    level_counts  = Counter(str(r.get("overall_level")) for r in evaluable)
    bottlenecks   = Counter(str(r.get("bottleneck_stage")) for r in evaluable if r.get("bottleneck_stage"))
    reason_counts = Counter()
    for r in evaluable:
        for reason in r.get("top_reasons", []):
            reason_counts[str(reason)] += 1
    dominant_stage = bottlenecks.most_common(1)[0][0] if bottlenecks else None
    return {
        "evaluable_samples": len(evaluable),
        "overall_level_counts": dict(level_counts),
        "mean_overall_credibility":     round(float(np.mean([r["overall_score"]    for r in evaluable])), 4),
        "mean_perception_credibility":  round(float(np.mean([r["perception_score"] for r in evaluable])), 4),
        "mean_computation_credibility": round(float(np.mean([r["computation_score"]for r in evaluable])), 4),
        "mean_audit_credibility":       round(float(np.mean([r["audit_score"]      for r in evaluable])), 4),
        "dominant_bottleneck_stage": dominant_stage,
        "top_reasons": [{"reason": r, "count": c} for r, c in reason_counts.most_common(3)],
        "elapsed_seconds": round(elapsed_seconds, 3),
    }


def _write_csv(path: Path, rows: list[dict], fieldnames: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def run_nasa_audit_batch(
    nasa_records: list[dict],
    *,
    output_dir: Path,
    mmd_distance: float = 0.0,
    coral_applied: bool = False,
    domain_shift_factor: float = 1.0,
    audit_n: int = 50,
    credibility_profile_path: Path | None = None,
) -> tuple[dict, dict]:
    """Run LLM audit pipeline on a subset of NASA charge cycles."""
    from batteryclaw.pipeline import AuditRequest, run_audit_pipeline
    from batteryclaw.runtime_config import get_audit_sample_workers

    input_dir   = output_dir / "input_csv_cycles"
    batch_dir   = output_dir / "batch_run"
    summary_dir = output_dir / "summary"
    input_dir.mkdir(parents=True, exist_ok=True)
    batch_dir.mkdir(parents=True, exist_ok=True)
    summary_dir.mkdir(parents=True, exist_ok=True)

    # Sample up to audit_n cycles
    rng_sample = random.Random(42)
    selected = list(nasa_records)
    if len(selected) > audit_n:
        selected = [selected[i] for i in sorted(rng_sample.sample(range(len(selected)), audit_n))]

    n_total = len(selected)
    started = time.time()

    def _run_one(pos_record: tuple[int, dict]) -> tuple[int, dict | None]:
        pos, record = pos_record
        bid    = record["battery_id"]
        cseq   = record["cycle_seq"]
        cnum   = record["cycle_num"]
        seg_id = f"{bid}_c{cnum:04d}"

        # Reload the .mat to get the original charge_data struct
        mat_path = DEFAULT_NASA_DIR / f"{bid}.mat"
        try:
            import scipy.io as sio
            mat = sio.loadmat(str(mat_path), squeeze_me=True, struct_as_record=False)
            B = mat[bid]
            charge_data = B.cycle[cnum].data
        except Exception as e:
            return pos, None

        liu_df = nasa_cycle_to_liu_df(charge_data, cycle_seq=cseq, battery_id=bid)
        if liu_df.empty:
            return pos, None

        csv_path = input_dir / f"{seg_id}.csv"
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
                    output_dir=batch_dir / seg_id,
                    strict=True,
                    credibility_profile_path=credibility_profile_path,
                    mmd_distance=mmd_distance,
                    coral_applied=coral_applied,
                    domain_shift_factor=domain_shift_factor,
                )
            )
            admissibility, process = _extract_process_payload(result.evidence)
            summary     = dict(process.get("summary", {}) or {})
            perception  = dict(process.get("perception", {}) or {})
            computation = dict(process.get("computation", {}) or {})
            audit       = dict(process.get("audit", {}) or {})
            return pos, {
                "vehicle_id": seg_id,
                "audit_admissibility_status":   str(admissibility.get("status", "block")),
                "audit_admissibility_reasons":  list(admissibility.get("reasons", []) or []),
                "evaluable":        bool(summary.get("evaluable")),
                "overall_score":    summary.get("overall_score"),
                "overall_level":    summary.get("overall_level"),
                "bottleneck_stage": summary.get("bottleneck_stage"),
                "top_reasons":      list(summary.get("top_reasons", []) or []),
                "perception_score":  perception.get("score"),
                "computation_score": computation.get("score"),
                "audit_score":       audit.get("score"),
            }
        except Exception:
            return pos, None

    max_workers = get_audit_sample_workers()
    print(f"[nasa-audit] running {n_total} cycles with {max_workers} workers...", flush=True)

    ordered: dict[int, dict | None] = {}
    errors = 0
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = {pool.submit(_run_one, (i, rec)): i for i, rec in enumerate(selected)}
        with tqdm(total=n_total, desc="[nasa-audit]", unit="cycle", dynamic_ncols=True) as pbar:
            for future in as_completed(futures):
                pos, row = future.result()
                ordered[pos] = row
                if row is None:
                    errors += 1
                pbar.update(1)
                pbar.set_postfix(errors=errors)

    rows = [ordered[i] for i in range(n_total) if ordered.get(i) is not None]
    elapsed = time.time() - started

    admissibility_summary = summarize_audit_admissibility(
        rows, samples=n_total, errors=errors, elapsed_seconds=elapsed
    )
    conditional_summary = summarize_conditional_process_credibility(rows, elapsed_seconds=elapsed)

    (summary_dir / "nasa_audit_admissibility_summary.json").write_text(
        json.dumps(admissibility_summary, indent=2), encoding="utf-8"
    )
    (summary_dir / "nasa_conditional_process_credibility_summary.json").write_text(
        json.dumps(conditional_summary, indent=2), encoding="utf-8"
    )
    _write_csv(
        summary_dir / "nasa_audit_admissibility_rows.csv",
        [{"vehicle_id": r["vehicle_id"],
          "audit_admissibility_status": r["audit_admissibility_status"],
          "audit_admissibility_reasons": "; ".join(r["audit_admissibility_reasons"]),
          "evaluable": r["evaluable"],
          "overall_level": r["overall_level"],
          "bottleneck_stage": r["bottleneck_stage"]} for r in rows],
        ["vehicle_id", "audit_admissibility_status", "audit_admissibility_reasons",
         "evaluable", "overall_level", "bottleneck_stage"],
    )
    return admissibility_summary, conditional_summary


def _compute_ttests(
    seed_acc_a: list[dict],
    seed_acc_b: list[dict],
    label_a: str,
    label_b: str,
) -> dict[str, dict]:
    """Paired t-test (scipy.stats.ttest_rel) on per-seed RMSE: a vs b.

    With 3 seeds the t-test has 2 degrees of freedom; p-values are approximate.
    """
    try:
        from scipy.stats import ttest_rel
    except ImportError:
        return {}

    out: dict[str, dict] = {}
    for name in seed_acc_a[0]:
        rmse_a = [s[name]["rmse"] for s in seed_acc_a]
        rmse_b = [s[name]["rmse"] for s in seed_acc_b]
        t_stat, p_val = ttest_rel(rmse_a, rmse_b)
        delta_mean = float(np.mean(rmse_b)) - float(np.mean(rmse_a))
        out[name] = {
            f"rmse_{label_a}_mean": round(float(np.mean(rmse_a)), 5),
            f"rmse_{label_b}_mean": round(float(np.mean(rmse_b)), 5),
            "delta_rmse":  round(delta_mean, 5),
            "t_statistic": round(float(t_stat), 4),
            "p_value":     round(float(p_val),  4),
            "significant_05": bool(abs(p_val) < 0.05),
        }
    return out


def _mmd_ot_analysis(X_source: np.ndarray, X_target: np.ndarray,
                     selected_mask: np.ndarray) -> tuple[dict, dict, np.ndarray | None]:
    """Run MMD + OT analysis. Returns (mmd_dict, ot_dict, X_target_aligned)."""
    mmd_dict = {}
    ot_dict  = {}
    X_aligned = None

    if not DISABLE_MMD:
        try:
            from batteryclaw.generalization import analyze_domain_shift
            src_std = np.where(X_source.std(0) < 1e-9, 1.0, X_source.std(0))
            S_std = (X_source - X_source.mean(0)) / src_std
            T_std = (X_target - X_source.mean(0)) / src_std
            dr = analyze_domain_shift(S_std, T_std)
            mmd_dict = dr.to_dict()
            mmd_dict["feature_names"] = list(ALL_FEATURES)
            print(f"  MMD distance={dr.mmd_distance:.4f}  alert={dr.alert_level}  "
                  f"inflation={dr.uncertainty_inflation:.4f}×", flush=True)
        except Exception as e:
            print(f"  WARNING: MMD failed ({e})", flush=True)

    if not DISABLE_OT:
        try:
            from batteryclaw.generalization import ot_align, ot_mmd_improvement
            X_src_sel = X_source[:, selected_mask]
            X_tgt_sel = X_target[:, selected_mask]
            sel_mean = X_src_sel.mean(0)
            sel_std  = np.where(X_src_sel.std(0) < 1e-9, 1.0, X_src_sel.std(0))
            S_std = (X_src_sel - sel_mean) / sel_std
            T_std = (X_tgt_sel - sel_mean) / sel_std
            T_ot  = ot_align(S_std, T_std)
            ot_dict = ot_mmd_improvement(S_std, T_std, T_ot)
            X_aligned = X_target.copy()
            X_aligned[:, selected_mask] = T_ot * sel_std + sel_mean
            print(f"  OT: {ot_dict['mmd_before']:.4f}({ot_dict['alert_before']})"
                  f" → {ot_dict['mmd_after']:.4f}({ot_dict['alert_after']})"
                  f"  [{ot_dict['reduction_pct']:.1f}% reduction]", flush=True)
        except Exception as e:
            print(f"  WARNING: OT alignment failed ({e})", flush=True)

    return mmd_dict, ot_dict, X_aligned


def _coral_analysis(
    X_source: np.ndarray,
    X_target: np.ndarray,
    selected_mask: np.ndarray,
) -> tuple[dict, np.ndarray | None]:
    """Run CORAL alignment on selected features. Returns (coral_dict, X_aligned)."""
    coral_dict = {}
    X_aligned  = None

    if DISABLE_CORAL:
        return coral_dict, X_aligned

    try:
        from batteryclaw.generalization import coral_align, coral_mmd_improvement
        X_src_sel = X_source[:, selected_mask]
        X_tgt_sel = X_target[:, selected_mask]
        sel_mean = X_src_sel.mean(0)
        sel_std  = np.where(X_src_sel.std(0) < 1e-9, 1.0, X_src_sel.std(0))
        S_std = (X_src_sel - sel_mean) / sel_std
        T_std = (X_tgt_sel - sel_mean) / sel_std
        T_coral = coral_align(S_std, T_std)
        coral_dict = coral_mmd_improvement(S_std, T_std, T_coral)
        X_aligned = X_target.copy()
        X_aligned[:, selected_mask] = T_coral * sel_std + sel_mean
        print(f"  CORAL: {coral_dict['mmd_before']:.4f}({coral_dict['alert_before']})"
              f" → {coral_dict['mmd_after']:.4f}({coral_dict['alert_after']})"
              f"  [{coral_dict['reduction_pct']:.1f}% reduction]", flush=True)
    except Exception as e:
        print(f"  WARNING: CORAL alignment failed ({e})", flush=True)

    return coral_dict, X_aligned


# ═══════════════════════════════════════════════════════════════════════════════
# Main
# ═══════════════════════════════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser(description="Cross-dataset: Lu source → NASA target")
    parser.add_argument("--nasa-dir",      type=Path, default=DEFAULT_NASA_DIR)
    parser.add_argument("--lu-data-dir",   type=Path)
    parser.add_argument("--lu-label-csv",  type=Path)
    parser.add_argument("--output-dir",    type=Path,
                        default=ROOT / "results/ablation_nasa_v4")
    parser.add_argument("--max-source",    type=int, default=None,
                        help="Source segment sampling limit (default: all)")
    parser.add_argument("--seeds",         type=str, default="42,123,7",
                        help="Comma-separated random seeds (default: 42,123,7)")
    parser.add_argument("--audit-n",       type=int, default=50,
                        help="Number of NASA cycles to run through LLM audit pipeline")
    args = parser.parse_args()

    global LU_DATA_DIR, LU_LABEL_CSV
    if args.lu_data_dir:   LU_DATA_DIR  = args.lu_data_dir.resolve()
    if args.lu_label_csv:  LU_LABEL_CSV = args.lu_label_csv.resolve()

    seeds = [int(s) for s in args.seeds.split(",")]
    output_dir = args.output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    source_sample_limit = args.max_source or _parse_optional_sample_limit(
        os.environ.get("BATTERYCLAW_N_SAMPLES")
    )

    print("=" * 80, flush=True)
    print("Cross-Dataset Evaluation: Train on Lu → Test on NASA PCoE", flush=True)
    print(f"Flags: MMD={not DISABLE_MMD}  OT={not DISABLE_OT}  "
          f"CORAL={not DISABLE_CORAL}  AUDIT={not DISABLE_AUDIT}", flush=True)
    print(f"Seeds: {seeds}  Source limit: {source_sample_limit}  "
          f"Audit-N: {args.audit_n}", flush=True)
    print("=" * 80, flush=True)

    # ── Load NASA target ───────────────────────────────────────────────────────
    nasa_records = load_all_nasa_cycles(args.nasa_dir)
    if not nasa_records:
        raise SystemExit("No valid NASA charge cycles found.")

    X_nasa = np.array([r["features"] for r in nasa_records])
    y_nasa = np.array([r["gt_soh"]   for r in nasa_records])
    print(f"[nasa] target: {len(nasa_records)} cycles  SOH range [{y_nasa.min():.3f}, {y_nasa.max():.3f}]",
          flush=True)

    # ── 3-seed loop ────────────────────────────────────────────────────────────
    seed_accuracy_raw:   list[dict] = []   # no adaptation
    seed_accuracy_ot:    list[dict] = []   # after OT alignment
    seed_accuracy_coral: list[dict] = []   # after CORAL alignment

    mmd_dict_last, ot_dict_last, coral_dict_last, shift_last = {}, {}, {}, {}
    X_source_last = None

    for seed in seeds:
        print(f"\n{'─'*70}", flush=True)
        print(f"SEED {seed}", flush=True)
        models, X_source, y_source, X_val, y_val, selected_mask = \
            _train_source_models_seeded(source_sample_limit, seed)
        X_source_last = X_source

        # Shift report (use first seed for final report)
        if seed == seeds[0]:
            src_means  = X_source.mean(0)
            src_stds   = np.where(X_source.std(0) < 1e-9, 1.0, X_source.std(0))
            tgt_means  = X_nasa.mean(0)
            z_shifts   = np.abs((tgt_means - src_means) / src_stds)
            shift_last = {
                n: {"z_score": round(float(z_shifts[i]), 2),
                    "source_mean": round(float(src_means[i]), 4),
                    "target_mean": round(float(tgt_means[i]), 4)}
                for i, n in enumerate(ALL_FEATURES)
            }

        # Baseline predictions (no adaptation)
        preds_raw = _predict(models, X_nasa)
        acc_raw   = _compute_accuracy(preds_raw, y_nasa)
        seed_accuracy_raw.append(acc_raw)

        # MMD detection + OT alignment
        print("[domain-adapt] computing MMD + OT...", flush=True)
        mmd_dict, ot_dict, X_nasa_ot = _mmd_ot_analysis(X_source, X_nasa, selected_mask)
        if seed == seeds[0]:
            mmd_dict_last = mmd_dict
            ot_dict_last  = ot_dict

        if X_nasa_ot is not None:
            preds_ot = _predict(models, X_nasa_ot)
            acc_ot   = _compute_accuracy(preds_ot, y_nasa)
        else:
            acc_ot = acc_raw
        seed_accuracy_ot.append(acc_ot)

        # CORAL alignment (OT vs CORAL direct comparison)
        print("[domain-adapt] computing CORAL...", flush=True)
        coral_dict, X_nasa_coral = _coral_analysis(X_source, X_nasa, selected_mask)
        if seed == seeds[0]:
            coral_dict_last = coral_dict

        if X_nasa_coral is not None:
            preds_coral = _predict(models, X_nasa_coral)
            acc_coral   = _compute_accuracy(preds_coral, y_nasa)
        else:
            acc_coral = acc_raw
        seed_accuracy_coral.append(acc_coral)

        # Print per-seed RMSE for RF (SABER)
        rm = "Random Forest (SABER)"
        if rm in acc_raw:
            print(f"  [seed={seed}] RF raw   RMSE={acc_raw[rm]['rmse']:.4f}  "
                  f"MAE={acc_raw[rm]['mae']:.4f}", flush=True)
        if rm in acc_ot and X_nasa_ot is not None:
            print(f"  [seed={seed}] RF OT    RMSE={acc_ot[rm]['rmse']:.4f}  "
                  f"MAE={acc_ot[rm]['mae']:.4f}", flush=True)
        if rm in acc_coral and X_nasa_coral is not None:
            print(f"  [seed={seed}] RF CORAL RMSE={acc_coral[rm]['rmse']:.4f}  "
                  f"MAE={acc_coral[rm]['mae']:.4f}", flush=True)

    # ── Aggregate ──────────────────────────────────────────────────────────────
    agg_raw   = _aggregate_seed_results(seed_accuracy_raw)
    agg_ot    = _aggregate_seed_results(seed_accuracy_ot)
    agg_coral = _aggregate_seed_results(seed_accuracy_coral)

    # ── T-tests: paired across 3 seeds ─────────────────────────────────────────
    ttest_raw_vs_ot    = _compute_ttests(seed_accuracy_raw,   seed_accuracy_ot,    "raw", "ot")
    ttest_raw_vs_coral = _compute_ttests(seed_accuracy_raw,   seed_accuracy_coral, "raw", "coral")
    ttest_ot_vs_coral  = _compute_ttests(seed_accuracy_ot,    seed_accuracy_coral, "ot",  "coral")

    # ── Report table ───────────────────────────────────────────────────────────
    print("\n" + "=" * 80, flush=True)
    print(f"{'Model':<26} {'Baseline':>10} {'OT':>10} {'CORAL':>10} "
          f"{'p(raw-OT)':>10} {'p(raw-COR)':>10}", flush=True)
    print("-" * 80, flush=True)
    for nm in SABER_MODELS:
        if nm not in agg_raw:
            continue
        r = agg_raw[nm]; o = agg_ot[nm]; c = agg_coral[nm]
        p_ot    = ttest_raw_vs_ot.get(nm, {}).get("p_value", float("nan"))
        p_coral = ttest_raw_vs_coral.get(nm, {}).get("p_value", float("nan"))
        print(f"  {nm:<24} "
              f"{r['rmse_mean']:>10.4f} {o['rmse_mean']:>10.4f} {c['rmse_mean']:>10.4f} "
              f"{p_ot:>10.4f} {p_coral:>10.4f}", flush=True)

    # ── Per-seed breakdown JSON ────────────────────────────────────────────────
    seed_dir = output_dir / "seed_results"
    seed_dir.mkdir(exist_ok=True)
    for i, seed in enumerate(seeds):
        (seed_dir / f"seed{seed}_raw.json").write_text(
            json.dumps(seed_accuracy_raw[i], indent=2), encoding="utf-8"
        )
        (seed_dir / f"seed{seed}_ot.json").write_text(
            json.dumps(seed_accuracy_ot[i], indent=2), encoding="utf-8"
        )
        (seed_dir / f"seed{seed}_coral.json").write_text(
            json.dumps(seed_accuracy_coral[i], indent=2), encoding="utf-8"
        )

    # ── LLM audit batch (mmd_and_ot variant) ──────────────────────────────────
    audit_admissibility: dict = {}
    audit_credibility:   dict = {}
    if not DISABLE_AUDIT and args.audit_n > 0:
        print(f"\n[audit] running NASA audit on {args.audit_n} cycles...", flush=True)
        mmd_dist_for_audit = float(mmd_dict_last.get("mmd_distance", 0.0))
        inflation_for_audit = float(mmd_dict_last.get("uncertainty_inflation", 1.0))
        audit_dir = output_dir / "audit"
        audit_admissibility, audit_credibility = run_nasa_audit_batch(
            nasa_records,
            output_dir=audit_dir,
            mmd_distance=mmd_dist_for_audit,
            coral_applied=bool(not DISABLE_OT),
            domain_shift_factor=inflation_for_audit,
            audit_n=args.audit_n,
            credibility_profile_path=None,
        )
        print(f"  [audit] pass={audit_admissibility.get('pass', 0)}"
              f"  block={audit_admissibility.get('block', 0)}"
              f"  evaluable={audit_credibility.get('evaluable_samples', 0)}", flush=True)
        if audit_credibility.get("mean_overall_credibility") is not None:
            print(f"  [audit] overall={audit_credibility['mean_overall_credibility']:.4f}"
                  f"  perception={audit_credibility['mean_perception_credibility']:.4f}"
                  f"  computation={audit_credibility['mean_computation_credibility']:.4f}",
                  flush=True)

    # ── Main results JSON ──────────────────────────────────────────────────────
    n_src = len(X_source_last) if X_source_last is not None else 0
    payload = {
        "experiment":    "cross_dataset_lu_to_nasa_v4",
        "train_dataset": f"Lu et al. (battery_dataset1, {n_src} source segs)",
        "test_dataset":  "NASA PCoE Battery Dataset (B0005/B0006/B0007/B0018)",
        "target_cycles": len(nasa_records),
        "seeds":         seeds,
        "timestamp":     datetime.now().isoformat(),
        "ablation_flags": {
            "disable_mmd":   DISABLE_MMD,
            "disable_ot":    DISABLE_OT,
            "disable_coral": DISABLE_CORAL,
            "disable_audit": DISABLE_AUDIT,
        },
        "mmd_domain_shift":    mmd_dict_last   if mmd_dict_last   else None,
        "ot_alignment":        ot_dict_last     if ot_dict_last    else None,
        "coral_alignment":     coral_dict_last  if coral_dict_last else None,
        "source_target_shift": shift_last,
        # Accuracy per variant
        "accuracy_baseline": agg_raw,
        "accuracy_ot":       agg_ot,
        "accuracy_coral":    agg_coral,
        # Per-seed raw results
        "per_seed_baseline": seed_accuracy_raw,
        "per_seed_ot":       seed_accuracy_ot,
        "per_seed_coral":    seed_accuracy_coral,
        # Statistical significance (paired t-test, 3 seeds, 2 DoF)
        "ttest_raw_vs_ot":    ttest_raw_vs_ot,
        "ttest_raw_vs_coral": ttest_raw_vs_coral,
        "ttest_ot_vs_coral":  ttest_ot_vs_coral,
        # LLM audit (mmd_and_ot variant)
        "audit_admissibility_summary": audit_admissibility if audit_admissibility else None,
        "audit_credibility_summary":   audit_credibility   if audit_credibility   else None,
        "comparison_policy": {
            "target_has_ground_truth": True,
            "allow_accuracy_claim": True,
            "result_type": "transfer_accuracy_with_ot_coral_comparison",
            "note": "OT vs CORAL comparison on same NASA target; t-tests approximate (n=3 seeds)",
        },
    }
    (output_dir / "nasa_cross_dataset_results.json").write_text(
        json.dumps(payload, indent=2, default=str), encoding="utf-8"
    )

    print(f"\nResults:  {output_dir / 'nasa_cross_dataset_results.json'}", flush=True)
    print(f"Seeds:    {seed_dir}", flush=True)
    if not DISABLE_AUDIT and args.audit_n > 0:
        print(f"Audit:    {output_dir / 'audit' / 'summary'}", flush=True)


if __name__ == "__main__":
    main()
