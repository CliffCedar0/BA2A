"""Train all 7 baselines on 1000 segments and evaluate.

Split: 70% train (700) / 15% val (150) / 15% test (150)
Models: Heuristic, GPR, RF, SVR, CNN, RNN, LSTM, 3-Modality ResNet
Metrics: MAPE, RMSE, Max AE per model
"""
from __future__ import annotations

import json
import os
import pickle
import random
import sys
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

# ── Data loading ──────────────────────────────────────────────────────────

BMS_COLS = ["V_pack", "I_charge", "SOC", "V_cell_max", "V_cell_min", "T_max", "T_min", "record_time"]


def load_pkl(filepath):
    with open(filepath, "rb") as fp:
        objs = []
        try:
            while True:
                objs.append(pickle.load(fp))
        except EOFError:
            pass
    return objs[3][0], dict(objs[3][1])


def extract_features_and_label(arr, meta, label_map, max_mileage):
    """Extract 15 features + SOH proxy label from one pkl segment."""
    soc = arr[:, 2]
    v_pack = arr[:, 0]
    v_max = arr[:, 3]
    v_min = arr[:, 4]
    i_charge = np.abs(arr[:, 1])
    t_max = arr[:, 5]
    t_min = arr[:, 6]
    record_time = arr[:, 7]

    car = int(meta["car"])
    mileage = float(meta.get("mileage", 0))
    label = label_map.get(car, 0)

    # 15 features matching FEATURE_KEYS in model.py
    dt = np.diff(record_time)
    charge_ah = float(i_charge[:-1].dot(dt) / 3600)
    all_cell_v = np.concatenate([v_min, v_max])

    features = np.array([
        float(record_time[-1] - record_time[0]),   # duration_seconds
        float(soc[0]),                               # soc_start
        float(soc[-1]),                              # soc_end
        float(soc[-1] - soc[0]),                     # soc_delta
        mileage,                                     # odometer_end_km
        float(i_charge.mean()),                      # mean_totalcurrent_a
        float(i_charge.max()),                       # max_totalcurrent_a
        float(v_pack.mean() * 22),                   # mean_totalvoltage_v (pack)
        float(v_pack.max() * 22),                    # max_totalvoltage_v
        float(v_pack.mean()),                        # mean_cell_voltage_v
        float(v_max.max() - v_min.min()),            # voltage_span_v
        float((t_max + t_min).mean() / 2),           # mean_probe_temp_c
        float(t_max.max() - t_min.min()),            # temp_span_c
        float((v_max - v_min).max()),                # max_cell_imbalance_v
        charge_ah,                                   # charge_capacity_ah_proxy
    ])

    # SOH proxy (continuous label)
    imbalance = float((v_max - v_min).max())
    soh_proxy = (
        1.0
        - (mileage / max_mileage) * 0.15
        - min(imbalance, 0.2) * 1.5
        - label * 0.10
        + min(charge_ah, 5) / 5 * 0.05
    )
    soh_proxy = max(0.5, min(1.0, soh_proxy))

    # 2D voltage map (8 × 4 cells, for CNN/ResNet)
    n_samples = 8
    idx = np.linspace(0, len(arr) - 1, n_samples, dtype=int)
    voltage_map = np.column_stack([v_min[idx], v_pack[idx], v_pack[idx], v_max[idx]])  # (8, 4)

    # 1D sequences (for RNN/LSTM)
    seq_charge = np.cumsum(i_charge[:-1] * dt / 3600)
    seq_charge = np.append(0.0, seq_charge)
    # Resample to 8 steps
    seq_idx = np.linspace(0, len(seq_charge) - 1, n_samples, dtype=int)
    seq_charge_8 = seq_charge[seq_idx]
    seq_temp_8 = ((t_max + t_min) / 2)[seq_idx]

    return features, soh_proxy, voltage_map, seq_charge_8, seq_temp_8


