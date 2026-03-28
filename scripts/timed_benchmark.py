#!/usr/bin/env python
"""Timed benchmark: runs source + cross-dataset with per-model timing.

Records for each model:
  - train_time_s
  - predict_time_s (on test set)
  - llm_audit_time_s (per report)
  - total_time_s

Saves timing tables to results/timing/
"""
from __future__ import annotations
import json, os, sys, time, random, pickle, glob
from pathlib import Path
from collections import defaultdict
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
os.environ.setdefault("BATTERYCLAW_LLM_BACKEND", "openai")
os.environ.setdefault("BATTERYCLAW_LLM_MODEL", "qwen2.5:7b")
os.environ.setdefault("OPENAI_API_KEY", "ollama")
os.environ.setdefault("OPENAI_BASE_URL", "http://localhost:11434/v1")

# ── Data loading (reuse from a2a_vs_standalone script) ──
DATA_DIR = Path("/Users/cliffcedar/Desktop/code/data/battery_dataset1.tar/battery_dataset1/data")
LABEL_CSV = Path("/Users/cliffcedar/Desktop/code/data/battery_dataset1.tar/battery_dataset1/label/label.csv")
LIU_CSV = Path("/Users/cliffcedar/Desktop/code/data/vin93.csv")

def load_pkl(fp):
    with open(fp, "rb") as f:
        objs = []
        try:
            while True:
                objs.append(pickle.load(f))
        except EOFError:
            pass
    return objs[3][0], dict(objs[3][1])

def extract_features(arr, meta, max_mileage):
    soc = arr[:, 2]; v_pack = arr[:, 0]; v_max = arr[:, 3]; v_min = arr[:, 4]
    i_charge = np.abs(arr[:, 1]); t_max = arr[:, 5]; t_min = arr[:, 6]; rt = arr[:, 7]
    mileage = float(meta.get("mileage", 0))
    dt = np.diff(rt)
    charge_ah = float(i_charge[:-1].dot(dt) / 3600)
    raw = np.array([
        float(rt[-1] - rt[0]), float(soc[0]), float(soc[-1]), float(soc[-1] - soc[0]),
        mileage, float(i_charge.mean()), float(i_charge.max()),
        float(v_pack.mean() * 22), float(v_pack.max() * 22), float(v_pack.mean()),
        float(v_max.max() - v_min.min()), float((t_max + t_min).mean() / 2),
        float(t_max.max() - t_min.min()), float((v_max - v_min).max()), charge_ah,
    ])
    # Mechanistic features
    mech = np.array([
        charge_ah / max(mileage, 1) * 1000,  # capacity_decay_rate
        float((v_max - v_min).max()) / max(float(i_charge.mean()), 0.01),  # resistance_proxy
        float(np.polyfit(soc[soc > 0][:10], v_pack[soc > 0][:10], 1)[0]) if (soc > 0).sum() >= 10 else 0.0,
        float(np.polyfit(range(min(4, len(v_pack))), v_pack[:min(4, len(v_pack))], 1)[0]) if len(v_pack) >= 2 else 0.0,
        float(v_pack.std()),
        float(np.percentile(np.abs(np.diff(charge_ah * np.ones(len(v_pack)))), 95)) if len(v_pack) > 1 else 0.0,
    ])
    imbalance = float((v_max - v_min).max())
    label_val = int(meta.get("label", 0)) if "label" in meta else 0
    soh = max(0.5, min(1.0,
        1.0 - (mileage / max(max_mileage, 1)) * 0.15
        - min(imbalance, 0.2) * 1.5
        - label_val * 0.10
        + min(charge_ah, 5) / 5 * 0.05
    ))
    return raw, mech, soh, int(meta["car"])

