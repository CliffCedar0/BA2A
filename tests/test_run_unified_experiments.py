from __future__ import annotations

from argparse import Namespace
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "run_unified_experiments.py"


def load_module():
    spec = spec_from_file_location("run_unified_experiments", SCRIPT)
    module = module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_build_run_config_uses_full_dataset_by_default(tmp_path: Path):
    module = load_module()
    args = module.parse_args(
        [
            "--lu-data-dir",
            str(tmp_path / "lu_data"),
            "--lu-label-csv",
            str(tmp_path / "labels.csv"),
            "--liu-csv",
            str(tmp_path / "vin93.csv"),
            "--baticm-csv-dir",
            str(tmp_path / "baticm"),
            "--output-dir",
            str(tmp_path / "run"),
        ]
    )

    config = module.build_run_config(args, project_root=ROOT, timestamp="20260404_120000")

    assert config.sample_limit is None
    assert config.run_root == (tmp_path / "run").resolve()
    assert config.formal_root == config.run_root / "formal_results"
    assert config.current_output_root == config.run_root / "current_output"
    assert config.cross_vin93_results_dir == config.formal_raw_root / "cross_vin93"
    assert config.cross_baticm_results_dir == config.formal_raw_root / "cross_baticm"
    assert config.selected_groups == ("formal", "assemble")


def test_validate_config_requires_baticm_dir_for_formal(tmp_path: Path):
    module = load_module()
    args = module.parse_args(
        [
            "--lu-data-dir",
            str(tmp_path / "lu_data"),
            "--lu-label-csv",
            str(tmp_path / "labels.csv"),
            "--liu-csv",
            str(tmp_path / "vin93.csv"),
        ]
    )
    config = module.build_run_config(args, project_root=ROOT, timestamp="20260404_120000")

    with pytest.raises(ValueError, match="baticm"):
        module.validate_config(config)


def test_build_execution_plan_includes_baticm_formal_steps(tmp_path: Path):
    module = load_module()
    args = module.parse_args(
        [
            "--lu-data-dir",
            str(tmp_path / "lu_data"),
            "--lu-label-csv",
            str(tmp_path / "labels.csv"),
            "--liu-csv",
            str(tmp_path / "vin93.csv"),
            "--baticm-csv-dir",
            str(tmp_path / "baticm"),
        ]
    )
    config = module.build_run_config(args, project_root=ROOT, timestamp="20260404_120000")

    labels = [step["label"] for step in module.build_execution_plan(config)]

    assert "formal: source full benchmark + full source audit export" in labels
    assert "formal: vin93 cross-dataset transfer + full audit export" in labels
    assert "formal: BatICM cross-dataset transfer + full audit export" in labels
    assert "formal: robustness full numeric + full audit export" in labels
    assert "assemble: current_output packaging" in labels


def test_run_formal_passes_full_llm_export_flags_and_paths(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    module = load_module()
    args = module.parse_args(
        [
            "--lu-data-dir",
            str(tmp_path / "lu_data"),
            "--lu-label-csv",
            str(tmp_path / "labels.csv"),
            "--liu-csv",
            str(tmp_path / "vin93.csv"),
            "--baticm-csv-dir",
            str(tmp_path / "baticm"),
            "--output-dir",
            str(tmp_path / "run"),
            "--llm-model",
            "qwen3.5:9b",
            "--ollama-base-url",
            "http://server:11434/v1",
            "--openai-api-key",
            "server-key",
            "--n",
            "123",
        ]
    )
    config = module.build_run_config(args, project_root=ROOT, timestamp="20260404_120000")
    module.ensure_dirs(config)

    calls = []

    def fake_run_logged(cmd, *, cwd, env, log_path, label):
        calls.append({"cmd": cmd, "env": dict(env), "label": label, "log_path": log_path})

    monkeypatch.setattr(module, "_run_logged", fake_run_logged)

    module._run_formal(config)

    assert len(calls) == 6
    source_call, vin_call, baticm_call, robust_call, timing_call, report_call = calls

    assert source_call["env"]["BATTERYCLAW_EXPORT_FULL_SOURCE_AUDITS"] == "1"
    assert source_call["env"]["BATTERYCLAW_N_SAMPLES"] == "123"
    assert source_call["env"]["BATTERYCLAW_LLM_MODEL"] == "qwen3.5:9b"
    assert source_call["env"]["OPENAI_BASE_URL"] == "http://server:11434/v1"
    assert source_call["env"]["OPENAI_API_KEY"] == "server-key"

    assert vin_call["env"]["BATTERYCLAW_CROSS_OUTPUT_DIR"].endswith("/formal_results/raw/cross_vin93")
    assert "--liu-csv" in vin_call["cmd"]
    assert str(tmp_path / "vin93.csv") in vin_call["cmd"]

    assert "--baticm-csv-dir" in baticm_call["cmd"]
    assert str(tmp_path / "baticm") in baticm_call["cmd"]

    assert robust_call["env"]["BATTERYCLAW_EXPORT_ROBUSTNESS_AUDITS"] == "1"
    assert robust_call["env"]["BATTERYCLAW_ROBUSTNESS_LLM_MAX_CASES"] == "all"

    assert report_call["cmd"][1].endswith("scripts/build_experiment_report.py")


def test_base_env_omits_sample_limit_when_full_dataset(tmp_path: Path):
    module = load_module()
    args = module.parse_args(
        [
            "--lu-data-dir",
            str(tmp_path / "lu_data"),
            "--lu-label-csv",
            str(tmp_path / "labels.csv"),
            "--liu-csv",
            str(tmp_path / "vin93.csv"),
            "--baticm-csv-dir",
            str(tmp_path / "baticm"),
        ]
    )
    config = module.build_run_config(args, project_root=ROOT, timestamp="20260404_120000")

    env = module._base_env(config)

    assert "BATTERYCLAW_N_SAMPLES" not in env
    assert env["BATTERYCLAW_LLM_MODEL"] == "qwen3.5:9b"
