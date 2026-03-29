from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import numpy as np


SCRIPT_PATH = Path(__file__).resolve().parent.parent / "scripts" / "robustness_eval.py"


def load_robustness_eval():
    spec = spec_from_file_location("robustness_eval", SCRIPT_PATH)
    module = module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_train_and_eval_standalone_isolated_routes_xgboost_to_subprocess(monkeypatch):
    module = load_robustness_eval()
    calls = []

    def fake_direct(name, X_train, y_train, X_test, y_test, n_raw):
        calls.append(("direct", name))
        return {"MAPE_%": 1.0, "RMSE": 0.1, "Max_AE": 0.2}, np.array([0.9, 0.8])

    def fake_subprocess(name, X_train, y_train, X_test, y_test, n_raw):
        calls.append(("subprocess", name))
        return {"MAPE_%": 2.0, "RMSE": 0.2, "Max_AE": 0.3}, np.array([0.7, 0.6])

    monkeypatch.setattr(module, "train_and_eval_standalone", fake_direct)
    monkeypatch.setattr(module, "_train_and_eval_standalone_subprocess", fake_subprocess, raising=False)

    X_train = np.array([[1.0, 2.0], [3.0, 4.0]])
    X_test = np.array([[5.0, 6.0], [7.0, 8.0]])
    y_train = np.array([0.8, 0.9])
    y_test = np.array([0.85, 0.95])

    metrics_xgb, preds_xgb = module.train_and_eval_standalone_isolated(
        "XGBoost", X_train, y_train, X_test, y_test, n_raw=2
    )
    metrics_svr, preds_svr = module.train_and_eval_standalone_isolated(
        "SVR", X_train, y_train, X_test, y_test, n_raw=2
    )

    assert calls == [("subprocess", "XGBoost"), ("direct", "SVR")]
    assert metrics_xgb["MAPE_%"] == 2.0
    assert np.allclose(preds_xgb, np.array([0.7, 0.6]))
    assert metrics_svr["MAPE_%"] == 1.0
    assert np.allclose(preds_svr, np.array([0.9, 0.8]))


def test_train_and_eval_saber_isolated_routes_xgb_saber_to_subprocess(monkeypatch):
    module = load_robustness_eval()
    calls = []

    def fake_direct(*args, **kwargs):
        name = args[0]
        calls.append(("direct", name))
        return {"MAPE_%": 1.0, "RMSE": 0.1, "Max_AE": 0.2}, np.array([0.9, 0.8]), {"mode": "direct"}

    def fake_subprocess(*args, **kwargs):
        name = args[0]
        calls.append(("subprocess", name))
        return {"MAPE_%": 2.0, "RMSE": 0.2, "Max_AE": 0.3}, np.array([0.7, 0.6]), {"mode": "subprocess"}

    monkeypatch.setattr(module, "train_and_eval_saber", fake_direct)
    monkeypatch.setattr(module, "_train_and_eval_saber_subprocess", fake_subprocess, raising=False)

    X = np.array([[1.0, 2.0], [3.0, 4.0]])
    y = np.array([0.8, 0.9])
    selected_mask = np.array([True, True])
    mech_idx = [0]
    val_records = []

    metrics_xgb, preds_xgb, extras_xgb = module.train_and_eval_saber_isolated(
        "XGB(SABER)", X, X, y, y, selected_mask,
        X, X, X, X, mech_idx, val_records, X, X, y
    )
    metrics_rf, preds_rf, extras_rf = module.train_and_eval_saber_isolated(
        "RF(SABER)", X, X, y, y, selected_mask,
        X, X, X, X, mech_idx, val_records, X, X, y
    )

    assert calls == [("subprocess", "XGB(SABER)"), ("direct", "RF(SABER)")]
    assert metrics_xgb["MAPE_%"] == 2.0
    assert np.allclose(preds_xgb, np.array([0.7, 0.6]))
    assert extras_xgb["mode"] == "subprocess"
    assert metrics_rf["MAPE_%"] == 1.0
    assert np.allclose(preds_rf, np.array([0.9, 0.8]))
    assert extras_rf["mode"] == "direct"


def test_export_audit_reports_writes_patha_pathb_markdown_files(tmp_path: Path):
    module = load_robustness_eval()

    audit_results = {
        "clean": {
            "RF(SABER)": [
                {
                    "vehicle_id": "car_5",
                    "sample_index": 0,
                    "unconstrained_report": "PATH A REPORT",
                    "constrained_report": "PATH B REPORT",
                }
            ]
        }
    }

    module.export_audit_reports(tmp_path, audit_results, timestamp="20260330T010000")

    path_a = tmp_path / "audit_reports" / "clean" / "RF_SABER" / "path_a" / "car_5_sample0_PathA_20260330T010000.md"
    path_b = tmp_path / "audit_reports" / "clean" / "RF_SABER" / "path_b" / "car_5_sample0_PathB_20260330T010000.md"

    assert path_a.exists()
    assert path_b.exists()
    assert path_a.read_text() == "PATH A REPORT"
    assert path_b.read_text() == "PATH B REPORT"
