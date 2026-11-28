from __future__ import annotations

import hashlib
import json
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path


_CHUNK_SIZE = 1024 * 1024


def canonical_bytes(value: object) -> bytes:
    return json.dumps(
        value,
        allow_nan=False,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(_CHUNK_SIZE):
            digest.update(chunk)
    return digest.hexdigest()


def write_json_atomic(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(f".{path.name}.tmp")
    tmp_path.write_bytes(canonical_bytes(value) + b"\n")
    tmp_path.replace(path)


@contextmanager
def atomic_stage(root: Path, name: str) -> Iterator[Path]:
    if not name or "/" in name or "\\" in name or name in {".", ".."}:
        raise ValueError(f"invalid stage name: {name!r}")

    root.mkdir(parents=True, exist_ok=True)
    partial = root / f"{name}.partial"
    final = root / name
    if partial.exists():
        raise FileExistsError(f"partial stage already exists: {partial}")
    if final.exists():
        raise FileExistsError(f"stage already exists: {final}")

    partial.mkdir()
    try:
        yield partial
    except BaseException as exc:
        write_json_atomic(
            partial / "exit_status.json",
            {
                "ok": False,
                "exception_type": type(exc).__name__,
                "message": str(exc),
            },
        )
        raise
    else:
        write_json_atomic(partial / "exit_status.json", {"ok": True})
        partial.replace(final)
        (final / "RUN_COMPLETE").write_text("", encoding="utf-8")
