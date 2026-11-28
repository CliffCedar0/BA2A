from __future__ import annotations

import subprocess
import sys
import json
from pathlib import Path

import pytest

from batteryclaw.audit_qlora.cli import (
    REQUIRED_SUBCOMMANDS,
    build_parser,
    main,
    plan_stage,
)
from batteryclaw.audit_qlora.canonical import sha256_file
from batteryclaw.audit_qlora import stages as stages_module
from batteryclaw.audit_qlora.source import build_split_manifest, split_manifest_sha256


ROOT = Path(__file__).resolve().parents[1]


def test_cli_exposes_all_required_stage_subcommands() -> None:
    assert REQUIRED_SUBCOMMANDS == (
        "preflight",
        "approve-freeze",
        "build-source",
        "fit-evidence",
        "build-variants",
        "generate-targets",
        "build-dataset",
        "train",
        "select",
        "serve",
        "experiment",
        "validate",
        "run-all",
    )


def test_each_stage_supports_dry_run_and_rejects_mutable_latest() -> None:
    for command in REQUIRED_SUBCOMMANDS:
        result = plan_stage(
            command,
            dry_run=True,
            input_stage="/runs/source",
            input_hash="abc123",
        )
        assert result["dry_run"] is True
        assert "latest" not in str(result)

    with pytest.raises(ValueError, match="mutable latest"):
        plan_stage(
            "build-source",
            dry_run=True,
            input_stage="/runs/latest",
            input_hash="abc",
        )


def test_run_all_stops_after_freeze_until_approval_exists() -> None:
    result = plan_stage(
        "run-all",
        dry_run=True,
        input_stage="/runs/preflight",
        input_hash="abc",
    )

    assert result["next_action"] == "approve-freeze"
    assert result["stopped_after"] == "preflight"


def test_script_main_returns_zero_for_dry_run() -> None:
    assert (
        main(
            [
                "build-source",
                "--dry-run",
                "--input-stage",
                "/runs/source",
                "--input-hash",
                "abc",
            ]
        )
        == 0
    )