def load_dataset(n_samples=1000):
    data_dir = Path("/Users/cliffcedar/Desktop/code/data/battery_dataset1.tar/battery_dataset1/data")
    label_csv = Path("/Users/cliffcedar/Desktop/code/data/battery_dataset1.tar/battery_dataset1/label/label.csv")

    labels = pd.read_csv(label_csv)
    label_map = dict(zip(labels["car"], labels["label"]))

    pkl_files = sorted(data_dir.glob("*.pkl"), key=lambda x: int(x.stem))
    random.seed(42)
    indices = sorted(random.sample(range(len(pkl_files)), n_samples))

    # First pass: collect mileages (max_mileage will be recomputed from train only after split)
    all_data = []
    for idx in indices:
        arr, meta = load_pkl(str(pkl_files[idx]))
        all_data.append((arr, meta))

    # Use a PLACEHOLDER max_mileage here; the caller must recompute from train split
    # We return raw data so the caller can apply train-only normalization
    mileages = [float(m.get("mileage", 0)) for _, m in all_data]
    max_mileage = max(mileages) if mileages else 1.0
    print(f"  NOTE: max_mileage={max_mileage:.0f} km computed from ALL data. "
          f"For leakage-free evaluation, recompute from train split only.")

    X_feat, y_soh, X_vmap, X_seq_c, X_seq_t = [], [], [], [], []
    for arr, meta in all_data:
        feat, soh, vmap, sc, st = extract_features_and_label(arr, meta, label_map, max_mileage)
        X_feat.append(feat)
        y_soh.append(soh)
        X_vmap.append(vmap)
        X_seq_c.append(sc)
        X_seq_t.append(st)

    return (
        np.array(X_feat),
        np.array(y_soh),
        np.array(X_vmap),
        np.array(X_seq_c),
        np.array(X_seq_t),
    )


# ── Train/Val/Test split ─────────────────────────────────────────────────

def split_data(X, y, X_vmap, X_sc, X_st):
    n = len(X)
    idx = np.random.RandomState(42).permutation(n)
    n_train = int(n * 0.7)
    n_val = int(n * 0.15)

    train_idx = idx[:n_train]
    val_idx = idx[n_train:n_train + n_val]
    test_idx = idx[n_train + n_val:]

    return {
        "train": (X[train_idx], y[train_idx], X_vmap[train_idx], X_sc[train_idx], X_st[train_idx]),
        "val": (X[val_idx], y[val_idx], X_vmap[val_idx], X_sc[val_idx], X_st[val_idx]),
        "test": (X[test_idx], y[test_idx], X_vmap[test_idx], X_sc[test_idx], X_st[test_idx]),
    }


# ── Model training ───────────────────────────────────────────────────────

def compute_metrics(y_true, y_pred):
    ae = np.abs(y_pred - y_true)
    mape = float(np.mean(ae / np.maximum(y_true, 1e-6))) * 100  # percentage
    rmse = float(np.sqrt(np.mean(ae ** 2)))
    max_ae = float(ae.max())
    return {"MAPE_%": round(mape, 4), "RMSE": round(rmse, 6), "Max_AE": round(max_ae, 6)}


def train_sklearn_model(model_cls, X_train, y_train, X_test, y_test, **kwargs):
    from sklearn.preprocessing import StandardScaler
    scaler = StandardScaler()
    X_tr = scaler.fit_transform(X_train)
    X_te = scaler.transform(X_test)

    model = model_cls(**kwargs)
    model.fit(X_tr, y_train)
    y_pred = model.predict(X_te).clip(0.5, 1.0)
    return y_pred, model


def train_torch_model(model_cls_fn, X_train, y_train, X_test, y_test,
                      epochs=200, lr=1e-3, n_ensemble=5):
    import torch
    import torch.nn as nn

    from sklearn.preprocessing import StandardScaler
    scaler = StandardScaler()
    X_tr = scaler.fit_transform(X_train)
    X_te = scaler.transform(X_test)

    all_preds = []
    for seed in range(n_ensemble):
        torch.manual_seed(seed)
        np.random.seed(seed)
        model = model_cls_fn()
        optimizer = torch.optim.Adam(model.parameters(), lr=lr, weight_decay=1e-4)
        loss_fn = nn.MSELoss()

        X_t = torch.tensor(X_tr, dtype=torch.float32)
        y_t = torch.tensor(y_train, dtype=torch.float32).unsqueeze(-1)

        model.train()
        for ep in range(epochs):
            optimizer.zero_grad()
            pred = model(X_t)
            loss = loss_fn(pred, y_t)
            loss.backward()
            optimizer.step()

        model.eval()
        with torch.no_grad():
            X_te_t = torch.tensor(X_te, dtype=torch.float32)
            preds = model(X_te_t).squeeze(-1).numpy()
            all_preds.append(preds)

    y_pred = np.mean(all_preds, axis=0).clip(0.5, 1.0)
    y_std = np.std(all_preds, axis=0)
    return y_pred, y_std