def load_lu_dataset(n=1000):
    labels = pd.read_csv(LABEL_CSV)
    label_map = dict(zip(labels["car"], labels["label"]))
    pkls = sorted(DATA_DIR.glob("*.pkl"), key=lambda x: int(x.stem))
    random.seed(42)
    indices = sorted(random.sample(range(len(pkls)), n))
    # First pass: mileages
    metas = []
    for idx in indices:
        _, m = load_pkl(str(pkls[idx]))
        m["label"] = label_map.get(int(m["car"]), 0)
        metas.append(m)
    all_mileages = [float(m.get("mileage", 0)) for m in metas]
    # Vehicle-disjoint split
    cars = sorted(set(int(m["car"]) for m in metas))
    random.seed(42)
    random.shuffle(cars)
    n_train = int(len(cars) * 0.7)
    n_val = int(len(cars) * 0.15)
    train_cars = set(cars[:n_train])
    val_cars = set(cars[n_train:n_train+n_val])
    test_cars = set(cars[n_train+n_val:])
    train_mileages = [all_mileages[i] for i, m in enumerate(metas) if int(m["car"]) in train_cars]
    max_mileage = max(train_mileages) if train_mileages else 1.0
    # Extract
    X_raw_all, X_mech_all, y_all, car_all = [], [], [], []
    for i, idx in enumerate(indices):
        arr, _ = load_pkl(str(pkls[idx]))
        metas[i]["label"] = label_map.get(int(metas[i]["car"]), 0)
        raw, mech, soh, car = extract_features(arr, metas[i], max_mileage)
        X_raw_all.append(raw); X_mech_all.append(mech); y_all.append(soh); car_all.append(car)
    X_raw = np.array(X_raw_all); X_mech = np.array(X_mech_all); y = np.array(y_all); cars_arr = np.array(car_all)
    X_hybrid = np.hstack([X_raw, X_mech])
    # Split
    train_mask = np.array([c in train_cars for c in cars_arr])
    val_mask = np.array([c in val_cars for c in cars_arr])
    test_mask = np.array([c in test_cars for c in cars_arr])
    return {
        "X_hybrid": X_hybrid, "X_raw": X_raw, "X_mech": X_mech, "y": y,
        "train": train_mask, "val": val_mask, "test": test_mask,
        "max_mileage": max_mileage,
        "n_train_vehicles": len(train_cars), "n_test_vehicles": len(test_cars),
    }

# ── Models ──
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVR
from sklearn.ensemble import RandomForestRegressor, GradientBoostingRegressor
from sklearn.gaussian_process import GaussianProcessRegressor
from sklearn.gaussian_process.kernels import RBF, ConstantKernel, WhiteKernel
from sklearn.linear_model import Ridge
from xgboost import XGBRegressor
import torch, torch.nn as nn

def train_and_time_sklearn(name, cls, X_tr, y_tr, X_te, y_te, **kw):
    scaler = StandardScaler()
    X_tr_s = scaler.fit_transform(X_tr)
    X_te_s = scaler.transform(X_te)
    t0 = time.time()
    model = cls(**kw)
    model.fit(X_tr_s, y_tr)
    train_time = time.time() - t0
    t0 = time.time()
    pred = model.predict(X_te_s).clip(0.5, 1.0)
    predict_time = time.time() - t0
    ae = np.abs(pred - y_te)
    mape = float(np.mean(ae / np.maximum(y_te, 1e-6))) * 100
    rmse = float(np.sqrt(np.mean(ae**2)))
    max_ae = float(ae.max())
    return {"name": name, "mape": mape, "rmse": rmse, "max_ae": max_ae,
            "train_s": round(train_time, 3), "predict_s": round(predict_time, 4),
            "model": model, "scaler": scaler}

def build_cnn(n_feat):
    return nn.Sequential(
        nn.Unflatten(1, (1, n_feat)), nn.Conv1d(1, 32, 3, padding=1), nn.ReLU(), nn.BatchNorm1d(32),
        nn.Conv1d(32, 64, 3, padding=1), nn.ReLU(), nn.BatchNorm1d(64),
        nn.AdaptiveAvgPool1d(1), nn.Flatten(), nn.Linear(64, 32), nn.ReLU(), nn.Dropout(0.2), nn.Linear(32, 1))

