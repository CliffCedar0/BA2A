from __future__ import annotations

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "cross_dataset_eval.py"


def load_module():
    spec = spec_from_file_location("cross_dataset_eval_for_tests", SCRIPT)
    module = module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_cross_dataset_display_order_matches_source_benchmark_lineup():
    module = load_module()

    assert module.SOURCE_ALIGNED_CROSS_MODEL_ORDER == [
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
