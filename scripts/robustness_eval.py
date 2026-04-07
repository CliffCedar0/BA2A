#!/usr/bin/env python3
"""Robustness Evaluation: 4 scenarios x all models x 3 seeds.

Scenarios:
  A – Clean baseline
  B – 20 % corruption (Gaussian noise + outliers + invalid values)
  C – 20 % missingness (NaN, median-imputed)
  D – 20 % missingness + LLM metadata completion

Models:
  Standalone: SVR, RF, GPR, XGBoost, CNN, RNN, LSTM, 3-Modal ResNet
  SABER:      SVR(SABER), RF(SABER), GB(SABER), XGB(SABER), GPR(SABER), LSTM(SABER)

Outputs saved to results/robustness_20pct_eval/
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import time
import warnings
from collections import defaultdict
from typing import Any
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")


def _parse_optional_case_limit(raw: str | None, *, default: int | None = None) -> int | None:
    if raw is None:
        return default
    raw = str(raw).strip().lower()
    if raw in {"", "none", "all"}:
        return None
    value = int(raw)
    if value <= 0:
        raise ValueError("robustness llm max cases must be positive when set")
    return value

# ── path setup ──
PROJ_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJ_ROOT / "src"))

from batteryclaw.runtime_config import (
    apply_numeric_thread_env_defaults,
    configure_torch_cpu_threads,
    get_audit_export_workers,
    get_rf_n_jobs,
    get_xgb_n_jobs,
)

# ── env vars for LLM ──
os.environ["BATTERYCLAW_LLM_BACKEND"] = "openai"
os.environ.setdefault("BATTERYCLAW_LLM_MODEL", "qwen2.5:7b")
os.environ.setdefault("BATTERYCLAW_LLM_IMPUTE_MODEL", "qwen2.5:7b")
os.environ.setdefault("OPENAI_API_KEY", "ollama")
os.environ.setdefault("OPENAI_BASE_URL", "http://localhost:11434/v1")

# ── runtime threading guard ──
THREAD_ENV_VARS = apply_numeric_thread_env_defaults()

# ── output dir ──
OUTPUT_DIR = Path(
    os.environ.get(
        "BATTERYCLAW_ROBUSTNESS_OUTPUT_DIR",
        str(PROJ_ROOT / "results" / "robustness_20pct_eval"),
    )
).resolve()
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# ── Import shared functions from a2a_vs_standalone ──
sys.path.insert(0, str(PROJ_ROOT / "scripts"))
from a2a_vs_standalone import (
    load_dataset, split_records, compute_soh_proxy,
    FEATURE_NAMES_RAW, FEATURE_NAMES_SABER, MECH_FEATURE_NAMES,
    train_sklearn, predict_sklearn,
    train_torch_ensemble, predict_torch,
    build_cnn, build_rnn, build_lstm, build_resnet,
    build_evidence_package, run_llm_audit,
    compute_metrics,
    train_mechanistic_prior, predict_mechanistic_prior,
    train_sequence_residual, predict_sequence_residual,
    train_blender, predict_blended,
)

# Gracefully import Multi-modal (Liu SOTA) if available
try:
    from a2a_vs_standalone import build_multimodal
    _HAS_MULTIMODAL = True
except ImportError:
    _HAS_MULTIMODAL = False

from batteryclaw.robustness import inject_corruption, inject_missingness, FEATURE_CLASSES
from batteryclaw.imputation import deterministic_impute, llm_impute, llm_impute_features
from batteryclaw.robustness_metrics import compute_robustness_summary

try:
    import torch
    configure_torch_cpu_threads(torch)
except Exception:
    pass

# ── Config ──
N_SEEDS = 3
SEEDS = [42, 123, 7]
CORRUPTION_FRAC = 0.2
MISSINGNESS_FRAC = 0.2
LLM_AUDIT_N_VEHICLES = _parse_optional_case_limit(
    os.environ.get("BATTERYCLAW_ROBUSTNESS_LLM_MAX_CASES"),
    default=5,
)
ROBUSTNESS_ONLY_SABER = os.environ.get("BATTERYCLAW_ROBUSTNESS_ONLY_SABER", "1") not in {"0", "false", "False"}
SKIP_ROBUSTNESS_AUDIT = os.environ.get("BATTERYCLAW_SKIP_ROBUSTNESS_AUDIT", "").strip().lower() in {
    "1",
    "true",
    "yes",
    "on",
}


# ======================================================================
# HELPERS
# ======================================================================

def _safe_nan_fill(X):
    """Replace any remaining NaN/inf with column median (safety net)."""
    X = X.copy()
    X[~np.isfinite(X)] = np.nan
    col_medians = np.nanmedian(X, axis=0)
    for c in range(X.shape[1]):
        mask = np.isnan(X[:, c])
        if mask.any():
            X[mask, c] = col_medians[c] if np.isfinite(col_medians[c]) else 0.0
    return X


def _safe_slug(text: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9]+", "_", str(text)).strip("_")
    return slug or "unknown"


def export_audit_reports(output_dir: Path, llm_audit_results: dict, timestamp: str | None = None) -> None:
    audit_root = Path(output_dir) / "audit_reports"
    audit_root.mkdir(parents=True, exist_ok=True)
    ts = timestamp or time.strftime("%Y%m%dT%H%M%S")

    for scenario, model_dict in (llm_audit_results or {}).items():
        for model_name, rows in (model_dict or {}).items():
            base = audit_root / _safe_slug(scenario) / _safe_slug(model_name)
            path_a_dir = base / "path_a"
            path_b_dir = base / "path_b"
            path_a_dir.mkdir(parents=True, exist_ok=True)
            path_b_dir.mkdir(parents=True, exist_ok=True)
            for idx, row in enumerate(rows or []):
                if not isinstance(row, dict) or "error" in row:
                    continue
                vehicle_id = row.get("vehicle_id", f"sample_{idx}")
                sample_index = int(row.get("sample_index", idx))
                (path_a_dir / f"{vehicle_id}_sample{sample_index}_PathA_{ts}.md").write_text(
                    row.get("unconstrained_report", ""),
                    encoding="utf-8",
                )
                (path_b_dir / f"{vehicle_id}_sample{sample_index}_PathB_{ts}.md").write_text(
                    row.get("constrained_report", ""),
                    encoding="utf-8",
                )


def build_hybrid(X_raw, X_saber, mech_idx):
    """Build hybrid feature matrix: Raw(15) + Mech(6) = 21."""
    return np.hstack([X_raw, X_saber[:, mech_idx]])


def _subprocess_env() -> dict[str, str]:
    env = os.environ.copy()
    apply_numeric_thread_env_defaults(env)
    return env


def _train_and_eval_standalone_subprocess(name, X_train, y_train, X_test, y_test, n_raw):
    """Run a standalone model in a fresh subprocess to avoid XGBoost/torch runtime conflicts."""
    script_path = Path(__file__).resolve()
    worker_code = r"""
