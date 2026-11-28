#!/usr/bin/env python3
"""Build a portable manifest for a deterministic Lu dataset selection."""

from __future__ import annotations

import argparse
import hashlib
import json
import pickle
import random
from collections.abc import Sequence
from pathlib import Path


_CHUNK_SIZE = 1024 * 1024
_SUMMARY_KEYS = (
    "total_count",
    "sample_limit",
    "seed",
    "label_csv_sha256",
    "filename_inventory_sha256",
    "selected_content_sha256",
)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(_CHUNK_SIZE):
            digest.update(chunk)
    return digest.hexdigest()


def _vehicle_id(path: Path) -> str:
    objects = []
    with path.open("rb") as stream:
        while True:
            try:
                objects.append(pickle.load(stream))
            except EOFError:
                break

    if len(objects) < 4:
        raise ValueError(f"{path.name} contains fewer than four pickle objects")

    metadata = dict(objects[3][1])
    return f"car_{int(metadata['car'])}"


def build_manifest(
    data_dir: Path,
    label_csv: Path,
    sample_limit: int = 1000,
    seed: int = 42,
) -> dict:
    files = sorted(data_dir.glob("*.pkl"), key=lambda path: int(path.stem))
    total_count = len(files)

    if sample_limit <= 0:
        raise ValueError("sample_limit must be positive")
    if sample_limit > total_count:
        raise ValueError(
            f"sample_limit ({sample_limit}) exceeds file count ({total_count})"
        )

    selected_indices = sorted(
        random.Random(seed).sample(range(total_count), sample_limit)
    )
    filename_inventory_sha256 = hashlib.sha256(
        "\0".join(path.name for path in files).encode("utf-8")
    ).hexdigest()

    selected = []
    combined = hashlib.sha256()
    for sample_index, index in enumerate(selected_indices):
        path = files[index]
        vehicle_id = _vehicle_id(path)
        file_digest = _sha256_file(path)
        selected.append(
            {
                "sample_index": sample_index,
                "index": index,
                "filename": path.name,
                "vehicle_id": vehicle_id,
                "sha256": file_digest,
            }
        )
        combined.update(
            f"{sample_index}\0{index}\0{path.name}\0{vehicle_id}\0{file_digest}\n".encode()
        )

    return {
        "total_count": total_count,
        "sample_limit": sample_limit,
        "seed": seed,
        "label_csv_sha256": _sha256_file(label_csv),
        "filename_inventory_sha256": filename_inventory_sha256,
        "selected_indices": selected_indices,
        "selected_content_sha256": combined.hexdigest(),
        "selected": selected,
    }


def write_manifest(manifest: dict, output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8", newline="\n") as stream:
        json.dump(manifest, stream, indent=2, sort_keys=True)
        stream.write("\n")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build a deterministic Lu dataset selection manifest."
    )
    parser.add_argument("--data-dir", required=True, type=Path)
    parser.add_argument("--label-csv", required=True, type=Path)
    parser.add_argument("--n", default=1000, type=int, dest="sample_limit")
    parser.add_argument("--seed", default=42, type=int)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)

    manifest = build_manifest(
        args.data_dir,
        args.label_csv,
        sample_limit=args.sample_limit,
        seed=args.seed,
    )
    write_manifest(manifest, args.output)
    summary = {key: manifest[key] for key in _SUMMARY_KEYS}
    print(json.dumps(summary, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
