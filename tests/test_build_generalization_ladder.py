from __future__ import annotations

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "build_generalization_ladder.py"


def load_module():
    spec = spec_from_file_location("build_generalization_ladder_for_tests", SCRIPT)
    module = module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_generalization_ladder_marks_source_as_reference_and_counts_saber_only():
    module = load_module()

    source_admissibility = {
        "completed": 1000,
        "pass": 65,
        "restricted": 0,
    }
    source_conditional = {
        "evaluable_samples": 65,
    }
    vin_results = {
        "results": {
            "Random Forest (SABER)": {"framework": "saber_skill", "collapse_flag": False},
            "GB (SABER)": {"framework": "saber_skill", "collapse_flag": False},
            "SVR (SABER)": {"framework": "saber_skill", "collapse_flag": True},
            "Random Forest": {"framework": "standalone", "collapse_flag": False},
        },
        "source_target_shift": {
            "duration_seconds": {"z_score": 12.5},
            "odometer_end_km": {"z_score": -15.0},
        },
    }
    vin_admissibility = {
        "completed": 321,
        "pass": 0,
        "restricted": 0,
    }
    vin_conditional = {
        "evaluable_samples": 0,
    }
    baticm_results = {
        "results": {
            "Random Forest (SABER)": {"framework": "saber_skill", "collapse_flag": False},
            "GB (SABER)": {"framework": "saber_skill", "collapse_flag": False},
            "SVR (SABER)": {"framework": "saber_skill", "collapse_flag": False},
            "Random Forest": {"framework": "standalone", "collapse_flag": False},
            "SVR": {"framework": "standalone", "collapse_flag": True},
        },
        "source_target_shift": {
            "duration_seconds": {"z_score": 9.0},
            "max_totalvoltage_v": {"z_score": 11.2},
        },
    }
    baticm_admissibility = {
        "completed": 1000,
        "pass": 146,
        "restricted": 0,
    }
    baticm_conditional = {
        "evaluable_samples": 146,
    }

    markdown = module.build_markdown(
        source_admissibility=source_admissibility,
        source_conditional=source_conditional,
        vin_results=vin_results,
        vin_admissibility=vin_admissibility,
        vin_conditional=vin_conditional,
        baticm_results=baticm_results,
        baticm_admissibility=baticm_admissibility,
        baticm_conditional=baticm_conditional,
        paths={
            "source_admissibility": Path("/tmp/source_adm.json"),
            "source_conditional": Path("/tmp/source_cond.json"),
            "vin_results": Path("/tmp/vin.json"),
            "vin_admissibility": Path("/tmp/vin_adm.json"),
            "vin_conditional": Path("/tmp/vin_cond.json"),
            "baticm_results": Path("/tmp/baticm.json"),
            "baticm_admissibility": Path("/tmp/baticm_adm.json"),
            "baticm_conditional": Path("/tmp/baticm_cond.json"),
        },
    )

    assert "generalization governance ladder" in markdown.lower()
    assert "`0.00 (reference)`" in markdown
    assert "`N/A (reference)`" in markdown
    assert "`2/3`" in markdown
    assert "`3/3`" in markdown
    assert "`15.00`" in markdown
    assert "`11.20`" in markdown
    assert "external targets" in markdown.lower()
    assert "cross-domain accuracy" in markdown.lower()
