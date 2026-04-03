from __future__ import annotations

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "build_generalization_evaluation_baticm.py"


def load_module():
    spec = spec_from_file_location("build_generalization_evaluation_baticm_for_tests", SCRIPT)
    module = module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_baticm_generalization_markdown_uses_transfer_not_accuracy_wording():
    module = load_module()

    source_benchmark = {
        "rq1_standalone": {
            "SVR": {"MAPE_%": 1.0, "RMSE": 0.02, "Max_AE": 0.05},
        },
        "rq1_saber": {
            "Random Forest (SABER)": {"MAPE_%": 0.8, "RMSE": 0.01, "Max_AE": 0.04},
        },
    }
    baticm_results = {
        "results": {
            "Random Forest (SABER)": {
                "framework": "saber_skill",
                "collapse_flag": False,
                "prediction_spread": 0.25,
                "unique_prediction_ratio": 0.81,
            },
            "GB (SABER)": {
                "framework": "saber_skill",
                "collapse_flag": False,
                "prediction_spread": 0.31,
                "unique_prediction_ratio": 0.90,
            },
            "SVR": {
                "framework": "standalone",
                "collapse_flag": True,
                "prediction_spread": 0.0,
                "unique_prediction_ratio": 0.01,
            },
        },
        "source_target_shift": {
            "duration_seconds": {"z_score": 9.1, "source_mean": 100.0, "target_mean": 310.0},
            "max_totalvoltage_v": {"z_score": 8.2, "source_mean": 85.0, "target_mean": 355.0},
        },
    }
    source_admissibility = {
        "samples": 1000,
        "completed": 1000,
        "errors": 0,
        "pass": 65,
        "restricted": 0,
        "block": 935,
        "dominant_bottleneck_stage": "triage",
        "top_block_reasons": [{"reason": "triage_block", "count": 935}],
    }
    source_conditional = {
        "evaluable_samples": 65,
        "mean_overall_credibility": 0.7,
        "mean_perception_credibility": 0.98,
        "mean_computation_credibility": 0.7,
        "mean_audit_credibility": 1.0,
        "dominant_bottleneck_stage": "computation",
    }
    baticm_admissibility = {
        "samples": 1000,
        "completed": 1000,
        "errors": 0,
        "pass": 0,
        "restricted": 0,
        "block": 1000,
        "dominant_bottleneck_stage": "triage",
        "top_block_reasons": [{"reason": "triage_block", "count": 1000}],
    }
    baticm_conditional = {
        "evaluable_samples": 0,
        "mean_overall_credibility": None,
        "mean_perception_credibility": None,
        "mean_computation_credibility": None,
        "mean_audit_credibility": None,
        "dominant_bottleneck_stage": None,
    }

    markdown = module.build_markdown(
        source_benchmark=source_benchmark,
        baticm_results=baticm_results,
        source_admissibility=source_admissibility,
        source_conditional=source_conditional,
        baticm_admissibility=baticm_admissibility,
        baticm_conditional=baticm_conditional,
        paths={
            "source_benchmark": Path("/tmp/source.json"),
            "baticm_results": Path("/tmp/baticm.json"),
            "source_admissibility": Path("/tmp/source_adm.json"),
            "source_conditional": Path("/tmp/source_cond.json"),
            "baticm_admissibility": Path("/tmp/baticm_adm.json"),
            "baticm_conditional": Path("/tmp/baticm_cond.json"),
        },
    )

    assert "Source Anchor and BatICM Transfer Stability" in markdown
    assert "BatICM" in markdown
    assert "no target-side ground truth accuracy claim" in markdown.lower()
    assert "shift-aware admissibility" in markdown.lower() or "conservative admissibility" in markdown.lower()
