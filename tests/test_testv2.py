from __future__ import annotations

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "testV2.py"


def load_module():
    spec = spec_from_file_location("testV2", SCRIPT)
    module = module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_build_run_config_groups_outputs_by_formal_pilot_and_current_output(tmp_path: Path):
    module = load_module()
    args = module.parse_args(
        [
            "--output-dir",
            str(tmp_path / "run_v2"),
            "--pilot-n",
            "10",
            "--llm-model",
            "demo-model",
            "--print-plan",
        ]
    )

    config = module.build_run_config(args, project_root=ROOT, timestamp="20260330_010000")

    assert config.run_root == (tmp_path / "run_v2").resolve()
    assert config.formal_root == config.run_root / "formal_results"
    assert config.pilot_root == config.run_root / "pilot_validation"
    assert config.current_output_root == config.run_root / "current_output"
    assert config.pilot_n == 10
    assert config.llm_model == "demo-model"
    assert config.selected_groups == ("formal", "pilot", "assemble")


def test_build_plan_matches_current_output_table_groups(tmp_path: Path):
    module = load_module()
    args = module.parse_args(
        [
            "--output-dir",
            str(tmp_path / "run_v2"),
            "--groups",
            "formal,pilot,assemble",
        ]
    )
    config = module.build_run_config(args, project_root=ROOT, timestamp="20260330_010000")

    plan = module.build_execution_plan(config)
    labels = [step["label"] for step in plan]

    assert "formal: source benchmark + source audit + source/cross timing report" in labels
    assert "formal: cross-dataset transfer timing inputs" in labels
    assert "formal: robustness audit" in labels
    assert "pilot: rf vs rf(saber) compare (n=10)" in labels
    assert "pilot: validator-only recompute" in labels
    assert "assemble: current_output packaging" in labels


def test_run_formal_passes_sample_limit_and_md_export_flags(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    module = load_module()
    args = module.parse_args(
        [
            "--output-dir",
            str(tmp_path / "run_v2"),
            "--n",
            "123",
        ]
    )
    config = module.build_run_config(args, project_root=ROOT, timestamp="20260330_010000")
    module.ensure_dirs(config)

    calls = []

    def fake_run_logged(cmd, *, cwd, env, log_path, label):
        calls.append({"cmd": cmd, "env": dict(env), "label": label, "log_path": log_path})

    monkeypatch.setattr(module, "_run_logged", fake_run_logged)

    module._run_formal(config)

    assert len(calls) == 5
    source_call = calls[0]
    cross_call = calls[1]
    robust_call = calls[2]

    assert source_call["env"]["BATTERYCLAW_N_SAMPLES"] == "123"
    assert source_call["env"]["BATTERYCLAW_EXPORT_FULL_SOURCE_AUDITS"] == "1"
    assert source_call["env"]["BATTERYCLAW_SOURCE_OUTPUT_DIR"].endswith("/formal_results/raw/source")
    assert cross_call["env"]["BATTERYCLAW_N_SAMPLES"] == "123"
    assert robust_call["env"]["BATTERYCLAW_N_SAMPLES"] == "123"
    assert robust_call["env"]["BATTERYCLAW_EXPORT_ROBUSTNESS_AUDITS"] == "1"