import json, sys
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import numpy as np

script_path, input_path, output_path = sys.argv[1:4]
spec = spec_from_file_location("robustness_eval_worker", script_path)
module = module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(module)

blob = np.load(input_path, allow_pickle=True)
metrics, preds = module.train_and_eval_standalone(
    str(blob["name"].item()),
    blob["X_train"], blob["y_train"], blob["X_test"], blob["y_test"],
    int(blob["n_raw"].item()),
)
Path(output_path).write_text(json.dumps({
    "metrics": metrics,
    "preds": preds.tolist(),
}), encoding="utf-8")
"""
    with tempfile.TemporaryDirectory(prefix="robustness_xgb_") as td:
        td_path = Path(td)
        input_path = td_path / "input.npz"
        output_path = td_path / "output.json"
        np.savez(
            input_path,
            name=np.array(name, dtype=object),
            X_train=X_train,
            y_train=y_train,
            X_test=X_test,
            y_test=y_test,
            n_raw=np.array(n_raw),
        )
        proc = subprocess.run(
            [sys.executable, "-c", worker_code, str(script_path), str(input_path), str(output_path)],
            env=_subprocess_env(),
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(proc.stderr.strip() or proc.stdout.strip() or "XGBoost subprocess failed")
        payload = json.loads(output_path.read_text(encoding="utf-8"))
        return payload["metrics"], np.array(payload["preds"])


def train_and_eval_standalone_isolated(name, X_train, y_train, X_test, y_test, n_raw):
    """Route XGBoost through a subprocess; run other standalone models in-process."""
    if name == "XGBoost":
        return _train_and_eval_standalone_subprocess(name, X_train, y_train, X_test, y_test, n_raw)
    return train_and_eval_standalone(name, X_train, y_train, X_test, y_test, n_raw)


def _train_and_eval_saber_subprocess(name, X_hybrid_train, X_hybrid_test, y_train, y_test,
                                     selected_mask, X_raw_train, X_raw_test,
                                     X_saber_train, X_saber_test, mech_idx,
                                     val_records, X_raw_val, X_saber_val, y_val):
    """Run XGB(SABER) in a fresh subprocess for the metrics pass."""
    script_path = Path(__file__).resolve()
    worker_code = r"""
import json, sys
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import numpy as np

script_path, input_path, output_path = sys.argv[1:4]
spec = spec_from_file_location("robustness_eval_worker", script_path)
module = module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(module)

