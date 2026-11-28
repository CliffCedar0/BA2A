from __future__ import annotations

import hashlib
import json
import math
import re
from collections import Counter
from typing import Any

import numpy as np

from .canonical import canonical_bytes, sha256_bytes


PRODUCTION_SPLIT_MANIFEST_SHA256 = (
    "a1be4afc4e069e6d52d4afd2df419fa83a76fb46c86fd68865cb7df682b462f8"
)
PRODUCTION_SPLIT_COUNTS = {"train": 983, "validation": 323, "test": 194}
FROZEN_SPLIT_PYTHON_VERSION = "3.13.0"
FROZEN_SPLIT_NUMPY_VERSION = "2.4.4"
SPLIT_ALGORITHM = (
    "numeric_vehicle_id_ascending_then_numpy_randomstate_mt19937_shuffle_"
    "then_floor_70_15_remainder"
)


def build_split_manifest(
    selection_manifest: dict[str, Any],
    seed: int = 42,
    *,
    selection_manifest_sha256: str | None = None,
    python_version: str = FROZEN_SPLIT_PYTHON_VERSION,
    numpy_version: str = FROZEN_SPLIT_NUMPY_VERSION,
) -> dict[str, Any]:
    selected = _selected_entries(selection_manifest)
    expected_content = selection_manifest.get("selected_content_sha256")
    actual_content = compute_selected_content_sha256(selected)
    if expected_content != actual_content:
        raise ValueError(
            "selected_content_sha256 drift: "
            f"expected {expected_content}, recomputed {actual_content}"
        )

    vehicle_ordering = sorted(
        {str(entry["vehicle_id"]) for entry in selected},
        key=_numeric_vehicle_key,
    )
    shuffled_vehicle_ids = list(vehicle_ordering)
    np.random.RandomState(seed).shuffle(shuffled_vehicle_ids)

    train_count = math.floor(0.70 * len(shuffled_vehicle_ids))
    validation_count = math.floor(0.15 * len(shuffled_vehicle_ids))
    train_vehicles = set(shuffled_vehicle_ids[:train_count])
    validation_vehicles = set(
        shuffled_vehicle_ids[train_count : train_count + validation_count]
    )

    vehicle_to_split: dict[str, str] = {}
    for vehicle_id in shuffled_vehicle_ids:
        if vehicle_id in train_vehicles:
            split = "train"
        elif vehicle_id in validation_vehicles:
            split = "validation"
        else:
            split = "test"
        vehicle_to_split[vehicle_id] = split
    vehicle_assignments = [
        {"vehicle_id": vehicle_id, "split": vehicle_to_split[vehicle_id]}
        for vehicle_id in vehicle_ordering
    ]

    parents = []
    for entry in selected:
        vehicle_id = str(entry["vehicle_id"])
        parents.append(
            {
                "parent_id": compute_parent_id(entry),
                "sample_index": _int(entry["sample_index"], "sample_index"),
                "source_index": _int(entry["index"], "index"),
                "filename": str(entry["filename"]),
                "vehicle_id": vehicle_id,
                "source_sha256": str(entry["sha256"]),
                "split": vehicle_to_split[vehicle_id],
            }
        )

    return {
        "algorithm": SPLIT_ALGORITHM,
        "numpy_version": numpy_version,
        "parents": parents,
        "python_version": python_version,
        "ratios": {"train": 0.70, "validation": 0.15, "test": 0.15},
        "schema_version": "lu-source-split/v1",
        "seed": seed,
        "selection_content_sha256": actual_content,
        "selection_manifest_sha256": selection_manifest_sha256
        or sha256_bytes(canonical_bytes(selection_manifest)),
        "shuffled_vehicle_ids": shuffled_vehicle_ids,
        "vehicle_assignments": vehicle_assignments,
    }


def compute_parent_id(entry: dict[str, Any]) -> str:
    parts = [
        str(_int(entry["sample_index"], "sample_index")),
        str(_int(entry["index"], "index")),
        str(entry["filename"]),
        str(entry["vehicle_id"]),
        str(entry["sha256"]),
    ]
    return hashlib.sha256("\0".join(parts).encode("utf-8")).hexdigest()


def compute_selected_content_sha256(selected: list[dict[str, Any]]) -> str:
    digest = hashlib.sha256()
    for entry in selected:
        digest.update(
            (
                f"{_int(entry['sample_index'], 'sample_index')}\0"
                f"{_int(entry['index'], 'index')}\0"
                f"{entry['filename']}\0{entry['vehicle_id']}\0{entry['sha256']}\n"
            ).encode("utf-8")
        )
    return digest.hexdigest()


def validate_split_manifest(
    manifest: dict[str, Any],
    *,
    expected_parent_ids: list[str] | None = None,
    production: bool = False,
) -> None:
    if manifest.get("schema_version") != "lu-source-split/v1":
        raise ValueError("split manifest schema_version must be lu-source-split/v1")

    parents = manifest.get("parents")
    if not isinstance(parents, list):
        raise TypeError("split manifest parents must be a list")

    parent_ids = []
    for parent in parents:
        if not isinstance(parent, dict):
            raise TypeError("split manifest parent entries must be objects")
        parent_id = parent.get("parent_id")
        if not isinstance(parent_id, str):
            raise TypeError("split manifest parent_id must be a string")
        parent_ids.append(parent_id)

    if len(parent_ids) != len(set(parent_ids)):
        raise ValueError("duplicate parent_id in split manifest")
    if expected_parent_ids is not None and parent_ids != expected_parent_ids:
        raise ValueError("split manifest ordered parent key set mismatch")

    actual_counts = Counter(parent["split"] for parent in parents)
    split_counts = {
        "train": actual_counts["train"],
        "validation": actual_counts["validation"],
        "test": actual_counts["test"],
    }
    if production:
        if split_counts != PRODUCTION_SPLIT_COUNTS:
            raise ValueError(
                "production split counts must be "
                f"{PRODUCTION_SPLIT_COUNTS}, got {split_counts}"
            )
        actual_sha = split_manifest_sha256(manifest)
        if actual_sha != PRODUCTION_SPLIT_MANIFEST_SHA256:
            raise ValueError(
                "production split manifest sha256 mismatch: "
                f"expected {PRODUCTION_SPLIT_MANIFEST_SHA256}, got {actual_sha}"
            )


def split_manifest_sha256(manifest: dict[str, Any]) -> str:
    return sha256_bytes(split_manifest_bytes(manifest))


def split_manifest_bytes(manifest: dict[str, Any]) -> bytes:
    return (
        json.dumps(
            manifest,
            allow_nan=False,
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")


def _selected_entries(selection_manifest: dict[str, Any]) -> list[dict[str, Any]]:
    selected = selection_manifest.get("selected")
    if not isinstance(selected, list):
        raise TypeError("selection manifest selected must be a list")
    entries: list[dict[str, Any]] = []
    for index, entry in enumerate(selected):
        if not isinstance(entry, dict):
            raise TypeError(f"selection entry {index} must be an object")
        for key in ("sample_index", "index", "filename", "vehicle_id", "sha256"):
            if key not in entry:
                raise ValueError(f"selection entry {index} missing {key}")
        entries.append(entry)
    return entries


def _numeric_vehicle_key(vehicle_id: str) -> tuple[str, int, str]:
    match = re.match(r"^(.*?)(\d+)$", vehicle_id)
    if not match:
        return (vehicle_id, -1, vehicle_id)
    return (match.group(1), int(match.group(2)), vehicle_id)


def _int(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{field} must be an integer")
    return value
