import json

import numpy as np

import batteryclaw.imputation as imputation
from batteryclaw.imputation import llm_impute_features


def test_llm_impute_features_batches_per_row(monkeypatch):
    calls = []

    def fake_run(args, capture_output, text, check, timeout):
        calls.append({"args": args, "timeout": timeout})
        payload = {
            "choices": [
                {"message": {"content": '{"row_0":{"capacity_decay_rate":0.12,"resistance_proxy":1.34}}'}}
            ]
        }
        return type("Completed", (), {"stdout": json.dumps(payload)})()

    monkeypatch.setattr(imputation.subprocess, "run", fake_run)

    feature_names = [
        "soc_start",
        "capacity_decay_rate",
        "resistance_proxy",
        "voltage_span_v",
    ]
    X_missing = np.array([
        [0.1, 0.0, 0.0, 0.5],
        [0.2, 0.9, 1.1, 0.6],
    ])
    missing_mask = np.array([
        [False, True, True, False],
        [False, False, False, False],
    ])
    stats = {
        "mean": {"capacity_decay_rate": 0.11, "resistance_proxy": 1.2},
        "std": {"capacity_decay_rate": 0.05, "resistance_proxy": 0.2},
        "min": {"capacity_decay_rate": 0.0, "resistance_proxy": 0.8},
        "max": {"capacity_decay_rate": 0.3, "resistance_proxy": 1.8},
        "median": {"capacity_decay_rate": 0.1, "resistance_proxy": 1.1},
    }

    X_out, tracking = llm_impute_features(X_missing, missing_mask, feature_names, stats)

    assert len(calls) == 1
    assert len(tracking) == 2
    assert abs(X_out[0, 1] - 0.12) < 1e-9
    assert abs(X_out[0, 2] - 1.34) < 1e-9