def build_rnn(n_feat):
    class RNN(nn.Module):
        def __init__(self):
            super().__init__()
            self.rnn = nn.RNN(1, 64, batch_first=True, num_layers=2, dropout=0.1)
            self.fc = nn.Sequential(nn.Linear(64, 32), nn.ReLU(), nn.Linear(32, 1))
        def forward(self, x):
            x = x.unsqueeze(-1); _, h = self.rnn(x); return self.fc(h[-1])
    return RNN()

def build_lstm(n_feat):
    class LSTM(nn.Module):
        def __init__(self):
            super().__init__()
            self.lstm = nn.LSTM(1, 64, batch_first=True, num_layers=2, dropout=0.1)
            self.fc = nn.Sequential(nn.Linear(64, 32), nn.ReLU(), nn.Linear(32, 1))
        def forward(self, x):
            x = x.unsqueeze(-1); _, (h, _) = self.lstm(x); return self.fc(h[-1])
    return LSTM()

def build_resnet(n_feat):
    class ResBlock(nn.Module):
        def __init__(self, d):
            super().__init__(); self.net = nn.Sequential(nn.Linear(d,d), nn.ReLU(), nn.Linear(d,d)); self.act = nn.ReLU()
        def forward(self, x): return self.act(self.net(x) + x)
    class ResNet3M(nn.Module):
        def __init__(self):
            super().__init__()
            self.a = nn.Sequential(nn.Linear(n_feat, 64), nn.ReLU(), ResBlock(64), ResBlock(64))
            self.b = nn.Sequential(nn.Linear(n_feat, 32), nn.ReLU(), ResBlock(32))
            self.c = nn.Sequential(nn.Linear(n_feat, 32), nn.ReLU(), ResBlock(32))
            self.fusion = nn.Sequential(nn.Linear(128, 64), nn.ReLU(), nn.Dropout(0.2), nn.Linear(64, 1))
        def forward(self, x): return self.fusion(torch.cat([self.a(x), self.b(x), self.c(x)], dim=-1))
    return ResNet3M()

def build_multimodal(n_feat):
    class MM(nn.Module):
        def __init__(self):
            super().__init__()
            self.v = nn.Sequential(nn.Linear(n_feat, 64), nn.ReLU(), nn.Linear(64, 32), nn.ReLU())
            self.i = nn.Sequential(nn.Linear(n_feat, 32), nn.ReLU(), nn.Linear(32, 16), nn.ReLU())
            self.t = nn.Sequential(nn.Linear(n_feat, 32), nn.ReLU(), nn.Linear(32, 16), nn.ReLU())
            self.fuse = nn.Sequential(nn.Linear(64, 32), nn.ReLU(), nn.Dropout(0.2), nn.Linear(32, 1))
        def forward(self, x): return self.fuse(torch.cat([self.v(x), self.i(x), self.t(x)], dim=-1))
    return MM()

def train_and_time_torch(name, build_fn, X_tr, y_tr, X_te, y_te, epochs=200, n_ens=3, lr=1e-3):
    scaler = StandardScaler()
    X_tr_s = scaler.fit_transform(X_tr); X_te_s = scaler.transform(X_te)
    models = []
    t0 = time.time()
    for seed in range(n_ens):
        torch.manual_seed(seed); np.random.seed(seed)
        m = build_fn(X_tr.shape[1])
        opt = torch.optim.Adam(m.parameters(), lr=lr, weight_decay=1e-4)
        loss_fn = nn.MSELoss()
        Xt = torch.tensor(X_tr_s, dtype=torch.float32)
        yt = torch.tensor(y_tr, dtype=torch.float32).unsqueeze(-1)
        m.train()
        for _ in range(epochs):
            opt.zero_grad(); loss_fn(m(Xt), yt).backward(); opt.step()
        models.append(m)
    train_time = time.time() - t0
    t0 = time.time()
    Xte = torch.tensor(X_te_s, dtype=torch.float32)
    preds = []
    for m in models:
        m.eval()
        with torch.no_grad(): preds.append(m(Xte).squeeze(-1).numpy())
    pred = np.mean(preds, axis=0).clip(0.5, 1.0)
    predict_time = time.time() - t0
    ae = np.abs(pred - y_te)
    return {"name": name, "mape": float(np.mean(ae / np.maximum(y_te, 1e-6))) * 100,
            "rmse": float(np.sqrt(np.mean(ae**2))), "max_ae": float(ae.max()),
            "train_s": round(train_time, 3), "predict_s": round(predict_time, 4)}

