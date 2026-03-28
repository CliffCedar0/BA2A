from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import numpy as np


SCRIPT_PATH = Path(__file__).resolve().parent.parent / "scripts" / "a2a_vs_standalone.py"


def load_a2a_vs_standalone():
    spec = spec_from_file_location("a2a_vs_standalone", SCRIPT_PATH)
    module = module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_blend_saber_backbones_returns_one_blended_result_per_backbone():
    module = load_a2a_vs_standalone()

    prior_val = np.array([0.70, 0.80, 0.90])
    prior_test = np.array([0.72, 0.82, 0.92])
    seq_res_val = np.array([0.01, -0.01, 0.00])
    seq_res_test = np.array([0.02, -0.02, 0.00])
    y_val = np.array([0.71, 0.79, 0.91])
    y_test = np.array([0.73, 0.81, 0.93])

    tabular_variants = {
        "SVR (SABER)": {
            "val_pred": np.array([0.68, 0.82, 0.89]),
            "test_pred": np.array([0.69, 0.83, 0.90]),
        },
        "XGB (SABER)": {
            "val_pred": np.array([0.71, 0.78, 0.92]),
            "test_pred": np.array([0.72, 0.79, 0.93]),
        },
    }

    blended = module.blend_saber_backbones(
        tabular_variants=tabular_variants,
        prior_val_pred=prior_val,
        prior_test_pred=prior_test,
        seq_res_val_pred=seq_res_val,
        seq_res_test_pred=seq_res_test,
        y_val=y_val,
        y_test=y_test,
    )

    assert set(blended) == {"SVR (SABER)", "XGB (SABER)"}
    assert len(blended["SVR (SABER)"]["predictor_bundles"]) == len(y_test)
    assert len(blended["XGB (SABER)"]["predictor_bundles"]) == len(y_test)
    assert not np.allclose(blended["SVR (SABER)"]["test_pred"], tabular_variants["SVR (SABER)"]["test_pred"])
    assert not np.allclose(blended["XGB (SABER)"]["test_pred"], tabular_variants["XGB (SABER)"]["test_pred"])


def test_a2a_source_benchmark_defers_xgboost_import_until_after_torch_models():
    source = SCRIPT_PATH.read_text()

    assert "def get_xgb_regressor()" in source
    multi_modal_idx = source.index('print("  Multi-modal (Liu SOTA, local impl.)...")')
    xgb_call_idx = source.index('standalone["XGBoost"] = run_standalone_xgb_subprocess')
    assert xgb_call_idx > multi_modal_idx
