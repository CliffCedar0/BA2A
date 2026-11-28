from __future__ import annotations

import json
import pickle
from collections import Counter
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from batteryclaw.audit_qlora.canonical import sha256_file
from batteryclaw.audit_qlora.config import load_config
from batteryclaw.audit_qlora.source import (
    build_split_manifest,
    compute_selected_content_sha256,
    split_manifest_bytes,
    split_manifest_sha256,
)
from batteryclaw.audit_qlora.teacher import (
    build_teacher_request,
    validate_teacher_completion,
)
from batteryclaw.audit_qlora.stages import (
    run_approve_freeze_stage,
    run_build_variants_stage,
    run_build_source_stage,
    run_build_dataset_stage,
    run_fit_evidence_stage,
    run_experiment_stage,
    run_generate_targets_stage,
    run_preflight_stage,
    run_select_stage,
    run_train_stage,
)
from tests.test_audit_qlora_preflight import FakeResolver


FIXTURE = Path("tests/fixtures/audit_qlora/selection_small.json")


def _write_selection(path: Path) -> dict[str, object]:
    selection = json.loads(FIXTURE.read_text(encoding="utf-8"))
    path.write_text(
        json.dumps(selection, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return selection


def _small_config(selection_path: Path, selection: dict[str, object]):
    base = load_config(Path("configs/audit_qlora/source1500.json"))
    split = build_split_manifest(
        selection,
        seed=base.seed,
        selection_manifest_sha256=sha256_file(selection_path),
    )
    parent_counts = Counter(row["split"] for row in split["parents"])
    vehicle_counts = Counter(row["split"] for row in split["vehicle_assignments"])
    return replace(
        base,
        parent_count=len(split["parents"]),
        total_inventory=int(selection["total_count"]),
        full_numeric_inventory_sha256=str(
            selection["filename_inventory_sha256"]
        ),
        label_sha256=str(selection["label_csv_sha256"]),
        selection_manifest_sha256=sha256_file(selection_path),
        selected_content_sha256=str(selection["selected_content_sha256"]),
        split_manifest_sha256=split_manifest_sha256(split),
        split_counts={key: parent_counts[key] for key in ("train", "validation", "test")},
        vehicle_counts={key: vehicle_counts[key] for key in ("train", "validation", "test")},
    )


def test_build_source_stage_writes_frozen_split_and_completion_marker(
    tmp_path: Path,
) -> None:
    selection_path = tmp_path / "selection.json"
    selection = _write_selection(selection_path)
    config = _small_config(selection_path, selection)

    result = run_build_source_stage(
        output_root=tmp_path / "run",
        selection_manifest_path=selection_path,
        config=config,
        stage_name="source",
    )

    stage = tmp_path / "run" / "source"
    assert (stage / "RUN_COMPLETE").exists()
    assert (stage / "source-split-manifest.json").read_bytes() == split_manifest_bytes(
        build_split_manifest(
            selection,
            seed=config.seed,
            selection_manifest_sha256=config.selection_manifest_sha256,
        )
    )
    manifest = json.loads((stage / "stage-manifest.json").read_text())
    assert result["stage_sha256"] == sha256_file(stage / "stage-manifest.json")
    assert manifest["outputs"]["source_split_manifest"]["sha256"] == (
        config.split_manifest_sha256
    )
    assert manifest["counts"]["parents"] == dict(config.split_counts)


def test_build_source_stage_rejects_selection_file_hash_drift(tmp_path: Path) -> None:
    selection_path = tmp_path / "selection.json"
    selection = _write_selection(selection_path)
    config = replace(
        _small_config(selection_path, selection),
        selection_manifest_sha256="0" * 64,
    )

    with pytest.raises(ValueError, match="selection manifest sha256 mismatch"):
        run_build_source_stage(
            output_root=tmp_path / "run",
            selection_manifest_path=selection_path,
            config=config,
            stage_name="source",
        )

    assert (tmp_path / "run" / "source.partial").exists()
    assert not (tmp_path / "run" / "source" / "RUN_COMPLETE").exists()


def test_preflight_requires_separate_hash_locked_approval(tmp_path: Path) -> None:
    config = load_config(Path("configs/audit_qlora/source1500.json"))

    pending = run_preflight_stage(
        output_root=tmp_path / "run",
        config=config,
        resolver=FakeResolver(),
        stage_name="preflight",
    )

    preflight = tmp_path / "run/preflight"
    assert (preflight / "RUN_COMPLETE").exists()
    assert (preflight / "AWAITING_APPROVAL").exists()
    assert not (preflight / "model-freeze-manifest.json").exists()

    approved = run_approve_freeze_stage(
        output_root=tmp_path / "run",
        preflight_stage_path=preflight,
        expected_pending_sha256=pending["pending_freeze_sha256"],
        operator="unit-test",
        approved_at="2026-07-12T00:00:00Z",
        stage_name="freeze",
    )

    freeze = tmp_path / "run/freeze"
    assert (freeze / "RUN_COMPLETE").exists()
    manifest = json.loads((freeze / "model-freeze-manifest.json").read_text())
    assert manifest["approval"]["operator"] == "unit-test"
    assert approved["approved_freeze_sha256"] == sha256_file(
        freeze / "model-freeze-manifest.json"
    )


def _write_lu_pkl(path: Path, *, car: int, mileage: float) -> None:
    time = np.array([0.0, 10.0, 20.0, 30.0, 40.0])
    voltage = np.array([3.70, 3.72, 3.75, 3.77, 3.80]) + car * 0.0001
    current = (
        np.array([-20.0, -21.0, -22.0, -20.0, -19.0])
        * (1.0 + car * 0.02)
    )
    soc = np.array([20.0, 30.0, 42.0, 55.0, 68.0])
    array = np.column_stack(
        [
            voltage,
            current,
            soc,
            voltage + 0.015 + car * 0.001,
            voltage - 0.012,
            np.array([25.0, 26.0, 26.5, 27.0, 27.5]),
            np.array([23.0, 24.0, 24.5, 25.0, 25.5]),
            time,
        ]
    )
    with path.open("wb") as stream:
        pickle.dump(0, stream)
        pickle.dump(0, stream)
        pickle.dump({}, stream)
        pickle.dump(
            (
                array,
                {
                    "car": car,
                    "mileage": mileage,
                    "label": f"{car % 2:02d}",
                },
            ),
            stream,
        )


def _evidence_fixture(tmp_path: Path):
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    selected = []
    for index in range(10):
        path = data_dir / f"{index}.pkl"
        _write_lu_pkl(path, car=index, mileage=10_000.0 + index * 1_000)
        selected.append(
            {
                "sample_index": index,
                "index": index,
                "filename": path.name,
                "vehicle_id": f"car_{index}",
                "sha256": sha256_file(path),
            }
        )
    selection = {
        "selected": selected,
        "selected_content_sha256": compute_selected_content_sha256(selected),
    }
    split = build_split_manifest(
        selection,
        selection_manifest_sha256="e" * 64,
    )
    source_stage = tmp_path / "run/source"
    source_stage.mkdir(parents=True)
    (source_stage / "source-split-manifest.json").write_bytes(
        split_manifest_bytes(split)
    )
    (source_stage / "RUN_COMPLETE").write_text("", encoding="utf-8")
    parent_counts = Counter(row["split"] for row in split["parents"])
    vehicle_counts = Counter(row["split"] for row in split["vehicle_assignments"])
    config = replace(
        load_config(Path("configs/audit_qlora/source1500.json")),
        parent_count=10,
        split_manifest_sha256=split_manifest_sha256(split),
        split_counts={key: parent_counts[key] for key in ("train", "validation", "test")},
        vehicle_counts={key: vehicle_counts[key] for key in ("train", "validation", "test")},
        record_counts={
            "train": parent_counts["train"] * 6,
            "validation": parent_counts["validation"] * 6,
            "test_per_model": parent_counts["test"] * 6,
        },
        primary_rows=parent_counts["test"] * 6 * 3,
    )
    return data_dir, source_stage, config


def test_fit_evidence_stage_loads_all_parents_and_fits_train_only(
    tmp_path: Path,
) -> None:
    data_dir, source_stage, config = _evidence_fixture(tmp_path)

    result = run_fit_evidence_stage(
        output_root=tmp_path / "run",
        source_stage_path=source_stage,
        data_dir=data_dir,
        config=config,
        frozen_run_timestamp="2026-07-12T00:00:00Z",
        stage_name="evidence",
    )

    stage = tmp_path / "run/evidence"
    assert (stage / "RUN_COMPLETE").exists()
    assert result["record_count"] == 10
    evidence_rows = (stage / "clean-evidence.jsonl").read_text().splitlines()
    assert len(evidence_rows) == 10
    factory_manifest = json.loads(
        (stage / "factory/evidence_factory_manifest.json").read_text()
    )
    assert factory_manifest["fleet_statistics"]["record_count"] == 7
    assert factory_manifest["split_counts_seen"] == {
        "test": 2,
        "train": 7,
        "validation": 1,
    }
    quantiles = json.loads((stage / "train-quantiles.json").read_text())
    assert quantiles["source_split"] == "train"
    assert quantiles["record_count"] == 7


def test_fit_evidence_stage_rejects_tampered_source_file(tmp_path: Path) -> None:
    data_dir, source_stage, config = _evidence_fixture(tmp_path)
    with (data_dir / "0.pkl").open("ab") as stream:
        stream.write(b"tamper")

    with pytest.raises(ValueError, match="source pkl sha256 mismatch"):
        run_fit_evidence_stage(
            output_root=tmp_path / "run",
            source_stage_path=source_stage,
            data_dir=data_dir,
            config=config,
            frozen_run_timestamp="2026-07-12T00:00:00Z",
            stage_name="evidence",
        )

    assert (tmp_path / "run/evidence.partial").exists()
    assert not (tmp_path / "run/evidence/RUN_COMPLETE").exists()


def test_build_variants_stage_writes_six_valid_rows_per_parent(
    tmp_path: Path,
) -> None:
    data_dir, source_stage, config = _evidence_fixture(tmp_path)
    run_fit_evidence_stage(
        output_root=tmp_path / "run",
        source_stage_path=source_stage,
        data_dir=data_dir,
        config=config,
        frozen_run_timestamp="2026-07-12T00:00:00Z",
        stage_name="evidence",
    )

    result = run_build_variants_stage(
        output_root=tmp_path / "run",
        evidence_stage_path=tmp_path / "run/evidence",
        config=config,
        stage_name="variants",
    )

    stage = tmp_path / "run/variants"
    assert (stage / "RUN_COMPLETE").exists()
    assert result["record_count"] == 60
    rows = [
        json.loads(line)
        for line in (stage / "variant-records.jsonl").read_text().splitlines()
    ]
    assert len(rows) == 60
    assert Counter(row["slot"] for row in rows) == {
        "clean": 10,
        "health_worse": 10,
        "health_better": 10,
        "text_mutation": 10,
        "representation_mutation": 10,
        "hard_negative": 10,
    }
    student_rows = (stage / "student-inputs.jsonl").read_text().splitlines()
    assert len(student_rows) == 60
    assert all("expected_relation" not in line for line in student_rows)
    assert all("soh_proxy" not in line for line in student_rows)
    for row in rows:
        request = build_teacher_request(
            row["student_input"],
            row["oracle_completion"],
        )
        validate_teacher_completion(request, row["oracle_completion"])


def test_generate_targets_stage_writes_all_train_and_validation_targets(
    tmp_path: Path,
) -> None:
    data_dir, source_stage, config = _evidence_fixture(tmp_path)
    run_fit_evidence_stage(
        output_root=tmp_path / "run",
        source_stage_path=source_stage,
        data_dir=data_dir,
        config=config,
        frozen_run_timestamp="2026-07-12T00:00:00Z",
        stage_name="evidence",
    )
    run_build_variants_stage(
        output_root=tmp_path / "run",
        evidence_stage_path=tmp_path / "run/evidence",
        config=config,
        stage_name="variants",
    )
    freeze = tmp_path / "run/freeze"
    freeze.mkdir()
    (freeze / "RUN_COMPLETE").write_text("", encoding="utf-8")
    (freeze / "model-freeze-manifest.json").write_text(
        json.dumps(
            {
                "teacher_model": {
                    "tag": "gpt-oss:20b",
                    "digest": "sha256:teacher",
                },
                "approval": {
                    "operator": "unit-test",
                    "approved_at": "2026-07-12T00:00:00Z",
                },
            }
        ),
        encoding="utf-8",
    )

    teacher_calls = 0

    def echo_locked_oracle(**kwargs):
        nonlocal teacher_calls
        teacher_calls += 1
        user_content = kwargs["messages"][-1]["content"]
        request = json.loads(user_content.split("Teacher request:\n", 1)[1])
        return json.dumps(request["locked_oracle"])

    result = run_generate_targets_stage(
        output_root=tmp_path / "run",
        variants_stage_path=tmp_path / "run/variants",
        freeze_stage_path=freeze,
        config=config,
        client=echo_locked_oracle,
        stage_name="targets",
    )

    stage = tmp_path / "run/targets"
    assert (stage / "RUN_COMPLETE").exists()
    assert result["target_count"] == 48
    assert result["split_counts"] == {"train": 42, "validation": 6}
    assert result["template_instantiated"] > 0
    assert teacher_calls < 48
    assert len((stage / "teacher-targets.jsonl").read_text().splitlines()) == 48


def test_build_dataset_stage_writes_equal_compute_training_plans(
    tmp_path: Path,
) -> None:
    data_dir, source_stage, config = _evidence_fixture(tmp_path)
    run_fit_evidence_stage(
        output_root=tmp_path / "run",
        source_stage_path=source_stage,
        data_dir=data_dir,
        config=config,
        frozen_run_timestamp="2026-07-12T00:00:00Z",
        stage_name="evidence",
    )
    run_build_variants_stage(
        output_root=tmp_path / "run",
        evidence_stage_path=tmp_path / "run/evidence",
        config=config,
        stage_name="variants",
    )
    freeze = tmp_path / "run/freeze"
    freeze.mkdir()
    (freeze / "RUN_COMPLETE").write_text("", encoding="utf-8")
    (freeze / "model-freeze-manifest.json").write_text(
        json.dumps(
            {
                "base_model": {"model_id": "Qwen/Qwen3-8B", "revision": "abc"},
                "teacher_model": {
                    "tag": "gpt-oss:20b",
                    "digest": "sha256:teacher",
                },
                "approval": {
                    "operator": "unit-test",
                    "approved_at": "2026-07-12T00:00:00Z",
                },
            }
        ),
        encoding="utf-8",
    )

    def echo_locked_oracle(**kwargs):
        request = json.loads(
            kwargs["messages"][-1]["content"].split("Teacher request:\n", 1)[1]
        )
        return json.dumps(request["locked_oracle"])

    run_generate_targets_stage(
        output_root=tmp_path / "run",
        variants_stage_path=tmp_path / "run/variants",
        freeze_stage_path=freeze,
        config=config,
        client=echo_locked_oracle,
        stage_name="targets",
    )

    class CompactTokenizer:
        def apply_chat_template(self, messages, **kwargs):
            return " ".join(message["content"] for message in messages)

        def encode(self, text, **kwargs):
            return list(range(len(text.split())))

    result = run_build_dataset_stage(
        output_root=tmp_path / "run",
        variants_stage_path=tmp_path / "run/variants",
        targets_stage_path=tmp_path / "run/targets",
        freeze_stage_path=freeze,
        config=config,
        tokenizer=CompactTokenizer(),
        model_layers=4,
        hidden_size=64,
        stage_name="dataset",
    )

    stage = tmp_path / "run/dataset"
    assert (stage / "RUN_COMPLETE").exists()
    assert result["record_count"] == 48
    assert result["sequence_length"] == 2048
    clean = json.loads((stage / "training-plan-clean.json").read_text())
    cfmut = json.loads((stage / "training-plan-cfmut.json").read_text())
    assert clean["microbatch_count"] == 42
    assert cfmut["microbatch_count"] == 42
    assert clean["dense_work"] == cfmut["dense_work"]


def test_train_stage_accepts_only_adapter_checkpoints_and_records_budget(
    tmp_path: Path,
) -> None:
    config = load_config(Path("configs/audit_qlora/source1500.json"))
    dataset = tmp_path / "run/dataset"
    dataset.mkdir(parents=True)
    (dataset / "RUN_COMPLETE").write_text("", encoding="utf-8")
    (dataset / "stage-manifest.json").write_text("{}", encoding="utf-8")
    joblib_records = [
        {"record_id": "parent:clean", "input_ids": [1], "labels": [1]}
    ]
    import joblib

    joblib.dump(joblib_records, dataset / "sft-records.joblib")
    (dataset / "training-plan-clean.json").write_text(
        json.dumps(
            {
                "microbatches": [{"record_id": "parent:clean"}],
                "padded_sequence_length": 2048,
                "optimizer_updates": 983,
                "checkpoint_steps": [246, 492, 738, 983],
            }
        ),
        encoding="utf-8",
    )
    freeze = tmp_path / "run/freeze"
    freeze.mkdir()
    (freeze / "RUN_COMPLETE").write_text("", encoding="utf-8")
    (freeze / "model-freeze-manifest.json").write_text(
        json.dumps(
            {
                "base_model": {"model_id": "Qwen/Qwen3-8B", "revision": "abc"},
                "approval": {"operator": "unit-test"},
            }
        ),
        encoding="utf-8",
    )

    class FakeBackend:
        def train(self, **kwargs):
            output_dir = kwargs["output_dir"]
            for step in (246, 492, 738, 983):
                checkpoint = output_dir / f"checkpoint-{step}"
                checkpoint.mkdir(parents=True)
                (checkpoint / "adapter_model.safetensors").write_bytes(b"adapter")
                (checkpoint / "adapter_config.json").write_text("{}")
            return {
                "peak_memory_gib": 12.5,
                "wall_hours": 1.5,
                "gpu_hours": 1.5,
                "trainable_parameters": 1_000_000,
                "total_parameters": 8_000_000_000,
            }

    result = run_train_stage(
        output_root=tmp_path / "run",
        dataset_stage_path=dataset,
        freeze_stage_path=freeze,
        config=config,
        backend=FakeBackend(),
        arm="clean",
        gpu_index=0,
        model_cache=tmp_path / "models",
        stage_name="train-clean",
    )

    stage = tmp_path / "run/train-clean"
    assert (stage / "RUN_COMPLETE").exists()
    assert result["checkpoint_steps"] == [246, 492, 738, 983]
    assert result["peak_memory_gib"] == 12.5


def test_select_stage_scores_all_validation_rows_and_uses_earliest_tie(
    tmp_path: Path,
) -> None:
    data_dir, source_stage, config = _evidence_fixture(tmp_path)
    run_fit_evidence_stage(
        output_root=tmp_path / "run",
        source_stage_path=source_stage,
        data_dir=data_dir,
        config=config,
        frozen_run_timestamp="2026-07-12T00:00:00Z",
        stage_name="evidence",
    )
    run_build_variants_stage(
        output_root=tmp_path / "run",
        evidence_stage_path=tmp_path / "run/evidence",
        config=config,
        stage_name="variants",
    )
    freeze = tmp_path / "run/freeze"
    freeze.mkdir()
    (freeze / "RUN_COMPLETE").write_text("", encoding="utf-8")
    (freeze / "model-freeze-manifest.json").write_text(
        json.dumps({"approval": {"operator": "unit-test"}}),
        encoding="utf-8",
    )
    train_stages = {}
    for arm in ("clean", "cfmut"):
        stage = tmp_path / f"run/train-{arm}"
        stage.mkdir()
        (stage / "RUN_COMPLETE").write_text("", encoding="utf-8")
        checkpoints = []
        for step in (246, 492, 738, 983):
            checkpoint = tmp_path / f"{arm}-{step}"
            checkpoint.mkdir()
            checkpoints.append({"step": step, "path": str(checkpoint)})
        (stage / "stage-manifest.json").write_text(
            json.dumps({"outputs": {"checkpoints": checkpoints}}),
            encoding="utf-8",
        )
        train_stages[arm] = stage

    class PerfectBackend:
        def load(self, **kwargs):
            self.adapters = kwargs["adapter_paths"]

        def generate(self, *, adapter_name, row):
            return row["oracle_completion"]

        def close(self):
            pass

    result = run_select_stage(
        output_root=tmp_path / "run",
        variants_stage_path=tmp_path / "run/variants",
        freeze_stage_path=freeze,
        train_clean_stage_path=train_stages["clean"],
        train_cfmut_stage_path=train_stages["cfmut"],
        config=config,
        backend=PerfectBackend(),
        model_cache=tmp_path / "models",
        gpu_index=0,
        stage_name="selection",
    )

    assert result["selected_steps"] == {"clean": 246, "cfmut": 246}
    assert result["validation_rows_per_candidate"] == 6
    assert (tmp_path / "run/selection/RUN_COMPLETE").exists()

    class NoGenerationBackend:
        def load(self, **kwargs):
            raise AssertionError("fixed-final selection must not load the model")

    fixed = run_select_stage(
        output_root=tmp_path / "run",
        variants_stage_path=tmp_path / "run/variants",
        freeze_stage_path=freeze,
        train_clean_stage_path=train_stages["clean"],
        train_cfmut_stage_path=train_stages["cfmut"],
        config=config,
        backend=NoGenerationBackend(),
        model_cache=tmp_path / "models",
        gpu_index=0,
        selection_mode="fixed-final",
        stage_name="selection-fixed",
    )
    assert fixed["selected_steps"] == {"clean": 983, "cfmut": 983}
    assert fixed["validation_rows_per_candidate"] == 0


def test_experiment_stage_runs_three_arms_on_every_test_variant(tmp_path: Path) -> None:
    data_dir, source_stage, config = _evidence_fixture(tmp_path)
    run_fit_evidence_stage(
        output_root=tmp_path / "run",
        source_stage_path=source_stage,
        data_dir=data_dir,
        config=config,
        frozen_run_timestamp="2026-07-12T00:00:00Z",
        stage_name="evidence",
    )
    run_build_variants_stage(
        output_root=tmp_path / "run",
        evidence_stage_path=tmp_path / "run/evidence",
        config=config,
        stage_name="variants",
    )
    freeze = tmp_path / "run/freeze"
    freeze.mkdir()
    (freeze / "RUN_COMPLETE").write_text("", encoding="utf-8")
    (freeze / "model-freeze-manifest.json").write_text(
        json.dumps({"approval": {"operator": "unit-test"}}),
        encoding="utf-8",
    )
    train_stages = {}
    for arm in ("clean", "cfmut"):
        stage = tmp_path / f"run/train-{arm}"
        stage.mkdir()
        (stage / "RUN_COMPLETE").write_text("", encoding="utf-8")
        checkpoint = tmp_path / f"{arm}-246"
        checkpoint.mkdir()
        (stage / "stage-manifest.json").write_text(
            json.dumps(
                {
                    "outputs": {
                        "checkpoints": [{"step": 246, "path": str(checkpoint)}]
                    }
                }
            ),
            encoding="utf-8",
        )
        train_stages[arm] = stage
    selection = tmp_path / "run/selection"
    selection.mkdir()
    (selection / "RUN_COMPLETE").write_text("", encoding="utf-8")
    (selection / "checkpoint-selections.json").write_text(
        json.dumps(
            {
                "clean": {"selected_step": 246},
                "cfmut": {"selected_step": 246},
            }
        ),
        encoding="utf-8",
    )
    (selection / "stage-manifest.json").write_text("{}", encoding="utf-8")

    class PerfectBackend:
        def load(self, **kwargs):
            self.adapters = kwargs["adapter_paths"]

        def generate(self, *, model_name, row):
            return row["oracle_completion"]

        def close(self):
            pass

    result = run_experiment_stage(
        output_root=tmp_path / "run",
        variants_stage_path=tmp_path / "run/variants",
        freeze_stage_path=freeze,
        selection_stage_path=selection,
        train_clean_stage_path=train_stages["clean"],
        train_cfmut_stage_path=train_stages["cfmut"],
        config=config,
        backend=PerfectBackend(),
        model_cache=tmp_path / "models",
        gpu_index=0,
        stage_name="experiment",
    )

    assert result["total_rows"] == 36
    assert result["rows_per_arm"] == {
        "qwen3-battery-base": 12,
        "qwen3-battery-clean-lora": 12,
        "qwen3-battery-cfmut-lora": 12,
    }
    assert (tmp_path / "run/experiment/report.md").exists()