def feature_select(X, y, threshold=0.005):
    rf = RandomForestRegressor(n_estimators=200, max_depth=8, random_state=42)
    sc = StandardScaler(); rf.fit(sc.fit_transform(X), y)
    mask = rf.feature_importances_ >= threshold
    return mask

def train_saber_timed(name, backbone_cls, X_hybrid_tr, X_hybrid_val, X_hybrid_te,
                     X_raw_tr, X_raw_val, X_raw_te,
                     X_mech_tr, X_mech_val, X_mech_te,
                     y_tr, y_val, y_te, sel_mask, **kw):
    X_sel_tr = X_hybrid_tr[:, sel_mask]
    X_sel_val = X_hybrid_val[:, sel_mask]
    X_sel_te = X_hybrid_te[:, sel_mask]
    t0_total = time.time()
    # Head A: Prior
    t0 = time.time()
    prior_sc = StandardScaler(); Xm_tr = prior_sc.fit_transform(X_mech_tr)
    prior_model = Ridge(alpha=1.0); prior_model.fit(Xm_tr, y_tr)
    prior_train_t = time.time() - t0
    prior_tr = prior_model.predict(Xm_tr)
    prior_val = prior_model.predict(prior_sc.transform(X_mech_val))
    # Head B: Tabular
    t0 = time.time()
    tab_sc = StandardScaler(); Xs_tr = tab_sc.fit_transform(X_sel_tr)
    tab_model = backbone_cls(**kw); tab_model.fit(Xs_tr, y_tr)
    tab_train_t = time.time() - t0
    tab_tr = tab_model.predict(Xs_tr)
    tab_val = tab_model.predict(tab_sc.transform(X_sel_val))
    # Head C: Sequence
    t0 = time.time()
    seq_sc = StandardScaler(); Xr_tr = seq_sc.fit_transform(X_raw_tr)
    torch.manual_seed(42)
    seq_model = nn.Sequential(
        nn.Unflatten(1, (1, 15)), nn.Conv1d(1, 16, 3, padding=1), nn.ReLU(),
        nn.AdaptiveAvgPool1d(1), nn.Flatten(), nn.Linear(16, 1))
    opt = torch.optim.Adam(seq_model.parameters(), lr=1e-3)
    Xt = torch.tensor(Xr_tr, dtype=torch.float32)
    yt = torch.tensor(y_tr - prior_tr, dtype=torch.float32).unsqueeze(-1)
    seq_model.train()
    for _ in range(100):
        opt.zero_grad(); nn.MSELoss()(seq_model(Xt), yt).backward(); opt.step()
    seq_train_t = time.time() - t0
    seq_model.eval()
    with torch.no_grad():
        seq_val = prior_val + seq_model(torch.tensor(seq_sc.transform(X_raw_val), dtype=torch.float32)).squeeze(-1).numpy()
    # Blender
    t0 = time.time()
    blend_X_val = np.column_stack([prior_val, tab_val, seq_val])
    blend_sc = StandardScaler(); blend_X_val_s = blend_sc.fit_transform(blend_X_val)
    blender = Ridge(alpha=1.0); blender.fit(blend_X_val_s, y_val)
    blend_train_t = time.time() - t0
    total_train = prior_train_t + tab_train_t + seq_train_t + blend_train_t
    # Predict
    t0 = time.time()
    prior_te = prior_model.predict(prior_sc.transform(X_mech_te))
    tab_te = tab_model.predict(tab_sc.transform(X_sel_te))
    with torch.no_grad():
        seq_te = prior_te + seq_model(torch.tensor(seq_sc.transform(X_raw_te), dtype=torch.float32)).squeeze(-1).numpy()
    blend_X_te = np.column_stack([prior_te, tab_te, seq_te])
    pred = blender.predict(blend_sc.transform(blend_X_te)).clip(0.5, 1.0)
    predict_time = time.time() - t0
    ae = np.abs(pred - y_te)
    return {
        "name": name, "mape": float(np.mean(ae / np.maximum(y_te, 1e-6))) * 100,
        "rmse": float(np.sqrt(np.mean(ae**2))), "max_ae": float(ae.max()),
        "train_s": round(total_train, 3),
        "train_detail": {"prior": round(prior_train_t, 3), "tabular": round(tab_train_t, 3),
                         "sequence": round(seq_train_t, 3), "blender": round(blend_train_t, 3)},
        "predict_s": round(predict_time, 4),
    }