def test_script_entrypoint_bootstraps_repo_imports() -> None:
    result = subprocess.run(
        [
            sys.executable,
            "-S",
            "scripts/audit_qlora.py",
            "build-source",
            "--dry-run",
            "--input-stage",
            "/runs/source",
            "--input-hash",
            "abc",
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=True,
    )

    assert '"command": "build-source"' in result.stdout


def test_cli_exposes_legacy_credibility_subcommand() -> None:
    parser = build_parser()
    args = parser.parse_args(
        [
            "legacy-credibility",
            "--output-root",
            "/run",
            "--scored-rows",
            "/run/experiment/test-scored-rows.jsonl",
            "--variants",
            "/run/variants/variant-records.jsonl",
        ]
    )

    assert args.command == "legacy-credibility"


def test_legacy_credibility_command_dispatches_stage(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    called = {}

    def fake_run_legacy_credibility_stage(**kwargs):
        called.update(kwargs)
        return {"stage": "legacy-audit-credibility", "total_rows": 3}

    import batteryclaw.audit_qlora.legacy_credibility as legacy_credibility

    monkeypatch.setattr(
        legacy_credibility,
        "run_legacy_credibility_stage",
        fake_run_legacy_credibility_stage,
    )
    exit_code = main(
        [
            "legacy-credibility",
            "--output-root",
            str(tmp_path),
            "--scored-rows",
            str(tmp_path / "test-scored-rows.jsonl"),
            "--variants",
            str(tmp_path / "variant-records.jsonl"),
            "--no-production-counts",
        ]
    )

    assert exit_code == 0
    assert called["output_root"] == tmp_path
    assert called["enforce_production_counts"] is False
    assert "legacy-credibility" in called["command_line"]
    assert "--no-production-counts" in called["command_line"]


def test_build_source_command_executes_real_atomic_stage(tmp_path: Path) -> None:
    selection = json.loads(
        (ROOT / "tests/fixtures/audit_qlora/selection_small.json").read_text()
    )
    selection_path = tmp_path / "selection.json"
    selection_path.write_text(
        json.dumps(selection, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    split = build_split_manifest(
        selection,
        seed=42,
        selection_manifest_sha256=sha256_file(selection_path),
    )
    parent_counts = {
        key: sum(row["split"] == key for row in split["parents"])
        for key in ("train", "validation", "test")
    }
    vehicle_counts = {
        key: sum(row["split"] == key for row in split["vehicle_assignments"])
        for key in ("train", "validation", "test")
    }
    config = json.loads((ROOT / "configs/audit_qlora/source1500.json").read_text())
    config.update(
        {
            "parent_count": len(selection["selected"]),
            "total_inventory": selection["total_count"],
            "full_numeric_inventory_sha256": selection[
                "filename_inventory_sha256"
            ],
            "label_sha256": selection["label_csv_sha256"],
            "selected_content_sha256": selection["selected_content_sha256"],
            "selection_manifest_sha256": sha256_file(selection_path),
            "split_manifest_sha256": split_manifest_sha256(split),
            "split_counts": parent_counts,
            "vehicle_counts": vehicle_counts,
        }
    )
    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps(config), encoding="utf-8")

    exit_code = main(
        [
            "build-source",
            "--config",
            str(config_path),
            "--output-root",
            str(tmp_path / "run"),
            "--selection-manifest",
            str(selection_path),
            "--stage-name",
            "source",
            "--input-stage",
            "/runs/preflight",
            "--input-hash",
            "abc",
        ]
    )

    assert exit_code == 0
    assert (tmp_path / "run/source/RUN_COMPLETE").exists()


def test_fit_evidence_command_dispatches_stage_paths(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    called = {}

    def fake_run_fit_evidence_stage(**kwargs):
        called.update(kwargs)
        return {"stage": "fit-evidence", "stage_sha256": "abc"}

    monkeypatch.setattr(
        stages_module,
        "run_fit_evidence_stage",
        fake_run_fit_evidence_stage,
    )

    exit_code = main(
        [
            "fit-evidence",
            "--config",
            "configs/audit_qlora/source1500.json",
            "--output-root",
            str(tmp_path / "run"),
            "--source-stage",
            str(tmp_path / "run/source"),
            "--data-dir",
            str(tmp_path / "data"),
            "--frozen-run-timestamp",
            "2026-07-12T00:00:00Z",
            "--stage-name",
            "evidence",
            "--input-stage",
            str(tmp_path / "run/source"),
            "--input-hash",
            "abc",
        ]
    )

    assert exit_code == 0
    assert called["output_root"] == tmp_path / "run"
    assert called["source_stage_path"] == tmp_path / "run/source"
    assert called["data_dir"] == tmp_path / "data"
    assert called["frozen_run_timestamp"] == "2026-07-12T00:00:00Z"


def test_build_variants_command_dispatches_evidence_stage(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    called = {}

    def fake_run_build_variants_stage(**kwargs):
        called.update(kwargs)
        return {"stage": "build-variants", "stage_sha256": "abc"}

    monkeypatch.setattr(
        stages_module,
        "run_build_variants_stage",
        fake_run_build_variants_stage,
    )

    exit_code = main(
        [
            "build-variants",
            "--config",
            "configs/audit_qlora/source1500.json",
            "--output-root",
            str(tmp_path / "run"),
            "--evidence-stage",
            str(tmp_path / "run/evidence"),
            "--stage-name",
            "variants",
            "--input-stage",
            str(tmp_path / "run/evidence"),
            "--input-hash",
            "abc",
        ]
    )

    assert exit_code == 0
    assert called["output_root"] == tmp_path / "run"
    assert called["evidence_stage_path"] == tmp_path / "run/evidence"


def test_preflight_and_approval_commands_dispatch_separate_stages(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = []

    def fake_preflight(**kwargs):
        calls.append(("preflight", kwargs))
        return {"stage": "preflight", "pending_freeze_sha256": "pending"}

    def fake_approval(**kwargs):
        calls.append(("approval", kwargs))
        return {"stage": "approve-freeze", "approved_freeze_sha256": "approved"}

    monkeypatch.setattr(stages_module, "run_preflight_stage", fake_preflight)
    monkeypatch.setattr(stages_module, "run_approve_freeze_stage", fake_approval)

    assert main(
        [
            "preflight",
            "--config",
            "configs/audit_qlora/source1500.json",
            "--output-root",
            str(tmp_path / "run"),
            "--stage-name",
            "preflight",
        ]
    ) == 0
    assert main(
        [
            "approve-freeze",
            "--output-root",
            str(tmp_path / "run"),
            "--preflight-stage",
            str(tmp_path / "run/preflight"),
            "--pending-freeze-sha256",
            "pending",
            "--operator",
            "unit-test",
            "--approved-at",
            "2026-07-12T00:00:00Z",
            "--stage-name",
            "freeze",
        ]
    ) == 0

    assert calls[0][0] == "preflight"
    assert calls[0][1]["output_root"] == tmp_path / "run"
    assert calls[1][0] == "approval"
    assert calls[1][1]["expected_pending_sha256"] == "pending"
    assert calls[1][1]["operator"] == "unit-test"


def test_generate_targets_command_dispatches_ollama_client(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    called = {}

    def fake_generate_targets(**kwargs):
        called.update(kwargs)
        return {"stage": "generate-targets", "target_count": 48}

    monkeypatch.setattr(
        stages_module,
        "run_generate_targets_stage",
        fake_generate_targets,
    )

    assert main(
        [
            "generate-targets",
            "--config",
            "configs/audit_qlora/source1500.json",
            "--output-root",
            str(tmp_path / "run"),
            "--variants-stage",
            str(tmp_path / "run/variants"),
            "--freeze-stage",
            str(tmp_path / "run/freeze"),
            "--ollama-base-url",
            "http://127.0.0.1:11434/v1",
            "--stage-name",
            "targets",
            "--input-stage",
            str(tmp_path / "run/variants"),
            "--input-hash",
            "abc",
        ]
    ) == 0

    assert called["variants_stage_path"] == tmp_path / "run/variants"
    assert called["freeze_stage_path"] == tmp_path / "run/freeze"
    assert called["client"].base_url == "http://127.0.0.1:11434/v1/"


def test_build_dataset_parser_accepts_frozen_stage_paths(tmp_path: Path) -> None:
    args = build_parser().parse_args(
        [
            "build-dataset",
            "--config",
            "configs/audit_qlora/source1500.json",
            "--output-root",
            str(tmp_path / "run"),
            "--variants-stage",
            str(tmp_path / "run/variants"),
            "--targets-stage",
            str(tmp_path / "run/targets"),
            "--freeze-stage",
            str(tmp_path / "run/freeze"),
            "--model-cache",
            str(tmp_path / "models"),
            "--stage-name",
            "dataset",
            "--input-stage",
            str(tmp_path / "run/targets"),
            "--input-hash",
            "abc",
        ]
    )

    assert args.command == "build-dataset"
    assert args.targets_stage.endswith("/targets")
    assert args.model_cache.endswith("/models")


def test_train_parser_requires_explicit_arm_gpu_and_stage_paths(tmp_path: Path) -> None:
    args = build_parser().parse_args(
        [
            "train",
            "--config",
            "configs/audit_qlora/source1500.json",
            "--output-root",
            str(tmp_path / "run"),
            "--dataset-stage",
            str(tmp_path / "run/dataset"),
            "--freeze-stage",
            str(tmp_path / "run/freeze"),
            "--arm",
            "clean",
            "--gpu-index",
            "0",
            "--model-cache",
            str(tmp_path / "models"),
            "--stage-name",
            "train-clean",
            "--input-stage",
            str(tmp_path / "run/dataset"),
            "--input-hash",
            "abc",
        ]
    )

    assert args.arm == "clean"
    assert args.gpu_index == 0
    assert args.stage_name == "train-clean"


def test_select_parser_requires_both_training_stages(tmp_path: Path) -> None:
    args = build_parser().parse_args(
        [
            "select",
            "--config",
            "configs/audit_qlora/source1500.json",
            "--output-root",
            str(tmp_path / "run"),
            "--variants-stage",
            str(tmp_path / "run/variants"),
            "--freeze-stage",
            str(tmp_path / "run/freeze"),
            "--train-clean-stage",
            str(tmp_path / "run/train-clean"),
            "--train-cfmut-stage",
            str(tmp_path / "run/train-cfmut"),
            "--gpu-index",
            "0",
            "--model-cache",
            str(tmp_path / "models"),
            "--stage-name",
            "selection",
            "--input-stage",
            str(tmp_path / "run/train-cfmut"),
            "--input-hash",
            "abc",
        ]
    )

    assert args.train_clean_stage.endswith("train-clean")
    assert args.train_cfmut_stage.endswith("train-cfmut")


def test_experiment_parser_requires_selected_adapters_and_test_variants(
    tmp_path: Path,
) -> None:
    args = build_parser().parse_args(
        [
            "experiment",
            "--config",
            "configs/audit_qlora/source1500.json",
            "--output-root",
            str(tmp_path / "run"),
            "--variants-stage",
            str(tmp_path / "run/variants"),
            "--freeze-stage",
            str(tmp_path / "run/freeze"),
            "--selection-stage",
            str(tmp_path / "run/selection"),
            "--train-clean-stage",
            str(tmp_path / "run/train-clean"),
            "--train-cfmut-stage",
            str(tmp_path / "run/train-cfmut"),
            "--gpu-index",
            "0",
            "--model-cache",
            str(tmp_path / "models"),
            "--stage-name",
            "experiment",
            "--input-stage",
            str(tmp_path / "run/selection"),
            "--input-hash",
            "abc",
        ]
    )

    assert args.selection_stage.endswith("selection")
    assert args.stage_name == "experiment"