def build_cnn(n_feat=15):
    import torch.nn as nn
    return nn.Sequential(
        nn.Unflatten(1, (1, n_feat)),
        nn.Conv1d(1, 32, 3, padding=1), nn.ReLU(), nn.BatchNorm1d(32),
        nn.Conv1d(32, 64, 3, padding=1), nn.ReLU(), nn.BatchNorm1d(64),
        nn.AdaptiveAvgPool1d(1), nn.Flatten(),
        nn.Linear(64, 32), nn.ReLU(), nn.Dropout(0.2),
        nn.Linear(32, 1),
    )


def build_rnn(n_feat=15):
    import torch
    import torch.nn as nn
    class RNN(nn.Module):
        def __init__(self):
            super().__init__()
            self.rnn = nn.RNN(1, 64, batch_first=True, num_layers=2, dropout=0.1)
            self.fc = nn.Sequential(nn.Linear(64, 32), nn.ReLU(), nn.Linear(32, 1))
        def forward(self, x):
            x = x.unsqueeze(-1)
            _, h = self.rnn(x)
            return self.fc(h[-1])
    return RNN()


def build_lstm(n_feat=15):
    import torch
    import torch.nn as nn
    class LSTM(nn.Module):
        def __init__(self):
            super().__init__()
            self.lstm = nn.LSTM(1, 64, batch_first=True, num_layers=2, dropout=0.1)
            self.fc = nn.Sequential(nn.Linear(64, 32), nn.ReLU(), nn.Linear(32, 1))
        def forward(self, x):
            x = x.unsqueeze(-1)
            _, (h, _) = self.lstm(x)
            return self.fc(h[-1])
    return LSTM()


def build_resnet(n_feat=15):
    import torch
    import torch.nn as nn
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
            a = self.branch_a(x)
            b = self.branch_b(x)
            c = self.branch_c(x)
            import torch
            return self.fusion(torch.cat([a, b, c], dim=-1))
    return ResNet3M()


# ── Main ──────────────────────────────────────────────────────────────────

