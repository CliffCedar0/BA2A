from __future__ import annotations

import csv
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.validate_three_arm_results import ARMS, validate_result


REQUIRED_ARTIFACTS = (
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
    "summary/audit_report_paths.csv",
)


def _write_csv(path: Path, fieldnames: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def _build_valid_result(tmp_path: Path) -> tuple[Path, Path, Path]:
    result_dir = tmp_path / "result"
    selection_manifest_path = tmp_path / "selection_manifest.json"
    label_csv = tmp_path / "label.csv"

    label_csv.write_text("vehicle_id,label\ncar_101,0\ncar_102,1\n", encoding="utf-8")
    selected = [
        {"vehicle_id": "car_101", "sample_index": 0},
        {"vehicle_id": "car_102", "sample_index": 1},
    ]
    selection_manifest_path.write_text(
        json.dumps(
            {
                "sample_limit": 2,
                "seed": 42,
                "label_csv_sha256": hashlib.sha256(label_csv.read_bytes()).hexdigest(),
                "selected": selected,
            }
        ),
        encoding="utf-8",
    )

    audit_root = result_dir / "raw" / "source" / "audit_reports"
    audit_manifest_rows = []
    metric_rows = []
    for arm in ARMS:
        for row in selected:
            report_path = (
                audit_root
                / arm
                / f"{row['vehicle_id']}_sample{row['sample_index']}_{arm}.md"
            )
            report_path.parent.mkdir(parents=True, exist_ok=True)
            report_path.write_text("# Audit report\n", encoding="utf-8")
            audit_manifest_rows.append(
                {
                    "arm": arm,
                    "vehicle_id": row["vehicle_id"],
                    "sample_index": row["sample_index"],
                    "status": "ok",
                    "report_file": str(report_path),
                }
            )
            metric_rows.append(
                {
                    "arm": arm,
                    "vehicle_id": row["vehicle_id"],
                    "sample_index": str(row["sample_index"]),
                    "score": "1.0",
                }
            )

    (audit_root / "audit_manifest.json").write_text(
        json.dumps(audit_manifest_rows),
        encoding="utf-8",
    )
    _write_csv(
        result_dir / "summary" / "battery_audit_metric_rows.csv",
        ["arm", "vehicle_id", "sample_index", "score"],
        metric_rows,
    )

    for relative_path in REQUIRED_ARTIFACTS:
        path = result_dir / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("fixture\n", encoding="utf-8")

    (result_dir / "exit_status").write_text("0\n", encoding="utf-8")
    (result_dir / "RUN_COMPLETE").write_text("", encoding="utf-8")
    (result_dir / "run.log").write_text("run completed successfully\n", encoding="utf-8")
    return result_dir, selection_manifest_path, label_csv


def test_validate_result_accepts_complete_three_arm_output(tmp_path: Path) -> None:
    result_dir, selection_manifest_path, label_csv = _build_valid_result(tmp_path)

    summary = validate_result(result_dir, selection_manifest_path, label_csv)

    assert summary == {
        "reports_per_arm": 2,
        "manifest_rows": 6,
        "metric_rows": 6,
        "key_count": 2,
    }


def test_validate_result_accepts_runner_relative_report_paths(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    result_dir, selection_manifest_path, label_csv = _build_valid_result(tmp_path)
    manifest_path = (
        result_dir / "raw" / "source" / "audit_reports" / "audit_manifest.json"
    )
    audit_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    for row in audit_manifest:
        row["report_file"] = str(Path(row["report_file"]).relative_to(tmp_path))
    manifest_path.write_text(json.dumps(audit_manifest), encoding="utf-8")
    monkeypatch.chdir(tmp_path)

    summary = validate_result(Path("result"), selection_manifest_path, label_csv)

    assert summary["manifest_rows"] == 6


def test_validate_result_rejects_audit_manifest_key_set_mismatch(tmp_path: Path) -> None:
    result_dir, selection_manifest_path, label_csv = _build_valid_result(tmp_path)
    manifest_path = (
        result_dir / "raw" / "source" / "audit_reports" / "audit_manifest.json"
    )
    rows = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest_path.write_text(json.dumps(rows[:-1]), encoding="utf-8")

    with pytest.raises(ValueError, match="key set mismatch"):
        validate_result(result_dir, selection_manifest_path, label_csv)


def test_validate_result_rejects_null_audit_manifest(tmp_path: Path) -> None:
    result_dir, selection_manifest_path, label_csv = _build_valid_result(tmp_path)
    manifest_path = (
        result_dir / "raw" / "source" / "audit_reports" / "audit_manifest.json"
    )
    manifest_path.write_text("null\n", encoding="utf-8")

    with pytest.raises(ValueError, match="audit manifest must be a JSON list"):
        validate_result(result_dir, selection_manifest_path, label_csv)


def test_validate_result_rejects_null_selection_manifest(tmp_path: Path) -> None:
    result_dir, selection_manifest_path, label_csv = _build_valid_result(tmp_path)
    selection_manifest_path.write_text("null\n", encoding="utf-8")

    with pytest.raises(ValueError, match="selection manifest must be a JSON object"):
        validate_result(result_dir, selection_manifest_path, label_csv)


@pytest.mark.parametrize(
    "invalid_seed",
    [pytest.param(43, id="wrong"), pytest.param(True, id="bool"), pytest.param(42.0, id="float")],
)
def test_validate_result_requires_deployment_seed(
    tmp_path: Path,
    invalid_seed: object,
) -> None:
    result_dir, selection_manifest_path, label_csv = _build_valid_result(tmp_path)
    selection_manifest = json.loads(
        selection_manifest_path.read_text(encoding="utf-8")
    )
    selection_manifest["seed"] = invalid_seed
    selection_manifest_path.write_text(
        json.dumps(selection_manifest),
        encoding="utf-8",
    )

    with pytest.raises(
        ValueError,
        match="selection manifest seed must be the integer 42",
    ):
        validate_result(result_dir, selection_manifest_path, label_csv)


def test_validate_result_requires_selection_seed(tmp_path: Path) -> None:
    result_dir, selection_manifest_path, label_csv = _build_valid_result(tmp_path)
    selection_manifest = json.loads(
        selection_manifest_path.read_text(encoding="utf-8")
    )
    selection_manifest.pop("seed")
    selection_manifest_path.write_text(
        json.dumps(selection_manifest),
        encoding="utf-8",
    )

    with pytest.raises(
        ValueError,
        match="selection manifest seed must be the integer 42",
    ):
        validate_result(result_dir, selection_manifest_path, label_csv)


@pytest.mark.parametrize(
    "invalid_sample_index",
    [pytest.param(False, id="bool"), pytest.param(0.0, id="float")],
)
def test_validate_result_requires_exact_integer_selection_sample_indexes(
    tmp_path: Path,
    invalid_sample_index: object,
) -> None:
    result_dir, selection_manifest_path, label_csv = _build_valid_result(tmp_path)
    selection_manifest = json.loads(
        selection_manifest_path.read_text(encoding="utf-8")
    )
    selection_manifest["selected"][0]["sample_index"] = invalid_sample_index
    selection_manifest_path.write_text(
        json.dumps(selection_manifest),
        encoding="utf-8",
    )

    with pytest.raises(
        ValueError,
        match="selection manifest selected row 0 sample_index must be a JSON integer",
    ):
        validate_result(result_dir, selection_manifest_path, label_csv)


@pytest.mark.parametrize(
    "invalid_sample_index",
    [pytest.param(False, id="bool"), pytest.param(0.0, id="float")],
)
def test_validate_result_requires_exact_integer_audit_sample_indexes(
    tmp_path: Path,
    invalid_sample_index: object,
) -> None:
    result_dir, selection_manifest_path, label_csv = _build_valid_result(tmp_path)
    manifest_path = (
        result_dir / "raw" / "source" / "audit_reports" / "audit_manifest.json"
    )
    audit_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    audit_manifest[0]["sample_index"] = invalid_sample_index
    manifest_path.write_text(json.dumps(audit_manifest), encoding="utf-8")

    with pytest.raises(
        ValueError,
        match="audit manifest row 0 sample_index must be a JSON integer",
    ):
        validate_result(result_dir, selection_manifest_path, label_csv)


def test_validate_result_requires_status_on_every_audit_row(tmp_path: Path) -> None:
    result_dir, selection_manifest_path, label_csv = _build_valid_result(tmp_path)
    manifest_path = (
        result_dir / "raw" / "source" / "audit_reports" / "audit_manifest.json"
    )
    audit_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    audit_manifest[0].pop("status")
    manifest_path.write_text(json.dumps(audit_manifest), encoding="utf-8")

    with pytest.raises(ValueError, match="audit manifest row 0 is missing status"):
        validate_result(result_dir, selection_manifest_path, label_csv)


def test_validate_result_requires_report_file_on_every_audit_row(tmp_path: Path) -> None:
    result_dir, selection_manifest_path, label_csv = _build_valid_result(tmp_path)
    manifest_path = (
        result_dir / "raw" / "source" / "audit_reports" / "audit_manifest.json"
    )
    audit_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    audit_manifest[0].pop("report_file")
    manifest_path.write_text(json.dumps(audit_manifest), encoding="utf-8")

    with pytest.raises(ValueError, match="report_file must be a non-empty string"):
        validate_result(result_dir, selection_manifest_path, label_csv)


def test_validate_result_requires_existing_report_file(tmp_path: Path) -> None:
    result_dir, selection_manifest_path, label_csv = _build_valid_result(tmp_path)
    manifest_path = (
        result_dir / "raw" / "source" / "audit_reports" / "audit_manifest.json"
    )
    audit_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    audit_manifest[0]["report_file"] = str(result_dir / "missing-report.md")
    manifest_path.write_text(json.dumps(audit_manifest), encoding="utf-8")

    with pytest.raises(
        ValueError,
        match="report_file is not an existing regular file",
    ):
        validate_result(result_dir, selection_manifest_path, label_csv)


def test_validate_result_rejects_report_file_from_another_arm(tmp_path: Path) -> None:
    result_dir, selection_manifest_path, label_csv = _build_valid_result(tmp_path)
    manifest_path = (
        result_dir / "raw" / "source" / "audit_reports" / "audit_manifest.json"
    )
    audit_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    audit_manifest[0]["report_file"] = audit_manifest[2]["report_file"]
    manifest_path.write_text(json.dumps(audit_manifest), encoding="utf-8")

    with pytest.raises(ValueError, match="report_file is outside arm directory"):
        validate_result(result_dir, selection_manifest_path, label_csv)


def test_validate_result_rejects_duplicate_report_file_per_arm(tmp_path: Path) -> None:
    result_dir, selection_manifest_path, label_csv = _build_valid_result(tmp_path)
    manifest_path = (
        result_dir / "raw" / "source" / "audit_reports" / "audit_manifest.json"
    )
    audit_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    audit_manifest[1]["report_file"] = audit_manifest[0]["report_file"]
    manifest_path.write_text(json.dumps(audit_manifest), encoding="utf-8")

    with pytest.raises(ValueError, match="duplicate report_file"):
        validate_result(result_dir, selection_manifest_path, label_csv)


def test_validate_result_rejects_symlinked_arm_directory(tmp_path: Path) -> None:
    result_dir, selection_manifest_path, label_csv = _build_valid_result(tmp_path)
    arm_dir = (
        result_dir / "raw" / "source" / "audit_reports" / ARMS[0]
    )
    external_arm_dir = tmp_path / "external-arm-reports"
    arm_dir.rename(external_arm_dir)
    arm_dir.symlink_to(external_arm_dir, target_is_directory=True)

    with pytest.raises(
        ValueError,
        match="audit report arm directory must be a real directory",
    ):
        validate_result(result_dir, selection_manifest_path, label_csv)


@pytest.mark.parametrize("invalid_sample_index", ["0_0", "1.9", "true", ""])
def test_validate_result_rejects_malformed_metric_sample_indexes(
    tmp_path: Path,
    invalid_sample_index: str,
) -> None:
    result_dir, selection_manifest_path, label_csv = _build_valid_result(tmp_path)
    metric_rows_path = result_dir / "summary" / "battery_audit_metric_rows.csv"
    with metric_rows_path.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        fieldnames = reader.fieldnames
        rows = list(reader)
    assert fieldnames is not None
    rows[0]["sample_index"] = invalid_sample_index
    _write_csv(metric_rows_path, fieldnames, rows)

    with pytest.raises(
        ValueError,
        match="sample_index must be a base-10 integer string",
    ):
        validate_result(result_dir, selection_manifest_path, label_csv)


def test_validate_result_rejects_zero_sample_limit(tmp_path: Path) -> None:
    result_dir, selection_manifest_path, label_csv = _build_valid_result(tmp_path)
    selection_manifest = json.loads(
        selection_manifest_path.read_text(encoding="utf-8")
    )
    selection_manifest["sample_limit"] = 0
    selection_manifest["selected"] = []
    selection_manifest_path.write_text(
        json.dumps(selection_manifest),
        encoding="utf-8",
    )

    audit_root = result_dir / "raw" / "source" / "audit_reports"
    (audit_root / "audit_manifest.json").write_text("[]\n", encoding="utf-8")
    for report_path in audit_root.glob("*/*.md"):
        report_path.unlink()
    _write_csv(
        result_dir / "summary" / "battery_audit_metric_rows.csv",
        ["arm", "vehicle_id", "sample_index", "score"],
        [],
    )

    with pytest.raises(ValueError, match="sample_limit must be positive"):
        validate_result(result_dir, selection_manifest_path, label_csv)


def test_validate_result_rejects_changed_label_csv(tmp_path: Path) -> None:
    result_dir, selection_manifest_path, label_csv = _build_valid_result(tmp_path)
    label_csv.write_text(
        label_csv.read_text(encoding="utf-8") + "car_103,0\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="label CSV SHA-256 mismatch"):
        validate_result(result_dir, selection_manifest_path, label_csv)


def test_validate_result_rejects_nonzero_exit_status(tmp_path: Path) -> None:
    result_dir, selection_manifest_path, label_csv = _build_valid_result(tmp_path)
    (result_dir / "exit_status").write_text("17\n", encoding="utf-8")

    with pytest.raises(ValueError, match="exit_status must equal 0"):
        validate_result(result_dir, selection_manifest_path, label_csv)


def test_validate_result_requires_run_complete(tmp_path: Path) -> None:
    result_dir, selection_manifest_path, label_csv = _build_valid_result(tmp_path)
    (result_dir / "RUN_COMPLETE").unlink()

    with pytest.raises(ValueError, match="RUN_COMPLETE"):
        validate_result(result_dir, selection_manifest_path, label_csv)


def test_validate_result_rejects_run_complete_directory(tmp_path: Path) -> None:
    result_dir, selection_manifest_path, label_csv = _build_valid_result(tmp_path)
    run_complete_path = result_dir / "RUN_COMPLETE"
    run_complete_path.unlink()
    run_complete_path.mkdir()

    with pytest.raises(ValueError, match="RUN_COMPLETE must be a regular file"):
        validate_result(result_dir, selection_manifest_path, label_csv)


def test_validate_result_rejects_run_complete_symlink(tmp_path: Path) -> None:
    result_dir, selection_manifest_path, label_csv = _build_valid_result(tmp_path)
    external_marker = tmp_path / "external-run-complete"
    external_marker.write_text("complete\n", encoding="utf-8")
    run_complete_path = result_dir / "RUN_COMPLETE"
    run_complete_path.unlink()
    run_complete_path.symlink_to(external_marker)

    with pytest.raises(
        ValueError,
        match="RUN_COMPLETE must be a non-symlink regular file",
    ):
        validate_result(result_dir, selection_manifest_path, label_csv)


@pytest.mark.parametrize("failure_text", ["TraceBack: boom\n", "SAMPLE FAILED: 1\n"])
def test_validate_result_rejects_failure_markers_in_log(
    tmp_path: Path,
    failure_text: str,
) -> None:
    result_dir, selection_manifest_path, label_csv = _build_valid_result(tmp_path)
    (result_dir / "run.log").write_text(failure_text, encoding="utf-8")

    with pytest.raises(ValueError, match="run.log contains failure marker"):
        validate_result(result_dir, selection_manifest_path, label_csv)


def test_cli_prints_sorted_json_summary(tmp_path: Path) -> None:
    result_dir, selection_manifest_path, label_csv = _build_valid_result(tmp_path)
    script_path = Path(__file__).parents[1] / "scripts" / "validate_three_arm_results.py"

    completed = subprocess.run(
        [
            sys.executable,
            str(script_path),
            "--result-dir",
            str(result_dir),
            "--selection-manifest",
            str(selection_manifest_path),
            "--label-csv",
            str(label_csv),
        ],
        check=False,
        capture_output=True,
        text=True,
    )

    expected = {
        "reports_per_arm": 2,
        "manifest_rows": 6,
        "metric_rows": 6,
        "key_count": 2,
    }
    assert completed.returncode == 0
    assert completed.stdout.strip() == json.dumps(expected, sort_keys=True)


def test_cli_returns_nonzero_with_clear_validation_message(tmp_path: Path) -> None:
    result_dir, selection_manifest_path, label_csv = _build_valid_result(tmp_path)
    (result_dir / "RUN_COMPLETE").unlink()
    script_path = Path(__file__).parents[1] / "scripts" / "validate_three_arm_results.py"

    completed = subprocess.run(
        [
            sys.executable,
            str(script_path),
            "--result-dir",
            str(result_dir),
            "--selection-manifest",
            str(selection_manifest_path),
            "--label-csv",
            str(label_csv),
        ],
        check=False,
        capture_output=True,
        text=True,
    )

    assert completed.returncode != 0
    assert "validation failed" in completed.stderr
    assert "RUN_COMPLETE" in completed.stderr
