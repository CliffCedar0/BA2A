from __future__ import annotations

import json
from pathlib import Path

import pytest

from batteryclaw.audit_qlora.canonical import atomic_stage, canonical_bytes
from batteryclaw.audit_qlora.config import load_config


def test_source1500_config_is_frozen() -> None:
    cfg = load_config(Path("configs/audit_qlora/source1500.json"))
    assert cfg.parent_count == 1500
    assert cfg.split_counts == {"train": 983, "validation": 323, "test": 194}
    assert (
        cfg.split_manifest_sha256
        == "a1be4afc4e069e6d52d4afd2df419fa83a76fb46c86fd68865cb7df682b462f8"
    )
    assert cfg.models.logical_models == (
        "qwen3-battery-base",
        "qwen3-battery-clean-lora",
        "qwen3-battery-cfmut-lora",
    )
    with pytest.raises(TypeError):
        cfg.split_counts["train"] = 0  # type: ignore[index]


def test_atomic_stage_marks_complete_only_after_validation(tmp_path: Path) -> None:
    with atomic_stage(tmp_path, "source") as stage:
        (stage / "manifest.json").write_text("{}")
    assert (tmp_path / "source" / "RUN_COMPLETE").exists()


def test_atomic_stage_failure_keeps_partial_and_never_marks_complete(
    tmp_path: Path,
) -> None:
    with pytest.raises(RuntimeError, match="boom"):
        with atomic_stage(tmp_path, "source") as stage:
            (stage / "manifest.json").write_text("{}")
            raise RuntimeError("boom")

    assert (tmp_path / "source.partial").exists()
    assert not (tmp_path / "source").exists()
    assert not (tmp_path / "source" / "RUN_COMPLETE").exists()
    status = json.loads((tmp_path / "source.partial" / "exit_status.json").read_text())
    assert status["ok"] is False
    assert status["exception_type"] == "RuntimeError"


def test_canonical_bytes_sort_keys_without_extra_whitespace() -> None:
    assert canonical_bytes({"z": 1, "a": [True, None]}) == b'{"a":[true,null],"z":1}'


def test_config_rejects_unknown_keys_and_bool_integer_fields(tmp_path: Path) -> None:
    config_path = Path("configs/audit_qlora/source1500.json")
    raw = json.loads(config_path.read_text())

    unknown_path = tmp_path / "unknown.json"
    unknown = dict(raw)
    unknown["extra"] = "not allowed"
    unknown_path.write_text(json.dumps(unknown), encoding="utf-8")
    with pytest.raises(ValueError, match="unknown config key"):
        load_config(unknown_path)

    bool_path = tmp_path / "bool.json"
    bool_value = dict(raw)
    bool_value["parent_count"] = True
    bool_path.write_text(json.dumps(bool_value), encoding="utf-8")
    with pytest.raises(TypeError, match="parent_count must be an integer"):
        load_config(bool_path)

    split_path = tmp_path / "split-extra.json"
    split_extra = dict(raw)
    split_extra["split_counts"] = {**raw["split_counts"], "holdout": 0}
    split_path.write_text(json.dumps(split_extra), encoding="utf-8")
    with pytest.raises(ValueError, match="unknown split_counts key"):
        load_config(split_path)
