from __future__ import annotations

from argparse import Namespace
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
A2A_SCRIPT = ROOT / "scripts" / "a2a_vs_standalone.py"
RUNNER_SCRIPT = ROOT / "test.py"


def load_module(path: Path, name: str):
    spec = spec_from_file_location(name, path)
    module = module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_choose_sample_indices_supports_full_dataset():
    module = load_module(A2A_SCRIPT, "a2a_vs_standalone_for_runner_tests")

    indices = module.choose_sample_indices(total_count=5, sample_limit=None, seed=42)

    assert indices == [0, 1, 2, 3, 4]


def test_choose_sample_indices_is_deterministic_for_subsample():
    module = load_module(A2A_SCRIPT, "a2a_vs_standalone_for_runner_tests_seeded")

    indices = module.choose_sample_indices(total_count=10, sample_limit=4, seed=42)

    assert indices == [0, 1, 4, 9]


def test_build_run_config_uses_full_dataset_by_default(tmp_path: Path):
    module = load_module(RUNNER_SCRIPT, "battery_a2a_unified_test_runner")

    args = Namespace(n=None, llm_model="qwen2.5:7b", output_dir=None, include_baseline_robustness=False)
    config = module.build_run_config(args, project_root=ROOT, timestamp="20260328_230000")

    assert config.sample_limit is None
    assert config.run_root == ROOT / "results" / "runs" / "20260328_230000"
    assert config.report_root == config.run_root / "report"
    assert config.raw_root == config.run_root / "raw"
    assert config.summary_root == config.run_root / "summary"


def test_build_run_config_respects_explicit_sample_limit(tmp_path: Path):
    module = load_module(RUNNER_SCRIPT, "battery_a2a_unified_test_runner_n")

    args = Namespace(
        n=1000,
        llm_model="qwen2.5:7b",
        output_dir=str(tmp_path / "custom-run"),
        include_baseline_robustness=False,
    )
    config = module.build_run_config(args, project_root=ROOT, timestamp="20260328_230000")

    assert config.sample_limit == 1000
    assert config.run_root == (tmp_path / "custom-run").resolve()
    assert config.source_results_dir == config.raw_root / "source"
    assert config.cross_results_dir == config.raw_root / "cross_dataset"
    assert config.robustness_results_dir == config.raw_root / "robustness"
