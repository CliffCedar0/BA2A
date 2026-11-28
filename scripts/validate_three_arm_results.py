#!/usr/bin/env python3
"""Validate the artifacts from a completed three-arm comparison run."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import stat
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any


ARMS = ("rf_path_a", "rf_saber_path_a", "rf_saber_path_b")

_CHUNK_SIZE = 1024 * 1024
_JSON_LOAD_FAILED = object()
_REQUIRED_NONEMPTY_FILES = (
    "report/experiment_report.md",
    "report/experiment_appendix_tables.md",
    "summary/source_benchmark_compare.csv",
    "summary/model_timing.csv",
    "summary/audit_generation_timing.csv",
    "summary/llm_audit_comparison.csv",
    "summary/battery_audit_factuality.csv",
    "summary/battery_audit_grounding.csv",
    "summary/battery_audit_governance.csv",
    "summary/evidence_package_consumption.csv",
    "summary/battery_audit_credibility.csv",
    "summary/battery_audit_metric_rows.csv",
    "summary/audit_report_paths.csv",
)


def _load_json(path: Path, description: str, errors: list[str]) -> Any:
    try:
        with path.open(encoding="utf-8") as stream:
            return json.load(stream)
    except FileNotFoundError:
        errors.append(f"missing {description}: {path}")
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        errors.append(f"could not load {description} {path}: {exc}")
    return _JSON_LOAD_FAILED


def _sha256_file(path: Path, errors: list[str]) -> str | None:
    digest = hashlib.sha256()
    try:
        with path.open("rb") as stream:
            while chunk := stream.read(_CHUNK_SIZE):
                digest.update(chunk)
    except OSError as exc:
        errors.append(f"could not hash label CSV {path}: {exc}")
        return None
    return digest.hexdigest()


def _parse_json_sample_index(
    value: object,
    context: str,
    errors: list[str],
) -> int | None:
    if type(value) is not int:
        errors.append(f"{context} sample_index must be a JSON integer")
        return None
    return value


def _parse_metric_sample_index(
    value: object,
    context: str,
    errors: list[str],
) -> int | None:
    text = value.strip() if isinstance(value, str) else ""
    if not re.fullmatch(r"[+-]?[0-9]+", text):
        errors.append(
            f"{context} sample_index must be a base-10 integer string"
        )
        return None
    try:
        return int(text, 10)
    except ValueError:
        errors.append(
            f"{context} sample_index must be a base-10 integer string"
        )
        return None


def _row_key(
    row: object,
    context: str,
    errors: list[str],
    sample_index_parser: Callable[[object, str, list[str]], int | None],
) -> tuple[str, int] | None:
    if not isinstance(row, Mapping):
        errors.append(f"{context} must be an object")
        return None

    vehicle_id = row.get("vehicle_id")
    if not isinstance(vehicle_id, str) or not vehicle_id:
        errors.append(f"{context} has invalid vehicle_id")
        return None

    if "sample_index" not in row:
        errors.append(f"{context} has missing sample_index")
        return None
    sample_index = sample_index_parser(row["sample_index"], context, errors)
    if sample_index is None:
        return None
    return vehicle_id, sample_index


def _format_keys(keys: set[tuple[str, int]]) -> str:
    return repr(sorted(keys))


def _validate_arm_rows(
    rows: list[object],
    expected_keys: set[tuple[str, int]],
    expected_count: int | None,
    description: str,
    errors: list[str],
    *,
    check_status: bool,
    sample_index_parser: Callable[[object, str, list[str]], int | None],
) -> None:
    rows_by_arm: dict[str, list[tuple[str, int]]] = {arm: [] for arm in ARMS}

    for index, row in enumerate(rows):
        context = f"{description} row {index}"
        if not isinstance(row, Mapping):
            errors.append(f"{context} must be an object")
            continue

        arm = row.get("arm")
        if arm not in ARMS:
            errors.append(f"{context} has unknown arm {arm!r}")
        else:
            key = _row_key(row, context, errors, sample_index_parser)
            if key is not None:
                rows_by_arm[arm].append(key)

        if check_status:
            if "status" not in row:
                errors.append(f"{context} is missing status")
            elif row["status"] != "ok":
                errors.append(f"{context} status is not ok: {row['status']!r}")

    for arm in ARMS:
        arm_keys = rows_by_arm[arm]
        if expected_count is not None and len(arm_keys) != expected_count:
            errors.append(
                f"{description} arm {arm} has {len(arm_keys)} rows; "
                f"expected {expected_count}"
            )

        unique_keys = set(arm_keys)
        if len(unique_keys) != len(arm_keys):
            duplicates = {key for key in arm_keys if arm_keys.count(key) > 1}
            errors.append(
                f"{description} arm {arm} has duplicate keys: "
                f"{_format_keys(duplicates)}"
            )

        if unique_keys != expected_keys:
            missing = expected_keys - unique_keys
            extra = unique_keys - expected_keys
            errors.append(
                f"{description} arm {arm} key set mismatch; "
                f"missing={_format_keys(missing)}, extra={_format_keys(extra)}"
            )


def _load_metric_rows(path: Path, errors: list[str]) -> list[object] | None:
    try:
        with path.open(encoding="utf-8", newline="") as stream:
            reader = csv.DictReader(stream)
            rows = list(reader)
            required_columns = {"arm", "vehicle_id", "sample_index"}
            if reader.fieldnames is None or not required_columns.issubset(
                reader.fieldnames
            ):
                errors.append(
                    "battery audit metric rows CSV is missing required columns: "
                    "arm, vehicle_id, sample_index"
                )
            return rows
    except FileNotFoundError:
        errors.append(f"missing battery audit metric rows CSV: {path}")
    except (OSError, UnicodeError, csv.Error) as exc:
        errors.append(f"could not load battery audit metric rows CSV {path}: {exc}")
    return None


def _validate_reports(
    audit_root: Path,
    expected_count: int | None,
    errors: list[str],
) -> tuple[dict[str, set[Path]], dict[str, Path]]:
    report_files_by_arm: dict[str, set[Path]] = {arm: set() for arm in ARMS}
    arm_directories: dict[str, Path] = {}
    for arm in ARMS:
        arm_dir = audit_root / arm
        markdown_files: list[Path] = []
        try:
            arm_mode = arm_dir.lstat().st_mode
        except FileNotFoundError:
            errors.append(
                f"audit report arm directory must be a real directory: {arm_dir}"
            )
        except OSError as exc:
            errors.append(f"could not inspect audit report directory {arm_dir}: {exc}")
        else:
            if stat.S_ISLNK(arm_mode):
                errors.append(
                    "audit report arm directory must be a real directory and not "
                    f"a symlink: {arm_dir}"
                )
            elif not stat.S_ISDIR(arm_mode):
                errors.append(
                    f"audit report arm directory must be a real directory: {arm_dir}"
                )
            else:
                try:
                    arm_directories[arm] = arm_dir.resolve()
                    markdown_files = sorted(
                        path for path in arm_dir.glob("*.md") if path.is_file()
                    )
                except (OSError, RuntimeError) as exc:
                    errors.append(
                        f"could not inspect audit report directory {arm_dir}: {exc}"
                    )

        if expected_count is not None and len(markdown_files) != expected_count:
            errors.append(
                f"audit report arm {arm} has {len(markdown_files)} Markdown files; "
                f"expected {expected_count}"
            )
        for path in markdown_files:
            try:
                if path.stat().st_size == 0:
                    errors.append(f"audit report is empty: {path}")
                    continue
                report_files_by_arm[arm].add(path.resolve())
            except OSError as exc:
                errors.append(f"could not inspect audit report {path}: {exc}")
            except RuntimeError as exc:
                errors.append(f"could not resolve audit report {path}: {exc}")
    return report_files_by_arm, arm_directories


def _format_paths(paths: set[Path]) -> str:
    return repr(sorted(str(path) for path in paths))


def _validate_audit_report_links(
    rows: list[object],
    actual_report_files: dict[str, set[Path]],
    arm_directories: dict[str, Path],
    errors: list[str],
) -> None:
    seen_report_files: dict[str, set[Path]] = {arm: set() for arm in ARMS}
    linked_report_files: dict[str, set[Path]] = {arm: set() for arm in ARMS}

    for index, row in enumerate(rows):
        if not isinstance(row, Mapping):
            continue

        context = f"audit manifest row {index}"
        report_file = row.get("report_file")
        if not isinstance(report_file, str) or not report_file.strip():
            errors.append(f"{context} report_file must be a non-empty string")
            continue

        arm = row.get("arm")
        if arm not in arm_directories:
            continue

        report_path = Path(report_file)
        try:
            resolved_path = report_path.resolve()
        except (OSError, RuntimeError, ValueError) as exc:
            errors.append(f"{context} report_file could not be resolved: {exc}")
            continue

        inside_arm_directory = False
        if arm in arm_directories:
            if resolved_path in seen_report_files[arm]:
                errors.append(
                    f"{context} has duplicate report_file for arm {arm}: "
                    f"{resolved_path}"
                )
            else:
                seen_report_files[arm].add(resolved_path)

            try:
                resolved_path.relative_to(arm_directories[arm])
            except ValueError:
                errors.append(
                    f"{context} report_file is outside arm directory "
                    f"{arm_directories[arm]}: {resolved_path}"
                )
            else:
                inside_arm_directory = True

        is_nonempty_regular_file = False
        try:
            if not resolved_path.is_file():
                errors.append(
                    f"{context} report_file is not an existing regular file: "
                    f"{resolved_path}"
                )
            elif resolved_path.stat().st_size == 0:
                errors.append(f"{context} report_file is empty: {resolved_path}")
            else:
                is_nonempty_regular_file = True
        except OSError as exc:
            errors.append(f"{context} report_file could not be inspected: {exc}")

        if arm in arm_directories and inside_arm_directory and is_nonempty_regular_file:
            linked_report_files[arm].add(resolved_path)

    for arm in ARMS:
        linked = linked_report_files[arm]
        actual = actual_report_files[arm]
        if linked != actual:
            errors.append(
                f"audit manifest arm {arm} report_file set mismatch; "
                f"missing={_format_paths(actual - linked)}, "
                f"extra={_format_paths(linked - actual)}"
            )


def _validate_required_files(result_dir: Path, errors: list[str]) -> None:
    for relative_path in _REQUIRED_NONEMPTY_FILES:
        path = result_dir / relative_path
        try:
            if not path.is_file():
                errors.append(f"missing required file: {path}")
            elif path.stat().st_size == 0:
                errors.append(f"required file is empty: {path}")
        except OSError as exc:
            errors.append(f"could not inspect required file {path}: {exc}")


def _validate_completion_gates(result_dir: Path, errors: list[str]) -> None:
    exit_status_path = result_dir / "exit_status"
    try:
        exit_status_text = exit_status_path.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        errors.append(f"missing exit_status: {exit_status_path}")
    except (OSError, UnicodeError) as exc:
        errors.append(f"could not read exit_status {exit_status_path}: {exc}")
    else:
        try:
            exit_status = int(exit_status_text)
        except ValueError:
            errors.append(f"exit_status is not an integer: {exit_status_text!r}")
        else:
            if exit_status != 0:
                errors.append(f"exit_status must equal 0; found {exit_status}")

    run_complete_path = result_dir / "RUN_COMPLETE"
    try:
        run_complete_mode = run_complete_path.lstat().st_mode
    except FileNotFoundError:
        errors.append(f"RUN_COMPLETE must be a regular file: {run_complete_path}")
    except OSError as exc:
        errors.append(f"could not inspect RUN_COMPLETE {run_complete_path}: {exc}")
    else:
        if stat.S_ISLNK(run_complete_mode):
            errors.append(
                "RUN_COMPLETE must be a non-symlink regular file: "
                f"{run_complete_path}"
            )
        elif not stat.S_ISREG(run_complete_mode):
            errors.append(f"RUN_COMPLETE must be a regular file: {run_complete_path}")

    run_log_path = result_dir / "run.log"
    try:
        run_log = run_log_path.read_text(encoding="utf-8")
    except FileNotFoundError:
        errors.append(f"missing run.log: {run_log_path}")
    except (OSError, UnicodeError) as exc:
        errors.append(f"could not read run.log {run_log_path}: {exc}")
    else:
        normalized_log = run_log.casefold()
        for marker in ("sample failed", "traceback"):
            if marker in normalized_log:
                errors.append(f"run.log contains failure marker {marker!r}")


def validate_result(
    result_dir: Path,
    selection_manifest_path: Path,
    label_csv: Path,
) -> dict:
    """Validate a three-arm result directory and return its row counts."""
    errors: list[str] = []

    selection_manifest = _load_json(
        selection_manifest_path,
        "selection manifest",
        errors,
    )
    expected_keys: set[tuple[str, int]] = set()
    expected_count: int | None = None
    expected_label_hash: str | None = None

    if selection_manifest is not _JSON_LOAD_FAILED:
        if not isinstance(selection_manifest, Mapping):
            errors.append("selection manifest must be a JSON object")
        else:
            selected = selection_manifest.get("selected")
            if not isinstance(selected, list):
                errors.append("selection manifest selected must be a list")
            else:
                expected_count = len(selected)
                selected_keys: list[tuple[str, int]] = []
                for index, row in enumerate(selected):
                    key = _row_key(
                        row,
                        f"selection manifest selected row {index}",
                        errors,
                        _parse_json_sample_index,
                    )
                    if key is not None:
                        selected_keys.append(key)
                expected_keys = set(selected_keys)
                if len(expected_keys) != len(selected_keys):
                    duplicates = {
                        key for key in selected_keys if selected_keys.count(key) > 1
                    }
                    errors.append(
                        "selection manifest has duplicate expected keys: "
                        f"{_format_keys(duplicates)}"
                    )

                sample_limit = selection_manifest.get("sample_limit")
                if not isinstance(sample_limit, int) or isinstance(sample_limit, bool):
                    errors.append("selection manifest sample_limit must be an integer")
                else:
                    if sample_limit <= 0:
                        errors.append("selection manifest sample_limit must be positive")
                    if len(selected) != sample_limit:
                        errors.append(
                            f"selection manifest selected length {len(selected)} does not equal "
                            f"sample_limit {sample_limit}"
                        )

            label_hash = selection_manifest.get("label_csv_sha256")
            if not isinstance(label_hash, str) or not label_hash:
                errors.append("selection manifest label_csv_sha256 must be a non-empty string")
            else:
                expected_label_hash = label_hash

            seed = selection_manifest.get("seed")
            if type(seed) is not int or seed != 42:
                errors.append("selection manifest seed must be the integer 42")

    actual_label_hash = _sha256_file(label_csv, errors)
    if (
        expected_label_hash is not None
        and actual_label_hash is not None
        and actual_label_hash != expected_label_hash
    ):
        errors.append(
            "label CSV SHA-256 mismatch: "
            f"expected {expected_label_hash}, found {actual_label_hash}"
        )

    audit_root = result_dir / "raw" / "source" / "audit_reports"
    audit_manifest_path = audit_root / "audit_manifest.json"
    audit_manifest = _load_json(audit_manifest_path, "audit manifest", errors)
    audit_rows: list[object] = []
    if audit_manifest is not _JSON_LOAD_FAILED:
        if not isinstance(audit_manifest, list):
            errors.append("audit manifest must be a JSON list")
        else:
            audit_rows = audit_manifest
            if expected_count is not None and len(audit_rows) != len(ARMS) * expected_count:
                errors.append(
                    f"audit manifest has {len(audit_rows)} rows; "
                    f"expected {len(ARMS) * expected_count}"
                )
            _validate_arm_rows(
                audit_rows,
                expected_keys,
                expected_count,
                "audit manifest",
                errors,
                check_status=True,
                sample_index_parser=_parse_json_sample_index,
            )

    actual_report_files, arm_directories = _validate_reports(
        audit_root,
        expected_count,
        errors,
    )
    if isinstance(audit_manifest, list):
        _validate_audit_report_links(
            audit_rows,
            actual_report_files,
            arm_directories,
            errors,
        )

    metric_rows_path = result_dir / "summary" / "battery_audit_metric_rows.csv"
    loaded_metric_rows = _load_metric_rows(metric_rows_path, errors)
    metric_rows: list[object] = loaded_metric_rows or []
    if loaded_metric_rows is not None:
        if expected_count is not None and len(metric_rows) != len(ARMS) * expected_count:
            errors.append(
                f"battery audit metric rows CSV has {len(metric_rows)} rows; "
                f"expected {len(ARMS) * expected_count}"
            )
        _validate_arm_rows(
            metric_rows,
            expected_keys,
            expected_count,
            "battery audit metric rows CSV",
            errors,
            check_status=False,
            sample_index_parser=_parse_metric_sample_index,
        )

    _validate_required_files(result_dir, errors)
    _validate_completion_gates(result_dir, errors)

    if errors:
        raise ValueError(
            "three-arm result validation failed:\n- " + "\n- ".join(errors)
        )

    assert expected_count is not None
    return {
        "reports_per_arm": expected_count,
        "manifest_rows": len(audit_rows),
        "metric_rows": len(metric_rows),
        "key_count": len(expected_keys),
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate a completed three-arm comparison result directory."
    )
    parser.add_argument("--result-dir", required=True, type=Path)
    parser.add_argument("--selection-manifest", required=True, type=Path)
    parser.add_argument("--label-csv", required=True, type=Path)
    args = parser.parse_args(argv)

    try:
        summary = validate_result(
            args.result_dir,
            args.selection_manifest,
            args.label_csv,
        )
    except ValueError as exc:
        parser.exit(1, f"validation failed: {exc}\n")

    print(json.dumps(summary, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
