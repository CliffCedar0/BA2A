#!/usr/bin/env python
"""Collect per-model source/cross timing in isolated subprocesses.

Each model is executed in its own Python process to avoid runtime conflicts
between XGBoost/OpenMP and subsequent torch models.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

os.environ.setdefault("BATTERYCLAW_LLM_BACKEND", "openai")
os.environ.setdefault("BATTERYCLAW_LLM_MODEL", "qwen2.5:7b")
os.environ.setdefault("OPENAI_API_KEY", "ollama")
os.environ.setdefault("OPENAI_BASE_URL", "http://localhost:11434/v1")
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("VECLIB_MAXIMUM_THREADS", "1")
os.environ.setdefault("NUMEXPR_NUM_THREADS", "1")
os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")

from sklearn.svm import SVR
from sklearn.ensemble import RandomForestRegressor, GradientBoostingRegressor
from sklearn.gaussian_process import GaussianProcessRegressor
from sklearn.gaussian_process.kernels import RBF, ConstantKernel, WhiteKernel
from xgboost import XGBRegressor

from timed_full_benchmark import (
    build_cnn,
    build_lstm,
    build_mm,
    build_resnet,
    build_rnn,
    feat_select,
    load_liu,
    load_lu,
    metrics,
    pred_sk,
    pred_torch,
    time_audit,
    train_saber,
    train_sk,
    train_torch,
)

MODELS = [
    {
        "name": "SVR",
        "framework": "Standalone",
        "kind": "sk",
        "cls": SVR,
        "params": {"kernel": "rbf", "C": 50, "epsilon": 0.002},
    },
    {
        "name": "Random Forest",
        "framework": "Standalone",
        "kind": "sk",
        "cls": RandomForestRegressor,
        "params": {"n_estimators": 500, "max_depth": 12, "min_samples_leaf": 2, "random_state": 42, "n_jobs": 1},
    },
    {
        "name": "GPR",
        "framework": "Standalone",
        "kind": "sk",
        "cls": GaussianProcessRegressor,
        "params": {"kernel": ConstantKernel(1.0) * RBF(1.0) + WhiteKernel(0.01), "n_restarts_optimizer": 3, "alpha": 1e-6},
    },
    {
        "name": "CNN",
        "framework": "Standalone",
        "kind": "torch",
        "builder": build_cnn,
        "epochs": 200,
    },
    {
        "name": "RNN",
        "framework": "Standalone",
        "kind": "torch",
        "builder": build_rnn,
        "epochs": 200,
    },
    {
        "name": "LSTM",
        "framework": "Standalone",
        "kind": "torch",
        "builder": build_lstm,
        "epochs": 200,
    },
    {
        "name": "3-Modal ResNet",
        "framework": "Standalone",
        "kind": "torch",
        "builder": build_resnet,
        "epochs": 300,
    },
    {
        "name": "Multi-modal (Liu)",
        "framework": "Standalone",
        "kind": "torch",
        "builder": build_mm,
        "epochs": 200,
    },
    {
        "name": "SVR (SABER)",
        "framework": "SABER (ours)",
        "kind": "saber",
        "cls": SVR,
        "params": {"kernel": "rbf", "C": 50, "epsilon": 0.002},
    },
    {
        "name": "RF (SABER)",
        "framework": "SABER (ours)",
        "kind": "saber",
        "cls": RandomForestRegressor,
        "params": {"n_estimators": 500, "max_depth": 12, "min_samples_leaf": 2, "random_state": 42, "n_jobs": 1},
    },
    {
        "name": "GB (SABER)",
        "framework": "SABER (ours)",
        "kind": "saber",
        "cls": GradientBoostingRegressor,
        "params": {"n_estimators": 500, "max_depth": 4, "learning_rate": 0.03, "min_samples_leaf": 3, "random_state": 42},
    },
    {
        "name": "GPR (SABER)",
        "framework": "SABER (ours)",
        "kind": "saber",
        "cls": GaussianProcessRegressor,
        "params": {"kernel": ConstantKernel(1.0) * RBF(1.0) + WhiteKernel(0.01), "n_restarts_optimizer": 3, "alpha": 1e-6},
    },
    {
        "name": "XGBoost",
        "framework": "Standalone",
        "kind": "sk",
        "cls": XGBRegressor,
        "params": {
            "n_estimators": 500,
            "max_depth": 6,
            "learning_rate": 0.03,
            "subsample": 0.8,
            "colsample_bytree": 0.8,
            "random_state": 42,
            "verbosity": 0,
            "n_jobs": 1,
        },
    },
    {
        "name": "XGB (SABER)",
        "framework": "SABER (ours)",
        "kind": "saber",
        "cls": XGBRegressor,
        "params": {
            "n_estimators": 500,
            "max_depth": 6,
            "learning_rate": 0.03,
            "subsample": 0.8,
            "colsample_bytree": 0.8,
            "random_state": 42,
            "verbosity": 0,
            "n_jobs": 1,
        },
    },
]


def spec_by_name(name: str) -> dict:
    for spec in MODELS:
        if spec["name"] == name:
            return spec
    raise KeyError(name)


def run_single_model(name: str, sample_limit: int | None = None) -> dict:
    spec = spec_by_name(name)
    Xh, Xr, Xm, y, tr, va, te, _ = load_lu(sample_limit)
    Xlr, Xlm = load_liu()
    Xlh = np.hstack([Xlr, Xlm])
    sel = feat_select(Xh[tr], y[tr])

    if spec["kind"] == "sk":
        import time
        t0 = time.time()
        model, scaler = train_sk(spec["cls"], Xr[tr], y[tr], **spec["params"])
        train_s = time.time() - t0
        t0 = time.time()
        src_pred = pred_sk(model, scaler, Xr[te])
        src_predict_s = time.time() - t0
        mt = metrics(y[te], src_pred)
        t0 = time.time()
        cross_pred = pred_sk(model, scaler, Xlr)
        cross_predict_s = time.time() - t0
    elif spec["kind"] == "torch":
        import time
        t0 = time.time()
        models, scaler = train_torch(spec["builder"], Xr[tr], y[tr], ep=spec["epochs"])
        train_s = time.time() - t0
        t0 = time.time()
        src_pred = pred_torch(models, scaler, Xr[te])
        src_predict_s = time.time() - t0
        mt = metrics(y[te], src_pred)
        t0 = time.time()
        cross_pred = pred_torch(models, scaler, Xlr)
        cross_predict_s = time.time() - t0
    else:
        import time
        t0 = time.time()
        predict_fn, train_s_inner = train_saber(
            spec["cls"],
            Xh[tr], Xh[va],
            Xr[tr], Xr[va],
            Xm[tr], Xm[va],
            y[tr], y[va],
            sel,
            **spec["params"],
        )
        train_s = time.time() - t0 if train_s_inner is None else train_s_inner
        t0 = time.time()
        src_pred = predict_fn(Xh[te], Xr[te], Xm[te])
        src_predict_s = time.time() - t0
        mt = metrics(y[te], src_pred)
        t0 = time.time()
        cross_pred = predict_fn(Xlh, Xlr, Xlm)
        cross_predict_s = time.time() - t0

    audit_per_report_s = time_audit(1) if "(SABER)" in name else None
    return {
        "name": name,
        "fw": spec["framework"],
        "train_s": round(float(train_s), 3),
        "src_predict_s": round(float(src_predict_s), 4),
        "src_mape": round(float(mt["mape"]), 4),
        "src_rmse": round(float(mt["rmse"]), 6),
        "cross_predict_s": round(float(cross_predict_s), 4),
        "cross_mean": round(float(np.mean(cross_pred)), 4),
        "cross_std": round(float(np.std(cross_pred)), 4),
        "cross_collapse": bool(float(np.std(cross_pred)) < 0.001),
        "audit_per_report_s": None if audit_per_report_s is None else round(float(audit_per_report_s), 2),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--single-model", dest="single_model")
    parser.add_argument("--n", type=int)
    parser.add_argument("--output-dir")
    args = parser.parse_args()

    if args.single_model:
        result = run_single_model(args.single_model, sample_limit=args.n)
        sys.stdout.write(json.dumps(result))
        return

    out_dir = Path(args.output_dir).resolve() if args.output_dir else (ROOT / "results" / "timing")
    out_dir.mkdir(parents=True, exist_ok=True)
    results = []
    for spec in MODELS:
        print(f"[timing] {spec['name']}...", flush=True)
        cmd = [sys.executable, __file__, "--single-model", spec["name"]]
        if args.n is not None:
            cmd.extend(["--n", str(args.n)])
        cp = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            env=os.environ.copy(),
        )
        if cp.returncode != 0:
            raise RuntimeError(f"Failed on {spec['name']}: rc={cp.returncode}\nSTDOUT:\n{cp.stdout}\nSTDERR:\n{cp.stderr}")
        results.append(json.loads(cp.stdout))

    payload = {"models": results}
    (out_dir / "full_timing.json").write_text(json.dumps(payload, indent=2))
    print(f"Saved to {out_dir / 'full_timing.json'}")


if __name__ == "__main__":
    main()
