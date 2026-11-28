from __future__ import annotations

import hashlib
import json
import pickle
import random
from pathlib import Path

import pytest

from scripts.build_lu_selection_manifest import build_manifest, write_manifest


def _write_pickle(path: Path, *, car: int, payload: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    objects = (
        {"payload": payload},
        [car, payload],
        f"fixture-{car}",
        (None, {"car": car}),
    )
    with path.open("wb") as stream:
        for obj in objects:
            pickle.dump(obj, stream, protocol=pickle.HIGHEST_PROTOCOL)


def _write_dataset(root: Path, *, count: int = 10) -> tuple[Path, Path]:
    data_dir = root / "data"
    for index in range(count):
        _write_pickle(
            data_dir / f"{index}.pkl",
            car=100 + index,
            payload=f"payload-{index}",
        )

    label_csv = root / "labels" / "label.csv"
    label_csv.parent.mkdir(parents=True, exist_ok=True)
    label_csv.write_text("car,label\n100,0\n101,1\n", encoding="utf-8")
    return data_dir, label_csv


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_build_manifest_uses_runner_sampling_and_records_hashes(tmp_path: Path) -> None:
    data_dir, label_csv = _write_dataset(tmp_path)

    manifest = build_manifest(data_dir, label_csv, sample_limit=4, seed=42)

    expected_indices = sorted(random.Random(42).sample(range(10), 4))
    expected_files = [data_dir / f"{index}.pkl" for index in expected_indices]
    expected_inventory = hashlib.sha256(
        "\0".join(f"{index}.pkl" for index in range(10)).encode("utf-8")
    ).hexdigest()

    assert set(manifest) == {
        "filename_inventory_sha256",
        "label_csv_sha256",
        "sample_limit",
        "seed",
        "selected",
        "selected_content_sha256",
        "selected_indices",
        "total_count",
    }
    assert manifest["total_count"] == 10
    assert manifest["sample_limit"] == 4
    assert manifest["seed"] == 42
    assert manifest["selected_indices"] == expected_indices
    assert manifest["label_csv_sha256"] == _sha256(label_csv)
    assert manifest["filename_inventory_sha256"] == expected_inventory

    selected = manifest["selected"]
    expected_selected_content = hashlib.sha256()
    for entry in selected:
        expected_selected_content.update(
            (
                f"{entry['sample_index']}\0{entry['index']}\0{entry['filename']}\0"
                f"{entry['vehicle_id']}\0{entry['sha256']}\n"
            ).encode()
        )
    assert (
        manifest["selected_content_sha256"]
        == expected_selected_content.hexdigest()
    )

    assert [entry["sample_index"] for entry in selected] == list(range(4))
    assert [entry["index"] for entry in selected] == expected_indices
    assert [entry["filename"] for entry in selected] == [
        path.name for path in expected_files
    ]
    assert [entry["vehicle_id"] for entry in selected] == [
        f"car_{100 + index}" for index in expected_indices
    ]
    assert [entry["sha256"] for entry in selected] == [
        _sha256(path) for path in expected_files
    ]


def test_build_manifest_sorts_filenames_by_numeric_stem(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    _write_pickle(data_dir / "10.pkl", car=110, payload="payload-10")
    _write_pickle(data_dir / "2.pkl", car=102, payload="payload-2")
    label_csv = tmp_path / "label.csv"
    label_csv.write_text("car,label\n102,0\n110,1\n", encoding="utf-8")

    manifest = build_manifest(data_dir, label_csv, sample_limit=2, seed=42)

    assert [entry["filename"] for entry in manifest["selected"]] == [
        "2.pkl",
        "10.pkl",
    ]


def test_build_manifest_preserves_glob_order_for_equal_numeric_stems(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    data_dir = tmp_path / "data"
    _write_pickle(data_dir / "1.pkl", car=101, payload="payload-1")
    _write_pickle(data_dir / "01.pkl", car=201, payload="payload-01")
    label_csv = tmp_path / "label.csv"
    label_csv.write_text("car,label\n101,0\n201,1\n", encoding="utf-8")

    filesystem_order = list(data_dir.glob("*.pkl"))
    secondary_order = sorted(
        filesystem_order,
        key=lambda path: (int(path.stem), path.name),
    )
    controlled_order = list(filesystem_order)
    if controlled_order == secondary_order:
        controlled_order.reverse()
    assert controlled_order != sorted(
        controlled_order,
        key=lambda path: (int(path.stem), path.name),
    )

    original_glob = Path.glob

    def glob_in_raw_order(path: Path, pattern: str):
        if path == data_dir and pattern == "*.pkl":
            return iter(controlled_order)
        return original_glob(path, pattern)

    monkeypatch.setattr(Path, "glob", glob_in_raw_order)
    raw_order = list(data_dir.glob("*.pkl"))
    expected_order = [
        path.name for path in sorted(raw_order, key=lambda path: int(path.stem))
    ]

    manifest = build_manifest(
        data_dir,
        label_csv,
        sample_limit=len(raw_order),
        seed=42,
    )

    assert [entry["filename"] for entry in manifest["selected"]] == expected_order


@pytest.mark.parametrize(
    ("sample_limit", "message"),
    [
        (0, "must be positive"),
        (-1, "must be positive"),
        (3, "exceeds file count"),
    ],
)
def test_build_manifest_rejects_invalid_sample_limits(
    tmp_path: Path,
    sample_limit: int,
    message: str,
) -> None:
    data_dir, label_csv = _write_dataset(tmp_path, count=2)

    with pytest.raises(ValueError, match=message):
        build_manifest(data_dir, label_csv, sample_limit=sample_limit, seed=42)


def test_manifest_is_location_independent_and_detects_selected_content_changes(
    tmp_path: Path,
) -> None:
    data_a, labels_a = _write_dataset(tmp_path / "dataset-a")
    data_b, labels_b = _write_dataset(tmp_path / "dataset-b")

    manifest_a = build_manifest(data_a, labels_a, sample_limit=4, seed=42)
    manifest_b = build_manifest(data_b, labels_b, sample_limit=4, seed=42)

    assert manifest_a == manifest_b

    changed_index = manifest_b["selected_indices"][0]
    _write_pickle(
        data_b / f"{changed_index}.pkl",
        car=100 + changed_index,
        payload="changed-selected-payload",
    )
    changed_manifest = build_manifest(data_b, labels_b, sample_limit=4, seed=42)

    assert (
        changed_manifest["filename_inventory_sha256"]
        == manifest_a["filename_inventory_sha256"]
    )
    assert (
        changed_manifest["selected_content_sha256"]
        != manifest_a["selected_content_sha256"]
    )
    assert [entry["vehicle_id"] for entry in changed_manifest["selected"]] == [
        entry["vehicle_id"] for entry in manifest_a["selected"]
    ]


def test_write_manifest_round_trips_canonical_json(tmp_path: Path) -> None:
    manifest = {
        "z_key": [3, 2, 1],
        "a_key": {"nested_z": True, "nested_a": "value"},
    }
    output = tmp_path / "nested" / "manifest.json"

    write_manifest(manifest, output)

    rendered = output.read_text(encoding="utf-8")
    assert json.loads(rendered) == manifest
    assert rendered == json.dumps(manifest, indent=2, sort_keys=True) + "\n"
