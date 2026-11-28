from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path

import numpy as np
import pytest

from batteryclaw.audit_qlora import source as source_module
from batteryclaw.audit_qlora.source import (
    build_split_manifest,
    compute_parent_id,
    split_manifest_bytes,
    split_manifest_sha256,
    validate_split_manifest,
)


FIXTURE = Path("tests/fixtures/audit_qlora/selection_small.json")


def _selection() -> dict[str, object]:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def test_build_split_manifest_uses_numeric_vehicle_sort_and_mt19937() -> None:
    manifest = build_split_manifest(
        _selection(),
        seed=42,
        selection_manifest_sha256="f" * 64,
    )

    ordered = [
        "car_1",
        "car_2",
        "car_3",
        "car_4",
        "car_5",
        "car_6",
        "car_7",
        "car_8",
        "car_10",
        "car_11",
    ]
    expected_shuffle = list(ordered)
    np.random.RandomState(42).shuffle(expected_shuffle)

    assert manifest["shuffled_vehicle_ids"] == expected_shuffle
    assert set(manifest) == {
        "algorithm",
        "numpy_version",
        "parents",
        "python_version",
        "ratios",
        "schema_version",
        "seed",
        "selection_content_sha256",
        "selection_manifest_sha256",
        "shuffled_vehicle_ids",
        "vehicle_assignments",
    }
    assert manifest["selection_manifest_sha256"] == "f" * 64
    assert manifest["python_version"] == "3.13.0"
    assert manifest["numpy_version"] == "2.4.4"
    assert [row["vehicle_id"] for row in manifest["vehicle_assignments"]] == ordered

    assignments = {
        item["vehicle_id"]: item["split"] for item in manifest["vehicle_assignments"]
    }
    assert set(assignments[vehicle_id] for vehicle_id in expected_shuffle[:7]) == {
        "train"
    }
    assert assignments[expected_shuffle[7]] == "validation"
    assert set(assignments[vehicle_id] for vehicle_id in expected_shuffle[8:]) == {
        "test"
    }


def test_parent_ids_are_stable_hashes_over_full_source_identity() -> None:
    selection = _selection()
    manifest = build_split_manifest(selection, seed=42)
    first_entry = selection["selected"][0]
    expected = hashlib.sha256(
        "\0".join(
            [
                "0",
                "0",
                "0.pkl",
                "car_10",
                first_entry["sha256"],
            ]
        ).encode("utf-8")
    ).hexdigest()

    assert compute_parent_id(first_entry) == expected
    assert manifest["parents"][0]["parent_id"] == expected


def test_source_hash_drift_is_rejected() -> None:
    selection = _selection()
    changed = copy.deepcopy(selection)
    changed["selected"][0]["sha256"] = "0" * 64

    with pytest.raises(ValueError, match="selected_content_sha256 drift"):
        build_split_manifest(changed, seed=42)


def test_validate_split_manifest_requires_full_ordered_parent_keys() -> None:
    manifest = build_split_manifest(_selection(), seed=42)
    expected_parent_ids = [parent["parent_id"] for parent in manifest["parents"]]

    validate_split_manifest(manifest, expected_parent_ids=expected_parent_ids)

    missing = copy.deepcopy(manifest)
    missing["parents"] = missing["parents"][:-1]
    with pytest.raises(ValueError, match="ordered parent key set"):
        validate_split_manifest(missing, expected_parent_ids=expected_parent_ids)

    duplicate = copy.deepcopy(manifest)
    duplicate["parents"][-1] = duplicate["parents"][0]
    with pytest.raises(ValueError, match="duplicate parent_id"):
        validate_split_manifest(duplicate)


def test_production_validation_requires_exact_hash_and_counts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    manifest = build_split_manifest(_selection(), seed=42)

    with pytest.raises(ValueError, match="production split counts"):
        validate_split_manifest(manifest, production=True)

    monkeypatch.setattr(
        source_module,
        "PRODUCTION_SPLIT_COUNTS",
        {"train": 7, "validation": 1, "test": 2},
    )
    with pytest.raises(ValueError, match="production split manifest sha256"):
        validate_split_manifest(manifest, production=True)


def test_split_manifest_hash_is_over_frozen_pretty_json_file_bytes() -> None:
    manifest = build_split_manifest(
        _selection(),
        seed=42,
        selection_manifest_sha256="f" * 64,
    )

    payload = split_manifest_bytes(manifest)

    assert payload.endswith(b"\n")
    assert payload.startswith(b'{\n  "algorithm":')
    assert split_manifest_sha256(manifest) == hashlib.sha256(payload).hexdigest()