def train_lstm_saber_timed(name, X_hybrid_tr, X_hybrid_val, X_hybrid_te,
                          X_raw_tr, X_raw_val, X_raw_te,
                          X_mech_tr, X_mech_val, X_mech_te,
                          y_tr, y_val, y_te, sel_mask, epochs=300, n_ens=5):
    X_sel_tr = X_hybrid_tr[:, sel_mask]
    X_sel_val = X_hybrid_val[:, sel_mask]
    X_sel_te = X_hybrid_te[:, sel_mask]

    # Head A: Prior
    t0 = time.time()
    prior_sc = StandardScaler()
    Xm_tr = prior_sc.fit_transform(X_mech_tr)
    prior_model = Ridge(alpha=1.0)
    prior_model.fit(Xm_tr, y_tr)
    prior_train_t = time.time() - t0
    prior_tr = prior_model.predict(Xm_tr)
    prior_val = prior_model.predict(prior_sc.transform(X_mech_val))

    # Head B: LSTM tabular backbone
    t0 = time.time()
    tab_sc = StandardScaler()
    Xs_tr = tab_sc.fit_transform(X_sel_tr)
    lstm_models = []
    Xt = torch.tensor(Xs_tr, dtype=torch.float32)
    yt = torch.tensor(y_tr, dtype=torch.float32).unsqueeze(-1)
    for seed in range(n_ens):
        torch.manual_seed(seed)
        np.random.seed(seed)
        model = build_lstm(X_sel_tr.shape[1])
        opt = torch.optim.Adam(model.parameters(), lr=1e-3, weight_decay=1e-4)
        model.train()
        for _ in range(epochs):
            opt.zero_grad()
            nn.MSELoss()(model(Xt), yt).backward()
            opt.step()
        lstm_models.append(model)
    tab_train_t = time.time() - t0

    def _pred_lstm(X_scaled):
        x_tensor = torch.tensor(X_scaled, dtype=torch.float32)
        preds = []
        for model in lstm_models:
            model.eval()
            with torch.no_grad():
                preds.append(model(x_tensor).squeeze(-1).numpy())
        return np.mean(preds, axis=0).clip(0.5, 1.0)

    tab_tr = _pred_lstm(Xs_tr)
    tab_val = _pred_lstm(tab_sc.transform(X_sel_val))

    # Head C: Sequence residual
    t0 = time.time()
    seq_sc = StandardScaler()
    Xr_tr = seq_sc.fit_transform(X_raw_tr)
    seq_model = nn.Sequential(
        nn.Unflatten(1, (1, 15)), nn.Conv1d(1, 16, 3, padding=1), nn.ReLU(),
        nn.AdaptiveAvgPool1d(1), nn.Flatten(), nn.Linear(16, 1))
    opt = torch.optim.Adam(seq_model.parameters(), lr=1e-3)
    Xt_seq = torch.tensor(Xr_tr, dtype=torch.float32)
    yt_seq = torch.tensor(y_tr - prior_tr, dtype=torch.float32).unsqueeze(-1)
    seq_model.train()
    for _ in range(100):
        opt.zero_grad()
        nn.MSELoss()(seq_model(Xt_seq), yt_seq).backward()
        opt.step()
    seq_train_t = time.time() - t0
    seq_model.eval()
    with torch.no_grad():
        seq_val = prior_val + seq_model(torch.tensor(seq_sc.transform(X_raw_val), dtype=torch.float32)).squeeze(-1).numpy()

    # Blender
    t0 = time.time()
    blend_X_val = np.column_stack([prior_val, tab_val, seq_val])
    blend_sc = StandardScaler()
    blend_X_val_s = blend_sc.fit_transform(blend_X_val)
    blender = Ridge(alpha=1.0)
    blender.fit(blend_X_val_s, y_val)
    blend_train_t = time.time() - t0
    total_train = prior_train_t + tab_train_t + seq_train_t + blend_train_t

    # Predict
    t0 = time.time()
    prior_te = prior_model.predict(prior_sc.transform(X_mech_te))
    tab_te = _pred_lstm(tab_sc.transform(X_sel_te))
    with torch.no_grad():
        seq_te = prior_te + seq_model(torch.tensor(seq_sc.transform(X_raw_te), dtype=torch.float32)).squeeze(-1).numpy()
    blend_X_te = np.column_stack([prior_te, tab_te, seq_te])
    pred = blender.predict(blend_sc.transform(blend_X_te)).clip(0.5, 1.0)
    predict_time = time.time() - t0
    ae = np.abs(pred - y_te)
    return {
        "name": name,
        "mape": float(np.mean(ae / np.maximum(y_te, 1e-6))) * 100,
        "rmse": float(np.sqrt(np.mean(ae**2))),
        "max_ae": float(ae.max()),
        "train_s": round(total_train, 3),
        "train_detail": {
            "prior": round(prior_train_t, 3),
            "tabular": round(tab_train_t, 3),
            "sequence": round(seq_train_t, 3),
            "blender": round(blend_train_t, 3),
        },
        "predict_s": round(predict_time, 4),
    }

