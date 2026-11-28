from __future__ import annotations

import importlib.util
import shutil
from pathlib import Path


RUNNER = (
    Path(__file__).resolve().parents[1]
    / "scripts"
    / "run_source_rf_vs_rf_saber_llm_compare.py"
)


def test_runner_paths_follow_relocated_repository(tmp_path: Path) -> None:
    relocated_root = tmp_path / "release"
    relocated_scripts = relocated_root / "scripts"
    relocated_scripts.mkdir(parents=True)
    relocated_runner = relocated_scripts / RUNNER.name
    shutil.copy2(RUNNER, relocated_runner)

    spec = importlib.util.spec_from_file_location(
        "relocated_three_arm_runner", relocated_runner
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    assert module.ROOT == relocated_root
    assert module.SOURCE_SCRIPT == relocated_scripts / "a2a_vs_standalone.py"
    assert module.REPORT_SCRIPT == (
        relocated_scripts / "build_source_rf_vs_rf_saber_llm_compare_report.py"
    )