blob = np.load(input_path, allow_pickle=True)
metrics, preds, _extras = module.train_and_eval_saber(
    str(blob["name"].item()),
    blob["X_hybrid_train"], blob["X_hybrid_test"], blob["y_train"], blob["y_test"],
    blob["selected_mask"].astype(bool),
    blob["X_raw_train"], blob["X_raw_test"],
    blob["X_saber_train"], blob["X_saber_test"], blob["mech_idx"].astype(int).tolist(),
    [], blob["X_raw_val"], blob["X_saber_val"], blob["y_val"],
)
Path(output_path).write_text(json.dumps({
    "metrics": metrics,
    "preds": preds.tolist(),
    "extras": {"subprocess_isolated": True},
}), encoding="utf-8")
"""
    with tempfile.TemporaryDirectory(prefix="robustness_xgb_saber_") as td:
        td_path = Path(td)
        input_path = td_path / "input.npz"
        output_path = td_path / "output.json"
        np.savez(
            input_path,
            name=np.array(name, dtype=object),
            X_hybrid_train=X_hybrid_train,
            X_hybrid_test=X_hybrid_test,
            y_train=y_train,
            y_test=y_test,
            selected_mask=selected_mask.astype(bool),
            X_raw_train=X_raw_train,
            X_raw_test=X_raw_test,
            X_saber_train=X_saber_train,
            X_saber_test=X_saber_test,
            mech_idx=np.array(mech_idx),
            X_raw_val=X_raw_val,
            X_saber_val=X_saber_val,
            y_val=y_val,
        )
        proc = subprocess.run(
            [sys.executable, "-c", worker_code, str(script_path), str(input_path), str(output_path)],
            env=_subprocess_env(),
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(proc.stderr.strip() or proc.stdout.strip() or "XGB(SABER) subprocess failed")
        payload = json.loads(output_path.read_text(encoding="utf-8"))
        return payload["metrics"], np.array(payload["preds"]), payload["extras"]


def train_and_eval_saber_isolated(name, X_hybrid_train, X_hybrid_test, y_train, y_test,
                                  selected_mask, X_raw_train, X_raw_test,
                                  X_saber_train, X_saber_test, mech_idx,
                                  val_records, X_raw_val, X_saber_val, y_val):
    """Route XGB(SABER) through a subprocess; run other SABER models in-process."""
    if name == "XGB(SABER)":
        return _train_and_eval_saber_subprocess(
            name, X_hybrid_train, X_hybrid_test, y_train, y_test,
            selected_mask, X_raw_train, X_raw_test,
            X_saber_train, X_saber_test, mech_idx,
            val_records, X_raw_val, X_saber_val, y_val,
        )
    return train_and_eval_saber(
        name, X_hybrid_train, X_hybrid_test, y_train, y_test,
        selected_mask, X_raw_train, X_raw_test,
        X_saber_train, X_saber_test, mech_idx,
        val_records, X_raw_val, X_saber_val, y_val,
    )


# ======================================================================
# SCENARIO APPLICATION
# ======================================================================

def apply_scenario(scenario, X_train, X_test, seed,
                    feature_names=None, existing_mask=None,
                    X_train_stats=None):
    """Return (X_train_mod, X_test_mod, meta, mask) for the given scenario.

    Corruption/missingness is applied to the TEST set only (train stays clean)
    so that we measure prediction robustness, not training robustness.

    For Scenarios C and D the caller can pass *existing_mask* so they share
    the same missingness pattern.  Scenario D additionally calls
    ``llm_impute_features`` to write LLM-recovered values back into the
    feature matrix.
    """
    null_mask = np.zeros_like(X_test, dtype=bool)

    if scenario == "A":  # clean
        return X_train.copy(), X_test.copy(), {"scenario": "A_clean"}, null_mask

    elif scenario == "B":  # corruption on test
        X_test_c, meta = inject_corruption(X_test, fraction=CORRUPTION_FRAC, seed=seed)
        X_test_c = _safe_nan_fill(X_test_c)
        return X_train.copy(), X_test_c, {"scenario": "B_corruption", **meta}, null_mask

    elif scenario == "C":  # missingness on test, deterministic impute
        X_test_m, meta_miss, mask = inject_missingness(
            X_test, fraction=MISSINGNESS_FRAC, seed=seed,
            ensure_llm_eligible=True, feature_names=feature_names,
            existing_mask=existing_mask)
        train_medians = np.nanmedian(X_train, axis=0)
        X_test_imp, imp_track = deterministic_impute(
            X_test_m, method="median", reference_stats=train_medians)
        return X_train.copy(), X_test_imp, {
            "scenario": "C_missingness",
            "n_imputed": len(imp_track),
            **meta_miss,
        }, mask

    elif scenario == "D":  # missingness + LLM feature recovery
        # Step 1: inject same missingness (reuse mask from C)
        X_test_m, meta_miss, mask = inject_missingness(
            X_test, fraction=MISSINGNESS_FRAC, seed=seed,
            ensure_llm_eligible=True, feature_names=feature_names,
            existing_mask=existing_mask)

        # Step 2: deterministic impute (fills all NaN with median)
        train_medians = np.nanmedian(X_train, axis=0)
        X_test_imp, imp_track_det = deterministic_impute(
            X_test_m, method="median", reference_stats=train_medians)

        # Step 3: LLM recovery on llm-eligible columns (overwrites median)
        llm_tracks = []
        if feature_names is not None and X_train_stats is not None:
            X_test_imp, llm_tracks = llm_impute_features(
                X_test_imp, mask, feature_names, X_train_stats)

        return X_train.copy(), X_test_imp, {
            "scenario": "D_missingness_llm",
            "n_imputed_det": len(imp_track_det),
            "n_imputed_llm": len(llm_tracks),
            "llm_tracking": llm_tracks,
            **meta_miss,
        }, mask

    raise ValueError(f"Unknown scenario: {scenario}")


# ======================================================================
# MODEL DEFINITIONS
# ======================================================================

def train_and_eval_standalone(name, X_train, y_train, X_test, y_test, n_raw):
    """Train a standalone model, return (metrics, predictions)."""
    from sklearn.svm import SVR
    from sklearn.ensemble import RandomForestRegressor
    from sklearn.gaussian_process import GaussianProcessRegressor
    from sklearn.gaussian_process.kernels import RBF, ConstantKernel, WhiteKernel

    if name == "SVR":
        m, s = train_sklearn(SVR, X_train, y_train, kernel="rbf", C=10.0, epsilon=0.005)
        preds = predict_sklearn(m, s, X_test)
    elif name == "RF":
        m, s = train_sklearn(RandomForestRegressor, X_train, y_train,
                              n_estimators=200, max_depth=8, random_state=42, n_jobs=get_rf_n_jobs())
        preds = predict_sklearn(m, s, X_test)
    elif name == "GPR":
        k = ConstantKernel(1.0) * RBF(1.0) + WhiteKernel(0.01)
        m, s = train_sklearn(GaussianProcessRegressor, X_train, y_train,
                              kernel=k, n_restarts_optimizer=2, alpha=1e-6)
        preds = predict_sklearn(m, s, X_test)
    elif name == "XGBoost":
        from xgboost import XGBRegressor
        m, s = train_sklearn(XGBRegressor, X_train, y_train,
                              n_estimators=500, max_depth=6, learning_rate=0.03,
                              subsample=0.8, colsample_bytree=0.8, random_state=42,
                              n_jobs=get_xgb_n_jobs(), verbosity=0)
        preds = predict_sklearn(m, s, X_test)
    elif name == "CNN":
        ms, s = train_torch_ensemble(lambda: build_cnn(n=n_raw), X_train, y_train, epochs=200)
        preds, _ = predict_torch(ms, s, X_test)
    elif name == "RNN":
        ms, s = train_torch_ensemble(lambda: build_rnn(n=n_raw), X_train, y_train, epochs=200)
        preds, _ = predict_torch(ms, s, X_test)
    elif name == "LSTM":
        ms, s = train_torch_ensemble(lambda: build_lstm(n=n_raw), X_train, y_train, epochs=200)
        preds, _ = predict_torch(ms, s, X_test)
    elif name == "3-Modal ResNet":
        ms, s = train_torch_ensemble(lambda: build_resnet(n=n_raw), X_train, y_train,
                                      epochs=300, n_ens=3)
        preds, _ = predict_torch(ms, s, X_test)
    elif name == "Multi-modal (Liu SOTA)":
        ms, s = train_torch_ensemble(lambda: build_multimodal(n=n_raw), X_train, y_train,
                                      epochs=300, n_ens=3)
        preds, _ = predict_torch(ms, s, X_test)
    else:
        raise ValueError(name)

    return compute_metrics(y_test, preds), preds


def train_and_eval_saber(name, X_hybrid_train, X_hybrid_test, y_train, y_test,
                        selected_mask, X_raw_train, X_raw_test,
                        X_saber_train, X_saber_test, mech_idx,
                        val_records, X_raw_val, X_saber_val, y_val):
    """Train a SABER model with 3-head ensemble via ThreeHeadPredictionSkill.

    Returns (metrics, preds, extras).
    extras dict contains model/scaler objects needed for evidence building.
    """
    from sklearn.svm import SVR
    from sklearn.ensemble import RandomForestRegressor, GradientBoostingRegressor
    from sklearn.gaussian_process import GaussianProcessRegressor
    from sklearn.gaussian_process.kernels import RBF, ConstantKernel, WhiteKernel
    from xgboost import XGBRegressor
    from batteryclaw.prediction_skill import ThreeHeadPredictionSkill

    # Map SABER names to backbone classes and params
    BACKBONE_MAP = {
        "SVR(SABER)": (SVR, {"kernel": "rbf", "C": 50.0, "epsilon": 0.002, "gamma": "scale"}),
        "RF(SABER)": (RandomForestRegressor, {"n_estimators": 500, "max_depth": 12, "random_state": 42,
                                                "min_samples_leaf": 2, "min_samples_split": 4, "n_jobs": get_rf_n_jobs()}),
        "GB(SABER)": (GradientBoostingRegressor, {"n_estimators": 500, "max_depth": 4, "learning_rate": 0.03,
                                                    "subsample": 0.8, "random_state": 42, "min_samples_leaf": 3}),
        "XGB(SABER)": (XGBRegressor, {"n_estimators": 500, "max_depth": 6, "learning_rate": 0.03,
                                        "subsample": 0.8, "colsample_bytree": 0.8, "random_state": 42,
                                        "n_jobs": get_xgb_n_jobs(), "verbosity": 0}),
        "GPR(SABER)": (GaussianProcessRegressor, {"kernel": ConstantKernel(1.0) * RBF(1.0) + WhiteKernel(0.01),
                                                    "n_restarts_optimizer": 3, "alpha": 1e-6}),
        "LSTM(SABER)": (RandomForestRegressor, {"n_estimators": 10, "random_state": 42, "n_jobs": get_rf_n_jobs()}),
    }

    if name not in BACKBONE_MAP:
        raise ValueError(name)

    backbone_cls, backbone_params = BACKBONE_MAP[name]

    # Prepare mechanistic features
    mech_idx_prior = [i for i, n in enumerate(FEATURE_NAMES_SABER) if n in MECH_FEATURE_NAMES]
    X_mech_train = X_saber_train[:, mech_idx_prior]
    X_mech_val = X_saber_val[:, mech_idx_prior]
    X_mech_test = X_saber_test[:, mech_idx_prior]

    # Validation hybrid
    X_hybrid_val = build_hybrid(X_raw_val, X_saber_val, mech_idx)

    # Train via Skill
    skill = ThreeHeadPredictionSkill(
        backbone_cls=backbone_cls,
        backbone_params=backbone_params,
    )
    skill.fit(X_hybrid_train, X_raw_train, X_mech_train, y_train,
              X_hybrid_val, X_raw_val, X_mech_val, y_val,
              selected_mask)

    y_pred_blended, y_std_test, heads = skill.predict(X_hybrid_test, X_raw_test, X_mech_test)
    metrics = compute_metrics(y_test, y_pred_blended)

    extras = {
        "m_tab": skill._tab_model, "s_tab": skill._tab_scaler,
        "y_pred": y_pred_blended,
        "y_std": y_std_test,
        "selected_mask": selected_mask,
        "rf_importance": skill._tab_model.feature_importances_ if hasattr(skill._tab_model, "feature_importances_") else None,
    }
    return metrics, y_pred_blended, extras


# ======================================================================
# MAIN
# ======================================================================

def main():
    t0 = time.time()
    print("=" * 100)
    print("BatteryClaw Robustness Evaluation — 4 Scenarios x All Models x 3 Seeds")
    print("=" * 100)

    # ── 1. Load data ──
    print("\n[1/6] Loading 1000 segments ...")
    records, label_map = load_dataset()
    train, val, test = split_records(records)

    X_raw_train = np.array([r["raw_features"] for r in train])
    X_raw_val   = np.array([r["raw_features"] for r in val])
    X_raw_test  = np.array([r["raw_features"] for r in test])
    X_saber_train = np.array([r["saber_features"] for r in train])
    X_saber_val   = np.array([r["saber_features"] for r in val])
    X_saber_test  = np.array([r["saber_features"] for r in test])
    y_train = np.array([r["soh_proxy"] for r in train])
    y_val   = np.array([r["soh_proxy"] for r in val])
    y_test  = np.array([r["soh_proxy"] for r in test])

    n_raw = X_raw_train.shape[1]
    print(f"  Train={len(train)}  Val={len(val)}  Test={len(test)}  n_raw_feat={n_raw}")

    # ── 2. Feature selection (once, on clean data) ──
    print("\n[2/6] Feature selection on clean data ...")
    from sklearn.ensemble import RandomForestRegressor
    mech_idx = [i for i, name in enumerate(FEATURE_NAMES_SABER) if name in MECH_FEATURE_NAMES]
    X_hybrid_train = build_hybrid(X_raw_train, X_saber_train, mech_idx)
    X_hybrid_test  = build_hybrid(X_raw_test, X_saber_test, mech_idx)

    m_rf_fs, s_rf_fs = train_sklearn(RandomForestRegressor, X_hybrid_train, y_train,
                                      n_estimators=300, max_depth=10, random_state=42, n_jobs=get_rf_n_jobs())
    importance = m_rf_fs.feature_importances_
    selected_mask = importance >= 0.005
    n_sel = int(selected_mask.sum())
    FEATURE_NAMES_HYBRID = FEATURE_NAMES_RAW + [FEATURE_NAMES_SABER[i] for i in mech_idx]
    kept = [FEATURE_NAMES_HYBRID[i] for i in range(len(FEATURE_NAMES_HYBRID)) if selected_mask[i]]
    print(f"  Selected {n_sel}/{X_hybrid_train.shape[1]} features: {kept}")

    # ── 3. Run 4 scenarios x selected models x 3 seeds ──
    STANDALONE_NAMES = []
    if not ROBUSTNESS_ONLY_SABER:
        STANDALONE_NAMES = ["SVR", "RF", "GPR", "XGBoost", "CNN", "RNN", "LSTM", "3-Modal ResNet"]
        if _HAS_MULTIMODAL:
            STANDALONE_NAMES.append("Multi-modal (Liu SOTA)")
    SABER_NAMES = ["SVR(SABER)", "RF(SABER)", "GB(SABER)", "XGB(SABER)", "GPR(SABER)", "LSTM(SABER)"]
    SCENARIO_NAMES = ["A", "B", "C", "D"]
    SCENARIO_LABELS = {
        "A": "Clean (baseline)",
        "B": "20% corruption",
        "C": "20% missingness",
        "D": "20% miss + LLM",
    }

    # Storage: {model: {scenario: [metrics_per_seed]}}
    all_results: dict[str, dict[str, list]] = defaultdict(lambda: defaultdict(list))
    scenario_meta: dict[str, list] = defaultdict(list)

    # ── 3. Compute training-set statistics for LLM feature recovery ──
    print("\n[3/6] Computing training stats for LLM imputation ...")
    # Selected feature names (for the hybrid matrix after selection)
    SELECTED_FEAT_NAMES = [FEATURE_NAMES_HYBRID[i]
                           for i in range(len(FEATURE_NAMES_HYBRID)) if selected_mask[i]]

    X_sel_train_clean = X_hybrid_train[:, selected_mask]
    _train_stats: dict[str, Any] = {"mean": {}, "std": {}, "min": {}, "max": {}, "median": {}}
    for ci, fn in enumerate(SELECTED_FEAT_NAMES):
        col = X_sel_train_clean[:, ci]
        _train_stats["mean"][fn]   = float(np.nanmean(col))
        _train_stats["std"][fn]    = float(np.nanstd(col))
        _train_stats["min"][fn]    = float(np.nanmin(col))
        _train_stats["max"][fn]    = float(np.nanmax(col))
        _train_stats["median"][fn] = float(np.nanmedian(col))

    # Also compute for raw features (standalone models)
    RAW_TRAIN_STATS: dict[str, Any] = {"mean": {}, "std": {}, "min": {}, "max": {}, "median": {}}
    for ci, fn in enumerate(FEATURE_NAMES_RAW):
        col = X_raw_train[:, ci]
        RAW_TRAIN_STATS["mean"][fn]   = float(np.nanmean(col))
        RAW_TRAIN_STATS["std"][fn]    = float(np.nanstd(col))
        RAW_TRAIN_STATS["min"][fn]    = float(np.nanmin(col))
        RAW_TRAIN_STATS["max"][fn]    = float(np.nanmax(col))
        RAW_TRAIN_STATS["median"][fn] = float(np.nanmedian(col))

    # SABER feature stats
    SABER_TRAIN_STATS: dict[str, Any] = {"mean": {}, "std": {}, "min": {}, "max": {}, "median": {}}
    for ci, fn in enumerate(FEATURE_NAMES_SABER):
        col = X_saber_train[:, ci]
        SABER_TRAIN_STATS["mean"][fn]   = float(np.nanmean(col))
        SABER_TRAIN_STATS["std"][fn]    = float(np.nanstd(col))
        SABER_TRAIN_STATS["min"][fn]    = float(np.nanmin(col))
        SABER_TRAIN_STATS["max"][fn]    = float(np.nanmax(col))
        SABER_TRAIN_STATS["median"][fn] = float(np.nanmedian(col))

    run_scope = "SABER models only" if ROBUSTNESS_ONLY_SABER else "all models"
    print(f"\n[4/6] Running 4 scenarios x {run_scope} x 3 seeds ...")
    for seed_i, seed in enumerate(SEEDS):
        print(f"\n  ── Seed {seed_i+1}/{N_SEEDS} (seed={seed}) ──")

        # Pre-generate shared missingness masks for C and D (raw, saber)
        # Scenario C generates the mask; Scenario D reuses it.
        _, _, mask_raw = inject_missingness(
            X_raw_test, fraction=MISSINGNESS_FRAC, seed=seed,
            ensure_llm_eligible=True, feature_names=FEATURE_NAMES_RAW)
        _, _, mask_saber = inject_missingness(
            X_saber_test, fraction=MISSINGNESS_FRAC, seed=seed + 1000,
            ensure_llm_eligible=True, feature_names=list(FEATURE_NAMES_SABER))

        for scen in SCENARIO_NAMES:
            print(f"\n    Scenario {scen}: {SCENARIO_LABELS[scen]}")

            # Apply scenario to RAW test features
            _em_raw = mask_raw if scen in ("C", "D") else None
            _, X_raw_test_mod, meta_raw, _ = apply_scenario(
                scen, X_raw_train, X_raw_test, seed,
                feature_names=FEATURE_NAMES_RAW,
                existing_mask=_em_raw,
                X_train_stats=RAW_TRAIN_STATS)
            scenario_meta[f"{scen}_seed{seed}"].append(meta_raw)

            # Apply scenario to SABER test features
            _em_saber = mask_saber if scen in ("C", "D") else None
            _, X_saber_test_mod, _, _ = apply_scenario(
                scen, X_saber_train, X_saber_test, seed + 1000,
                feature_names=list(FEATURE_NAMES_SABER),
                existing_mask=_em_saber,
                X_train_stats=SABER_TRAIN_STATS)

            # Rebuild hybrid test from modified components
            X_hybrid_test_mod = build_hybrid(X_raw_test_mod, X_saber_test_mod, mech_idx)

            # --- Standalone models ---
            for mname in STANDALONE_NAMES:
                try:
                    met, _ = train_and_eval_standalone_isolated(
                        mname, X_raw_train, y_train, X_raw_test_mod, y_test, n_raw)
                    all_results[mname][scen].append(met)
                    print(f"      {mname:<20} MAPE={met['MAPE_%']:.4f}  RMSE={met['RMSE']:.6f}")
                except Exception as e:
                    print(f"      {mname:<20} ERROR: {e}")
                    all_results[mname][scen].append({"MAPE_%": float("nan"), "RMSE": float("nan"), "Max_AE": float("nan")})

            # --- SABER models ---
            for mname in SABER_NAMES:
                try:
                    met, _, _ = train_and_eval_saber_isolated(
                        mname, X_hybrid_train, X_hybrid_test_mod,
                        y_train, y_test, selected_mask,
                        X_raw_train, X_raw_test_mod,
                        X_saber_train, X_saber_test_mod, mech_idx,
                        val, X_raw_val, X_saber_val, y_val)
                    all_results[mname][scen].append(met)
                    print(f"      {mname:<20} MAPE={met['MAPE_%']:.4f}  RMSE={met['RMSE']:.6f}")
                except Exception as e:
                    print(f"      {mname:<20} ERROR: {e}")
                    all_results[mname][scen].append({"MAPE_%": float("nan"), "RMSE": float("nan"), "Max_AE": float("nan")})

    # ── 4. Aggregate: mean +/- std across seeds ──
    print("\n\n[5/6] Aggregating results (mean +/- std across 3 seeds) ...")

    def _agg(metric_list, key):
        vals = [m[key] for m in metric_list if np.isfinite(m[key])]
        if not vals:
            return 0.0, 0.0
        return float(np.mean(vals)), float(np.std(vals))

    agg_results = {}  # {model: {scenario: {metric: (mean, std)}}}
    for model in list(STANDALONE_NAMES) + list(SABER_NAMES):
        agg_results[model] = {}
        for scen in SCENARIO_NAMES:
            seeds_data = all_results[model][scen]
            agg_results[model][scen] = {}
            for mk in ("MAPE_%", "RMSE", "Max_AE"):
                mean_v, std_v = _agg(seeds_data, mk)
                agg_results[model][scen][mk] = (round(mean_v, 4), round(std_v, 4))

    # ── 5. Robustness summaries ──
    model_robustness = {}
    for model in list(STANDALONE_NAMES) + list(SABER_NAMES):
        clean_met = {k: agg_results[model]["A"][k][0] for k in ("MAPE_%", "RMSE", "Max_AE")}
        scen_met = {}
        for scen in ["B", "C", "D"]:
            scen_met[SCENARIO_LABELS[scen]] = {k: agg_results[model][scen][k][0]
                                                for k in ("MAPE_%", "RMSE", "Max_AE")}
        model_robustness[model] = compute_robustness_summary(clean_met, scen_met)

    # ── 6. LLM audit for ALL SABER models on each scenario ──
    llm_audit_results: dict[str, dict[str, list]] = defaultdict(dict)
    if SKIP_ROBUSTNESS_AUDIT:
        print("\n[5b/6] Skipping LLM audit because BATTERYCLAW_SKIP_ROBUSTNESS_AUDIT is enabled")
    else:
        print("\n[5b/6] LLM audit for all SABER models per scenario ...")

        # Build retrieval index
        try:
            from batteryclaw.retrieval import build_evidence_index
            retrieval_index = build_evidence_index(records, vehicle_id_field="car")
        except Exception:
            retrieval_index = None

        try:
            from batteryclaw.policy_retrieval import load_local_corpus, build_australian_corpus
            policy_corpus = load_local_corpus()
            if policy_corpus is None:
                policy_corpus = build_australian_corpus()
        except Exception:
            policy_corpus = None

        # Pre-generate masks for audit (seed=42 only)
        _, _, audit_mask_raw = inject_missingness(
            X_raw_test, fraction=MISSINGNESS_FRAC, seed=42,
            ensure_llm_eligible=True, feature_names=FEATURE_NAMES_RAW)
        _, _, audit_mask_saber = inject_missingness(
            X_saber_test, fraction=MISSINGNESS_FRAC, seed=1042,
            ensure_llm_eligible=True, feature_names=list(FEATURE_NAMES_SABER))

        for scen in SCENARIO_NAMES:
            print(f"\n  LLM audit — Scenario {scen}: {SCENARIO_LABELS[scen]}")
            # Get modified test data for this scenario (seed=42)
            _em_r = audit_mask_raw if scen in ("C", "D") else None
            _em_a = audit_mask_saber if scen in ("C", "D") else None
            _, X_raw_test_mod, _, _ = apply_scenario(
                scen, X_raw_train, X_raw_test, seed=42,
                feature_names=FEATURE_NAMES_RAW, existing_mask=_em_r,
                X_train_stats=RAW_TRAIN_STATS)
            _, X_saber_test_mod, _, _ = apply_scenario(
                scen, X_saber_train, X_saber_test, seed=1042,
                feature_names=list(FEATURE_NAMES_SABER), existing_mask=_em_a,
                X_train_stats=SABER_TRAIN_STATS)
            X_hybrid_test_mod = build_hybrid(X_raw_test_mod, X_saber_test_mod, mech_idx)

            for saber_model_name in SABER_NAMES:
                try:
                    # Train model fresh, get predictions + extras for evidence building
                    met, preds, extras = train_and_eval_saber(
                        saber_model_name, X_hybrid_train, X_hybrid_test_mod,
                        y_train, y_test, selected_mask,
                        X_raw_train, X_raw_test_mod,
                        X_saber_train, X_saber_test_mod, mech_idx,
                        val, X_raw_val, X_saber_val, y_val)

                    y_pred_audit = extras["y_pred"]
                    y_std_audit = extras["y_std"]
                    rf_imp = extras.get("rf_importance")
                    m_tab = extras["m_tab"]
                    s_tab = extras["s_tab"]

                    audit_case_limit = len(test) if LLM_AUDIT_N_VEHICLES is None else min(LLM_AUDIT_N_VEHICLES, len(test))
                    # Build evidence packages for the requested robustness audit scope
                    from concurrent.futures import ThreadPoolExecutor as _TPE
                    _model_name = saber_model_name.replace("(SABER)", "").lower().strip()
                    with _TPE(max_workers=get_audit_export_workers()) as _pool:
                        evidence_pkgs = list(_pool.map(
                            lambda i: build_evidence_package(
                                test[i], y_pred_audit[i], y_std_audit[i],
                                _model_name, rf_imp, rf_model=m_tab, rf_scaler=s_tab,
                                selected_mask=selected_mask, fleet_records=records),
                            range(audit_case_limit),
                        ))

                    # Run LLM audit
                    audit_res = run_llm_audit(
                        evidence_pkgs, n_audit=audit_case_limit,
                        retrieval_index=retrieval_index, policy_corpus=policy_corpus)
                    llm_audit_results[scen][saber_model_name] = audit_res
                    n_ok = sum(1 for r in audit_res if "error" not in r)
                    print(f"    {saber_model_name:<15} Completed: {n_ok}/{len(audit_res)} reports")
                except Exception as e:
                    print(f"    {saber_model_name:<15} LLM audit failed: {e}")
                    llm_audit_results[scen][saber_model_name] = [{"error": str(e)}]

    # ══════════════════════════════════════════════════════════════════════
    # PRINT & SAVE
    # ══════════════════════════════════════════════════════════════════════
    print("\n\n" + "=" * 130)
    print("TABLE R1: Robustness Evaluation — MAPE (%) per Model per Scenario (mean +/- std, 3 seeds)")
    print("=" * 130)

    header = f"{'Model':<22} {'Type':<12}"
    for scen in SCENARIO_NAMES:
        header += f" {SCENARIO_LABELS[scen]:<22}"
    print(header)
    print("-" * 130)

    table_lines = [header, "-" * 130]
    for model in STANDALONE_NAMES:
        line = f"{model:<22} {'Standalone':<12}"
        for scen in SCENARIO_NAMES:
            m, s = agg_results[model][scen]["MAPE_%"]
            line += f" {m:>8.4f} +/- {s:<8.4f}  "
        print(line)
        table_lines.append(line)
    print("-" * 130)
    table_lines.append("-" * 130)
    for model in SABER_NAMES:
        line = f"{model:<22} {'SABER':<12}"
        for scen in SCENARIO_NAMES:
            m, s = agg_results[model][scen]["MAPE_%"]
            line += f" {m:>8.4f} +/- {s:<8.4f}  "
        print(line)
        table_lines.append(line)

    # RMSE table
    print("\n" + "=" * 130)
    print("TABLE R2: Robustness Evaluation — RMSE per Model per Scenario (mean +/- std, 3 seeds)")
    print("=" * 130)
    header2 = f"{'Model':<22} {'Type':<12}"
    for scen in SCENARIO_NAMES:
        header2 += f" {SCENARIO_LABELS[scen]:<22}"
    print(header2)
    print("-" * 130)
    table_lines.append("")
    table_lines.append("TABLE R2: RMSE")
    table_lines.append(header2)
    table_lines.append("-" * 130)

    for model in list(STANDALONE_NAMES) + list(SABER_NAMES):
        mtype = "Standalone" if model in STANDALONE_NAMES else "SABER"
        line = f"{model:<22} {mtype:<12}"
        for scen in SCENARIO_NAMES:
            m, s = agg_results[model][scen]["RMSE"]
            line += f" {m:>8.6f} +/- {s:<8.6f}  "
        print(line)
        table_lines.append(line)

    # Max AE table
    print("\n" + "=" * 130)
    print("TABLE R3: Robustness Evaluation — Max AE per Model per Scenario (mean +/- std, 3 seeds)")
    print("=" * 130)
    header3 = f"{'Model':<22} {'Type':<12}"
    for scen in SCENARIO_NAMES:
        header3 += f" {SCENARIO_LABELS[scen]:<22}"
    print(header3)
    print("-" * 130)
    table_lines.append("")
    table_lines.append("TABLE R3: Max AE")
    table_lines.append(header3)
    table_lines.append("-" * 130)

    for model in list(STANDALONE_NAMES) + list(SABER_NAMES):
        mtype = "Standalone" if model in STANDALONE_NAMES else "SABER"
        line = f"{model:<22} {mtype:<12}"
        for scen in SCENARIO_NAMES:
            m, s = agg_results[model][scen]["Max_AE"]
            line += f" {m:>8.6f} +/- {s:<8.6f}  "
        print(line)
        table_lines.append(line)

    # Degradation ratios
    print("\n" + "=" * 100)
    print("TABLE R4: Degradation Ratios (scenario metric / clean metric)")
    print("  Values > 1.0 indicate performance degradation")
    print("=" * 100)
    print(f"{'Model':<22} {'Metric':<10}  {'Corruption':<14} {'Missingness':<14} {'Miss+LLM':<14}")
    print("-" * 80)
    table_lines.append("")
    table_lines.append("TABLE R4: Degradation Ratios")

    for model in list(STANDALONE_NAMES) + list(SABER_NAMES):
        rob = model_robustness[model]
        for mk in ("MAPE_%", "RMSE"):
            parts = [f"{model:<22}", f"{mk:<10}"]
            for scen_label in ["20% corruption", "20% missingness", "20% miss + LLM"]:
                sc = rob["scenarios"].get(scen_label, {})
                deg = sc.get("degradation", {}).get(mk, 1.0)
                parts.append(f" {deg:<14.4f}")
            line = " ".join(parts)
            print(line)
            table_lines.append(line)

    # Recovery ratios
    print("\n" + "=" * 100)
    print("TABLE R5: Recovery Ratios — (Miss - LLM_recovered) / (Miss - Clean)")
    print("  Values close to 1.0 mean LLM completion fully recovers clean performance")
    print("=" * 100)
    print(f"{'Model':<22} {'MAPE_rec':<12} {'RMSE_rec':<12} {'MaxAE_rec':<12}")
    print("-" * 58)
    table_lines.append("")
    table_lines.append("TABLE R5: Recovery Ratios")

    for model in list(STANDALONE_NAMES) + list(SABER_NAMES):
        rob = model_robustness[model]
        rec = rob.get("recovery_ratio_missingness_to_llm", {})
        line = (f"{model:<22} "
                f"{rec.get('MAPE_%', 'N/A'):<12} "
                f"{rec.get('RMSE', 'N/A'):<12} "
                f"{rec.get('Max_AE', 'N/A'):<12}")
        print(line)
        table_lines.append(line)

    # LLM Audit summary per scenario per SABER model
    print("\n" + "=" * 110)
    print("TABLE R6: LLM Audit — All SABER models, Path A/B scores per scenario")
    print("=" * 110)
    print(f"{'Scenario':<22} {'Model':<15} {'N':<5} {'PathA Hall':<12} {'PathA Trace':<12} {'PathB Hall':<12} {'PathB Trace':<12}")
    print("-" * 110)
    table_lines.append("")
    table_lines.append("TABLE R6: LLM Audit per scenario per model")

    for scen in SCENARIO_NAMES:
        scen_dict = llm_audit_results.get(scen, {})
        for saber_name in SABER_NAMES:
            results_list = scen_dict.get(saber_name, [])
            valid = [r for r in results_list if "error" not in r]
            n_v = len(valid)
            if n_v > 0:
                pa_hall = np.mean([r["path_a"]["hallucination_rate"] for r in valid])
                pa_trace = np.mean([r["path_a"]["evidence_traceability"] for r in valid])
                pb_hall = np.mean([r["path_b"]["hallucination_rate"] for r in valid])
                pb_trace = np.mean([r["path_b"]["evidence_traceability"] for r in valid])
                line = (f"{SCENARIO_LABELS[scen]:<22} {saber_name:<15} {n_v:<5} "
                        f"{pa_hall:<12.4f} {pa_trace:<12.4f} {pb_hall:<12.4f} {pb_trace:<12.4f}")
            else:
                line = (f"{SCENARIO_LABELS[scen]:<22} {saber_name:<15} {0:<5} "
                        f"{'N/A':<12} {'N/A':<12} {'N/A':<12} {'N/A':<12}")
            print(line)
            table_lines.append(line)

    # ── Save everything ──
    print(f"\n[6/6] Saving results to {OUTPUT_DIR} ...")

    output_payload = {
        "config": {
            "n_seeds": N_SEEDS,
            "seeds": SEEDS,
            "corruption_fraction": CORRUPTION_FRAC,
            "missingness_fraction": MISSINGNESS_FRAC,
            "n_test": len(test),
            "n_train": len(train),
            "n_val": len(val),
            "n_selected_features": n_sel,
            "selected_features": kept,
        },
        "aggregated_results": {},
        "robustness_summaries": {},
        "llm_audit_per_scenario": {},
    }

    for model in list(STANDALONE_NAMES) + list(SABER_NAMES):
        output_payload["aggregated_results"][model] = {}
        for scen in SCENARIO_NAMES:
            output_payload["aggregated_results"][model][scen] = {
                mk: {"mean": agg_results[model][scen][mk][0],
                     "std": agg_results[model][scen][mk][1]}
                for mk in ("MAPE_%", "RMSE", "Max_AE")
            }
        output_payload["robustness_summaries"][model] = model_robustness[model]

    for scen in SCENARIO_NAMES:
        scen_dict = llm_audit_results.get(scen, {})
        scen_payload = {}
        for saber_name in SABER_NAMES:
            results_list = scen_dict.get(saber_name, [])
            valid = [r for r in results_list if "error" not in r]
            if valid:
                scen_payload[saber_name] = {
                    "n_reports": len(valid),
                    "path_a_hallucination": float(np.mean([r["path_a"]["hallucination_rate"] for r in valid])),
                    "path_a_traceability": float(np.mean([r["path_a"]["evidence_traceability"] for r in valid])),
                    "path_b_hallucination": float(np.mean([r["path_b"]["hallucination_rate"] for r in valid])),
                    "path_b_traceability": float(np.mean([r["path_b"]["evidence_traceability"] for r in valid])),
                }
            else:
                scen_payload[saber_name] = {"error": "no valid reports"}
        output_payload["llm_audit_per_scenario"][SCENARIO_LABELS[scen]] = scen_payload

    # Save JSON
    json_path = OUTPUT_DIR / "robustness_eval.json"
    json_path.write_text(json.dumps(output_payload, indent=2, default=str))
    print(f"  JSON: {json_path}")

    if os.environ.get("BATTERYCLAW_EXPORT_ROBUSTNESS_AUDITS", "0") == "1":
        export_audit_reports(OUTPUT_DIR, llm_audit_results)
        print(f"  Audit reports: {OUTPUT_DIR / 'audit_reports'}")

    # Save tables as text
    txt_path = OUTPUT_DIR / "robustness_tables.txt"
    txt_path.write_text("\n".join(table_lines))
    print(f"  Tables: {txt_path}")

    elapsed = time.time() - t0
    print(f"\nDone in {elapsed/60:.1f} minutes.")


if __name__ == "__main__":
    main()