def time_llm_audit(evidence_pkg, n_reports=5):
    """Time a single LLM audit call."""
    try:
        from batteryclaw.audit_agent import run_audit_agent
        t0 = time.time()
        report = run_audit_agent(evidence_pkg, "ok")
        elapsed = time.time() - t0
        return elapsed, True
    except Exception as e:
        return 0.0, False

def main():
    print("=" * 100)
    print("TIMED BENCHMARK — Per-Model Training / Prediction / LLM Audit Times")
    print("=" * 100)

    # Load data
    t0_load = time.time()
    print("\n[1/4] Loading 1000 Lu segments...")
    d = load_lu_dataset(1000)
    X_h, X_r, X_m, y = d["X_hybrid"], d["X_raw"], d["X_mech"], d["y"]
    tr, va, te = d["train"], d["val"], d["test"]
    load_time = time.time() - t0_load
    print(f"  Loaded in {load_time:.1f}s — {tr.sum()} train / {va.sum()} val / {te.sum()} test")

    # Feature selection
    t0_fs = time.time()
    sel_mask = feature_select(X_h[tr], y[tr])
    fs_time = time.time() - t0_fs
    n_sel = sel_mask.sum()
    print(f"  Feature selection: {n_sel}/21 in {fs_time:.2f}s")

    # ── Train & time all standalone models ──
    print("\n[2/4] Training & timing all models...")
    results = []

    # Standalone sklearn (leave XGBoost for last to avoid xgboost -> torch runtime conflicts)
    for name, cls, kw in [
        ("SVR", SVR, {"kernel": "rbf", "C": 50, "epsilon": 0.002}),
        ("Random Forest", RandomForestRegressor, {"n_estimators": 500, "max_depth": 12, "min_samples_leaf": 2, "random_state": 42}),
        ("GPR", GaussianProcessRegressor, {"kernel": ConstantKernel(1.0)*RBF(1.0)+WhiteKernel(0.01), "n_restarts_optimizer": 3, "alpha": 1e-6}),
    ]:
        r = train_and_time_sklearn(name, cls, X_r[tr], y[tr], X_r[te], y[te], **kw)
        results.append(r)
        print(f"  {name:<25} train={r['train_s']:.3f}s  predict={r['predict_s']:.4f}s  MAPE={r['mape']:.4f}%  RMSE={r['rmse']:.6f}")

    # Standalone torch
    for name, build_fn, ep in [
        ("CNN", build_cnn, 200), ("RNN", build_rnn, 200), ("LSTM", build_lstm, 200),
        ("3-Modal ResNet", build_resnet, 300), ("Multi-modal (Liu)", build_multimodal, 200),
    ]:
        r = train_and_time_torch(name, build_fn, X_r[tr], y[tr], X_r[te], y[te], epochs=ep)
        results.append(r)
        print(f"  {name:<25} train={r['train_s']:.3f}s  predict={r['predict_s']:.4f}s  MAPE={r['mape']:.4f}%  RMSE={r['rmse']:.6f}")

    # SABER models
    saber_configs = [
        ("SVR (SABER)", SVR, {"kernel": "rbf", "C": 50, "epsilon": 0.002}),
        ("RF (SABER)", RandomForestRegressor, {"n_estimators": 500, "max_depth": 12, "min_samples_leaf": 2, "random_state": 42}),
        ("GB (SABER)", GradientBoostingRegressor, {"n_estimators": 500, "max_depth": 4, "learning_rate": 0.03, "min_samples_leaf": 3, "random_state": 42}),
        ("GPR (SABER)", GaussianProcessRegressor, {"kernel": ConstantKernel(1.0)*RBF(1.0)+WhiteKernel(0.01), "n_restarts_optimizer": 3, "alpha": 1e-6}),
        ("LSTM (SABER)", None, None),
        ("XGB (SABER)", XGBRegressor, {"n_estimators": 500, "max_depth": 6, "learning_rate": 0.03, "subsample": 0.8, "colsample_bytree": 0.8, "random_state": 42, "n_jobs": 1}),
    ]
    for name, cls, kw in saber_configs:
        if name == "LSTM (SABER)":
            r = train_lstm_saber_timed(
                name,
                X_h[tr], X_h[va], X_h[te],
                X_r[tr], X_r[va], X_r[te],
                X_m[tr], X_m[va], X_m[te],
                y[tr], y[va], y[te], sel_mask,
            )
        else:
            r = train_saber_timed(name, cls,
                                X_h[tr], X_h[va], X_h[te],
                                X_r[tr], X_r[va], X_r[te],
                                X_m[tr], X_m[va], X_m[te],
                                y[tr], y[va], y[te], sel_mask, **kw)
        results.append(r)
        td = r.get("train_detail", {})
        print(f"  {name:<25} train={r['train_s']:.3f}s (prior={td.get('prior',0):.3f} tab={td.get('tabular',0):.3f} seq={td.get('sequence',0):.3f} blend={td.get('blender',0):.3f})  predict={r['predict_s']:.4f}s  MAPE={r['mape']:.4f}%  RMSE={r['rmse']:.6f}")

    xgb_r = train_and_time_sklearn(
        "XGBoost", XGBRegressor, X_r[tr], y[tr], X_r[te], y[te],
        n_estimators=500, max_depth=6, learning_rate=0.03, subsample=0.8,
        colsample_bytree=0.8, random_state=42, n_jobs=1,
    )
    results.append(xgb_r)
    print(f"  {'XGBoost':<25} train={xgb_r['train_s']:.3f}s  predict={xgb_r['predict_s']:.4f}s  MAPE={xgb_r['mape']:.4f}%  RMSE={xgb_r['rmse']:.6f}")

    # ── LLM Audit timing ──
    print("\n[3/4] LLM Audit timing (2 reports per SABER model)...")
    audit_times = {}
    for r in results:
        name = r["name"]
        if "(SABER)" not in name:
            audit_times[name] = {"per_report_s": "N/A", "n_reports": 0}
            continue
        # Build a minimal evidence package for timing
        ep = {
            "schema_version": "batteryclaw-evidence-v1",
            "algorithm_family": name.split(" ")[0].lower(),
            "capacity_soh": 0.92, "energy_soh": 0.89,
            "prediction_interval": [0.88, 0.96],
            "health_grade": "A", "risk_label": "LOW",
            "present_state_confidence": "HIGH",
            "attribution_confidence": "MEDIUM",
            "prognosis_confidence": "LOW",
            "aleatoric_uncertainty": 0.01, "epistemic_uncertainty": 0.02,
            "data_quality_score": 0.85,
            "physical_attribution": [{"rank": 1, "feature": "odometer_end_km", "importance": 0.35, "description": "High mileage"}],
            "dominant_attributed_feature": {"feature_name": "odometer_end_km", "sensitivity_effect_on_soh": -0.05,
                                           "attribution_rank": 1, "attribution_confidence": 0.8,
                                           "dominant_drivers": [{"feature": "odometer_end_km", "effect": -0.05}]},
            "soh_change_event": {"previous_soh": 0.91, "current_soh": 0.92, "delta_capacity_soh": 0.01},
            "quality_flags": [], "triggered_thresholds": [],
            "metadata_availability": {"bms_software_version": "unavailable", "balancing_state": "unavailable"},
            "protocol_binding": {"protocol_id": "CC-CV_25C_20-80SOC", "voltage_window": "[3.7, 4.2] V",
                                "temperature_band": "[15, 35] C", "observed_peak_temperature": 28.0,
                                "applicability_status": "In Protocol"},
            "input_segment_metadata": {"vehicle_id": "car_1", "assessment_timestamp": "2026-03-27T10:00:00"},
            "mechanism_model_outputs": {"internal_resistance_mohm": 0.5, "capacity_fade_rate_pct_per_10kkm": -0.68,
                                       "energy_computed_wh": 3500, "energy_nominal_wh": 3700},
            "future_band": {"projected_soh_range": [0.88, 0.93], "projection_horizon": "next 10 charging events"},
        }
        times = []
        for i in range(2):
            t, ok = time_llm_audit(ep)
            if ok:
                times.append(t)
                print(f"    {name} report {i+1}: {t:.2f}s")
        avg = np.mean(times) if times else 0
        audit_times[name] = {"per_report_s": round(avg, 2), "n_reports": len(times)}

    # ── Print timing table ──
    print("\n" + "=" * 120)
    print("TIMING SUMMARY — Per-Model")
    print("=" * 120)
    print(f"{'Model':<25} {'Framework':<12} {'Train(s)':<12} {'Predict(s)':<12} {'Audit/rep(s)':<14} {'MAPE(%)':<10} {'RMSE':<10}")
    print("-" * 95)
    for r in results:
        name = r["name"]
        fw = "SABER (ours)" if "(SABER)" in name else "Standalone"
        audit_s = audit_times.get(name, {}).get("per_report_s", "N/A")
        audit_str = f"{audit_s}" if isinstance(audit_s, str) else f"{audit_s:.2f}"
        print(f"{name:<25} {fw:<12} {r['train_s']:<12.3f} {r['predict_s']:<12.4f} {audit_str:<14} {r['mape']:<10.4f} {r['rmse']:<10.6f}")

    # SABER train detail
    print("\n" + "=" * 100)
    print("SABER TRAIN DETAIL — 3-Head Breakdown")
    print("=" * 100)
    print(f"{'Model':<25} {'Prior(s)':<10} {'Tabular(s)':<12} {'Sequence(s)':<12} {'Blender(s)':<12} {'Total(s)':<10}")
    print("-" * 81)
    for r in results:
        td = r.get("train_detail")
        if td:
            print(f"{r['name']:<25} {td['prior']:<10.3f} {td['tabular']:<12.3f} {td['sequence']:<12.3f} {td['blender']:<12.3f} {r['train_s']:<10.3f}")

    # Save
    out_dir = Path("results/timing")
    out_dir.mkdir(parents=True, exist_ok=True)
    save_data = {
        "models": [{k: v for k, v in r.items() if k != "model" and k != "scaler"} for r in results],
        "audit_times": audit_times,
        "data_load_s": round(load_time, 2),
        "feature_selection_s": round(fs_time, 3),
        "total_s": round(time.time() - t0_load, 3),
    }
    (out_dir / "timing_results.json").write_text(json.dumps(save_data, indent=2))
    print(f"\nSaved to {out_dir}/timing_results.json")

if __name__ == "__main__":
    main()
