from __future__ import annotations

import json
from copy import deepcopy
from functools import lru_cache
from importlib import resources
from typing import Any

from jsonschema import Draft202012Validator
from referencing import Registry, Resource

from .canonical import canonical_bytes, sha256_bytes


SCHEMA_NAMES = ("student_input", "teacher_request", "completion", "eval_gold")

_SCHEMA_FILES = {
    "student_input": "student_input.schema.json",
    "teacher_request": "teacher_request.schema.json",
    "completion": "completion.schema.json",
    "eval_gold": "eval_gold.schema.json",
}

_MISSING = object()


def validate_contract(name: str, value: dict[str, object]) -> None:
    validator = Draft202012Validator(load_schema(name), registry=_schema_registry())
    validator.validate(value)
    if name == "completion":
        _validate_completion_order(value)
    elif name == "teacher_request":
        _validate_completion_order(value["locked_oracle"])  # type: ignore[arg-type]
    elif name == "eval_gold":
        _validate_completion_order(value["completion"])  # type: ignore[arg-type]


def schema_hashes() -> dict[str, str]:
    return {name: sha256_bytes(schema_bytes(name)) for name in SCHEMA_NAMES}


def schema_bytes(name: str) -> bytes:
    return canonical_bytes(load_schema(name))


@lru_cache(maxsize=None)
def load_schema(name: str) -> dict[str, object]:
    return deepcopy(_load_schema_cached(name))


@lru_cache(maxsize=None)
def _load_schema_cached(name: str) -> dict[str, object]:
    if name not in _SCHEMA_FILES:
        raise KeyError(f"unknown audit qlora schema: {name}")
    raw = (
        resources.files(__package__)
        .joinpath("schemas")
        .joinpath(_SCHEMA_FILES[name])
        .read_text(encoding="utf-8")
    )
    loaded = json.loads(raw)
    if not isinstance(loaded, dict):
        raise TypeError(f"schema {name} must be a JSON object")
    return loaded


def locked_diff(request: dict[str, Any], completion: dict[str, Any]) -> list[dict[str, Any]]:
    writable = set(request["writable_json_pointers"])
    diffs: list[dict[str, Any]] = []
    _diff_value(request["locked_oracle"], completion, "", writable, diffs)
    return diffs


@lru_cache(maxsize=1)
def _schema_registry() -> Registry:
    pairs = []
    for name in SCHEMA_NAMES:
        schema = _load_schema_cached(name)
        schema_id = schema.get("$id")
        if not isinstance(schema_id, str):
            raise TypeError(f"schema {name} is missing string $id")
        pairs.append((schema_id, Resource.from_contents(schema)))
        pairs.append((_SCHEMA_FILES[name], Resource.from_contents(schema)))
    return Registry().with_resources(pairs)


def _validate_completion_order(value: dict[str, object]) -> None:
    claims = value.get("claims", [])
    if isinstance(claims, list):
        claim_ids = [claim.get("claim_id") for claim in claims if isinstance(claim, dict)]
        if claim_ids != sorted(set(claim_ids)):
            raise ValueError("completion claims must be sorted by unique claim_id")
        for claim in claims:
            if not isinstance(claim, dict):
                continue
            refs = claim.get("evidence_refs", [])
            if isinstance(refs, list) and refs != sorted(set(refs)):
                raise ValueError("completion claims must use sorted unique evidence_refs")

    missing = value.get("missing_evidence", [])
    if isinstance(missing, list):
        missing_ids = [
            item.get("missing_id") for item in missing if isinstance(item, dict)
        ]
        if missing_ids != sorted(set(missing_ids)):
            raise ValueError("completion missing_evidence must be sorted by unique missing_id")


def _diff_value(
    expected: Any,
    actual: Any,
    path: str,
    writable: set[str],
    diffs: list[dict[str, Any]],
) -> None:
    pointer = path or ""
    if _is_writable(pointer, writable):
        return

    if isinstance(expected, dict) and isinstance(actual, dict):
        for key in sorted(set(expected) | set(actual)):
            escaped = _escape_pointer(str(key))
            child_path = f"{pointer}/{escaped}" if pointer else f"/{escaped}"
            _diff_value(
                expected.get(key, _MISSING),
                actual.get(key, _MISSING),
                child_path,
                writable,
                diffs,
            )
        return

    if isinstance(expected, list) and isinstance(actual, list):
        max_len = max(len(expected), len(actual))
        for index in range(max_len):
            child_path = f"{pointer}/{index}" if pointer else f"/{index}"
            expected_item = expected[index] if index < len(expected) else _MISSING
            actual_item = actual[index] if index < len(actual) else _MISSING
            _diff_value(expected_item, actual_item, child_path, writable, diffs)
        return

    if expected != actual:
        diffs.append(
            {
                "path": pointer,
                "expected": _json_diff_value(expected),
                "actual": _json_diff_value(actual),
            }
        )


def _is_writable(path: str, writable: set[str]) -> bool:
    for pointer in writable:
        normalized = pointer or ""
        if path == normalized:
            return True
        if normalized and path.startswith(f"{normalized}/"):
            return True
    return False


def _escape_pointer(value: str) -> str:
    return value.replace("~", "~0").replace("/", "~1")


def _json_diff_value(value: Any) -> Any:
    if value is _MISSING:
        return "<missing>"
    return value