def main():
    print("Loading 1000 segments...")
    X_feat, y_soh, X_vmap, X_seq_c, X_seq_t = load_dataset(1000)
    splits = split_data(X_feat, y_soh, X_vmap, X_seq_c, X_seq_t)

    X_train, y_train = splits["train"][0], splits["train"][1]
    X_val, y_val = splits["val"][0], splits["val"][1]
    X_test, y_test = splits["test"][0], splits["test"][1]

    print(f"Train: {len(X_train)} | Val: {len(X_val)} | Test: {len(X_test)}")
    print(f"SOH range: [{y_soh.min():.4f}, {y_soh.max():.4f}] mean={y_soh.mean():.4f}")
    print()

    results = {}

    # ── 1. Heuristic (no training, just feature-based rules) ──
    print("Training Heuristic (baseline, no training)...")
    # Use the formula from model.py _heuristic_model
    y_pred_heuristic = (
        1.01
        - np.clip(X_test[:, 4] / 300000, 0, 1) * 0.18   # odometer
        - X_test[:, 13] * 1.6                              # imbalance
        - np.clip(X_test[:, 11] - 25, 0, None) * 0.0015   # temp
        + np.clip(X_test[:, 14] * 0.01, 0, 0.02)          # capacity
    ).clip(0.55, 1.0)
    results["Heuristic"] = compute_metrics(y_test, y_pred_heuristic)

    # ── 2. GPR ──
    from sklearn.gaussian_process import GaussianProcessRegressor
    from sklearn.gaussian_process.kernels import RBF, ConstantKernel, WhiteKernel
    print("Training GPR...")
    t0 = time.time()
    kernel = ConstantKernel(1.0) * RBF(1.0) + WhiteKernel(0.01)
    y_pred_gpr, _ = train_sklearn_model(
        GaussianProcessRegressor, X_train, y_train, X_test, y_test,
        kernel=kernel, n_restarts_optimizer=2, alpha=1e-6,
    )
    results["GPR"] = compute_metrics(y_test, y_pred_gpr)
    results["GPR"]["time_s"] = round(time.time() - t0, 1)

    # ── 3. Random Forest ──
    from sklearn.ensemble import RandomForestRegressor
    print("Training Random Forest...")
    t0 = time.time()
    y_pred_rf, rf_model = train_sklearn_model(
        RandomForestRegressor, X_train, y_train, X_test, y_test,
        n_estimators=200, max_depth=8, random_state=42,
    )
    results["Random Forest"] = compute_metrics(y_test, y_pred_rf)
    results["Random Forest"]["time_s"] = round(time.time() - t0, 1)

    # ── 4. SVR ──
    from sklearn.svm import SVR
    print("Training SVR...")
    t0 = time.time()
    y_pred_svr, _ = train_sklearn_model(
        SVR, X_train, y_train, X_test, y_test,
        kernel="rbf", C=10.0, epsilon=0.005,
    )
    results["SVR"] = compute_metrics(y_test, y_pred_svr)
    results["SVR"]["time_s"] = round(time.time() - t0, 1)

    # ── 5. CNN ──
    print("Training CNN (ensemble×5, 200 epochs)...")
    t0 = time.time()
    y_pred_cnn, y_std_cnn = train_torch_model(build_cnn, X_train, y_train, X_test, y_test, epochs=200)
    results["CNN"] = compute_metrics(y_test, y_pred_cnn)
    results["CNN"]["time_s"] = round(time.time() - t0, 1)

    # ── 6. RNN ──
    print("Training RNN (ensemble×5, 200 epochs)...")
    t0 = time.time()
    y_pred_rnn, y_std_rnn = train_torch_model(build_rnn, X_train, y_train, X_test, y_test, epochs=200)
    results["RNN"] = compute_metrics(y_test, y_pred_rnn)
    results["RNN"]["time_s"] = round(time.time() - t0, 1)

    # ── 7. LSTM ──
    print("Training LSTM (ensemble×5, 200 epochs)...")
    t0 = time.time()
    y_pred_lstm, y_std_lstm = train_torch_model(build_lstm, X_train, y_train, X_test, y_test, epochs=200)
    results["LSTM"] = compute_metrics(y_test, y_pred_lstm)
    results["LSTM"]["time_s"] = round(time.time() - t0, 1)

    # ── 8. 3-Modality ResNet ──
    print("Training 3-Modality ResNet (ensemble×3, 300 epochs)...")
    t0 = time.time()
    y_pred_resnet, y_std_resnet = train_torch_model(
        build_resnet, X_train, y_train, X_test, y_test, epochs=300, n_ensemble=3,
    )
    results["3-Modal ResNet"] = compute_metrics(y_test, y_pred_resnet)
    results["3-Modal ResNet"]["time_s"] = round(time.time() - t0, 1)

    # ── Print results ──
    print()
    print("=" * 80)
    print("BASELINE COMPARISON: 7 Models on 150 Test Segments")
    print("=" * 80)
    print(f"{'Model':<18} {'Level':<12} {'MAPE(%)':<10} {'RMSE':<10} {'Max AE':<10} {'Time(s)':<10}")
    print("-" * 70)

    level_map = {
        "Heuristic": "Fallback",
        "GPR": "ML",
        "Random Forest": "ML",
        "SVR": "ML",
        "CNN": "DL",
        "RNN": "DL",
        "LSTM": "DL",
        "3-Modal ResNet": "SOTA",
    }
    for name in ["Heuristic", "SVR", "Random Forest", "GPR", "CNN", "RNN", "LSTM", "3-Modal ResNet"]:
        r = results[name]
        t = r.get("time_s", "-")
        print(f"{name:<18} {level_map[name]:<12} {r['MAPE_%']:<10} {r['RMSE']:<10} {r['Max_AE']:<10} {t}")

    # Best model
    best = min(results.items(), key=lambda x: x[1]["RMSE"])
    print(f"\nBest by RMSE: {best[0]} (RMSE={best[1]['RMSE']})")

    # Save
    out_path = Path("/tmp/batteryclaw-baseline-results.json")
    out_path.write_text(json.dumps(results, indent=2))
    print(f"Results saved to: {out_path}")

    # Also save predictions for further analysis
    preds = {
        "y_test": y_test.tolist(),
        "heuristic": y_pred_heuristic.tolist(),
        "gpr": y_pred_gpr.tolist(),
        "rf": y_pred_rf.tolist(),
        "svr": y_pred_svr.tolist(),
        "cnn": y_pred_cnn.tolist(),
        "rnn": y_pred_rnn.tolist(),
        "lstm": y_pred_lstm.tolist(),
        "resnet": y_pred_resnet.tolist(),
    }
    Path("/tmp/batteryclaw-predictions.json").write_text(json.dumps(preds))


if __name__ == "__main__":
    main()
