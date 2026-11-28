from __future__ import annotations

import os
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def _env() -> dict[str, str]:
    env = os.environ.copy()
    env.update(
        {
            "BASTION_HOST": "bastion.example",
            "TARGET_HOST": "target.example",
            "AUDIT_QLORA_SELECTION_MANIFEST": "/tmp/selection.json",
            "AUDIT_QLORA_SPLIT_MANIFEST": "/tmp/split.json",
        }
    )
    return env


def test_deploy_script_dry_run_uses_immutable_release_path_without_credentials() -> None:
    script = ROOT / "scripts" / "deploy_audit_qlora_release.sh"
    result = subprocess.run(
        ["bash", str(script), "--dry-run", "--release", "abc123"],
        cwd=ROOT,
        env=_env(),
        text=True,
        capture_output=True,
        check=True,
    )
    content = script.read_text(encoding="utf-8").lower()

    assert "/mnt/data3/weisong/weisong2.0/EVA-Batt/releases/abc123" in result.stdout
    assert "password" not in content
    assert "merged" not in content
    assert "gguf" not in content
    assert "AUDIT_QLORA_SELECTION_MANIFEST" in result.stdout
    assert "AUDIT_QLORA_SPLIT_MANIFEST" in result.stdout


def test_server_orchestrator_dry_run_records_one_worker_and_source1500() -> None:
    script = ROOT / "scripts" / "run_audit_qlora_server1500.sh"
    result = subprocess.run(
        ["bash", str(script), "--dry-run", "--stage", "run-all"],
        cwd=ROOT,
        env=_env(),
        text=True,
        capture_output=True,
        check=True,
    )
    content = script.read_text(encoding="utf-8")

    assert "source1500" in result.stdout
    assert "workers=1" in result.stdout
    assert "logs/" in result.stdout
    assert "RUN_COMPLETE" in content
    assert "kill -9" not in content


def test_deployment_scripts_pass_bash_syntax_check() -> None:
    subprocess.run(
        [
            "bash",
            "-n",
            "scripts/deploy_audit_qlora_release.sh",
            "scripts/run_audit_qlora_server1500.sh",
        ],
        cwd=ROOT,
        check=True,
    )
