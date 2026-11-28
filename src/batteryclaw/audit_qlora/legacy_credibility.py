from __future__ import annotations

import hashlib
import csv
import json
import os
import statistics
import subprocess
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from batteryclaw.audit_validation import compute_battery_audit_metrics

from .canonical import atomic_stage, sha256_file, write_json_atomic
from .experiment import (
    LOGICAL_MODEL_ORDER,
    PRODUCTION_TEST_ROWS_PER_ARM,
    PRODUCTION_TOTAL_ROWS,
)


LEGACY_SCORE_COLUMNS = (
    "Claim Support Precision",
    "Numeric Fidelity",
    "Unsupported Claim Rate",
    "Explicit Evidence Ref Resolution Rate",
    "Explicit Claim-to-Evidence Completeness",
    "Implicit Evidence Mapping Rate",
    "Traceability",
    "Implicit Boundary Declaration Coverage",
    "Implicit Decision-Gating Accuracy",
    "Explicit Policy Citation Validity",
    "Explicit Jurisdiction Consistency",
    "Implicit Policy Grounding Rate",
    "Physical-Evidence Mention Rate",
    "Uncertainty Mention Rate",
    "Data-Quality Mention Rate",
    "Audit Credibility Score",
    "Claim Verifiability",
    "Grounding Completeness",
    "Governance Alignment",
    "Policy Support Strength",
)


def render_prediction_report(prediction: dict[str, Any]) -> str:
    lines = [
        "# Legacy Audit Compatibility Report",
        "",
        f"Audit risk level: {prediction.get('audit_risk_level', 'unknown')}",
        f"Audit summary: {prediction.get('audit_summary', '')}",
        "",
        "## 9. Detailed Claim Trace",
        "",
        "| claim_id | claim_type | text | evidence_refs | confidence | applicability | out_of_scope | support_status |",
        "|----------|------------|------|---------------|------------|---------------|--------------|----------------|",
    ]
    for index, claim in enumerate(prediction.get("claims", []) or [], start=1):
        refs = ", ".join(
            f"`{ref}`" for ref in claim.get("evidence_refs", []) or []
        )
        text = _claim_text(dict(claim))
        lines.append(
            f"| C{index:03d} | model_output | {_escape_cell(text)} | {refs} | "
            f"{_uncertainty_level(prediction)} | in_scope | no | "
            f"{claim.get('support_status', 'uncertain')} |"
        )
    missing = prediction.get("missing_evidence", []) or []
    if missing:
        lines.extend(
            ["", "## Missing Evidence", ", ".join(str(item) for item in missing)]
        )
    return "\n".join(lines) + "\n"


def adapt_variant_evidence(variant: dict[str, Any]) -> dict[str, Any]:
    source = dict(variant.get("evidence", {}) or {})
    evidence: dict[str, Any] = {"schema_version": "batteryclaw-evidence-v1"}
    for key in (
        "capacity_soh",
        "prediction_interval",
        "quality_flags",
        "input_segment_metadata",
        "target_label",
        "visible_field_presence_bitmap",
        "evidence_references",
    ):
        if key in source:
            evidence[key] = source[key]

    mechanism = dict(source.get("mechanism_model_outputs", {}) or {})
    if "resistance_proxy" in mechanism:
        evidence["mechanism_model_outputs"] = {
            "internal_resistance_mohm": mechanism["resistance_proxy"]
        }
    elif mechanism:
        evidence["mechanism_model_outputs"] = mechanism
    return evidence


def zero_legacy_metrics() -> dict[str, float]:
    return {column: 0.0 for column in LEGACY_SCORE_COLUMNS}


def score_legacy_row(row: dict[str, Any], variant: dict[str, Any]) -> dict[str, Any]:
    scored = {
        "model": row.get("model"),
        "record_id": row.get("record_id"),
        "parent_id": row.get("parent_id"),
        "vehicle_id": row.get("vehicle_id"),
        "slot": row.get("slot"),
        "status": row.get("status"),
    }
    failed = row.get("status") != "ok" or bool(row.get("row_failed"))
    if failed:
        return {
            **scored,
            "row_failed": True,
            "error": row.get("error"),
            "rendered_report_sha256": None,
            **zero_legacy_metrics(),
        }

    prediction = row.get("prediction")
    if not isinstance(prediction, dict):
        raise ValueError(f"successful row missing prediction: {row.get('record_id')}")
    report = render_prediction_report(prediction)
    evidence = adapt_variant_evidence(variant)
    assert_no_gold_leakage(
        report,
        row.get("gold"),
        allowed_sources={"prediction": prediction, "evidence": evidence},
    )
    metrics = compute_battery_audit_metrics(
        report,
        evidence,
        arm="qlora_path_b",
    )
    return {
        **scored,
        "row_failed": False,
        "error": None,
        "rendered_report_sha256": sha256_text(report),
        **{column: float(metrics.get(column, 0.0)) for column in LEGACY_SCORE_COLUMNS},
    }


def run_legacy_credibility_stage(
    *,
    output_root: Path,
    scored_rows_path: Path,
    variants_path: Path,
    stage_name: str = "legacy-audit-credibility",
    enforce_production_counts: bool = True,
    command_line: list[str] | None = None,
) -> dict[str, Any]:
    started_at = _utc_now()
    scored_rows = read_jsonl(scored_rows_path)
    variants = read_jsonl(variants_path)
    counts = validate_counts(scored_rows, enforce_production_counts)
    joined = join_rows(scored_rows, variants)
    rescored = [score_legacy_row(row, variant) for row, variant in joined]
    if len(rescored) != len(scored_rows):
        raise ValueError("output row count mismatch")
    summaries = summarize_rows(rescored)

    with atomic_stage(output_root, stage_name) as stage:
        rows_out = stage / "row-metrics.jsonl"
        summary_out = stage / "summary.csv"
        report_out = stage / "report.md"
        manifest_out = stage / "manifest.json"

        write_jsonl(rows_out, rescored)
        write_summary_csv(summary_out, summaries)
        report_out.write_text(
            build_legacy_report(summaries, counts),
            encoding="utf-8",
        )
        completed_at = _utc_now()
        manifest = {
            "schema_version": "audit-qlora-legacy-credibility/v1",
            "stage": stage_name,
            "source_paths": {
                "scored_rows": str(scored_rows_path),
                "variants": str(variants_path),
            },
            "source_sha256": {
                "scored_rows": sha256_file(scored_rows_path),
                "variants": sha256_file(variants_path),
            },
            "scorer": {
                "function": "batteryclaw.audit_validation.compute_battery_audit_metrics",
                "arm": "qlora_path_b",
            },
            "git_commit": _git_commit(),
            "command_line": list(command_line or []),
            "timestamps": {
                "started_at": started_at,
                "completed_at": completed_at,
            },
            "counts": counts,
            "outputs": {
                "row_metrics": {
                    "path": rows_out.name,
                    "sha256": sha256_file(rows_out),
                },
                "summary": {
                    "path": summary_out.name,
                    "sha256": sha256_file(summary_out),
                },
                "report": {
                    "path": report_out.name,
                    "sha256": sha256_file(report_out),
                },
            },
        }
        write_json_atomic(manifest_out, manifest)

    final = output_root / stage_name
    return {
        "stage": stage_name,
        "path": str(final),
        "total_rows": len(rescored),
        "rows_per_arm": counts["rows_per_arm"],
        "failed_rows": counts["failed_rows"],
        "manifest_sha256": sha256_file(final / "manifest.json"),
    }


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows = []
    with path.open(encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, start=1):
            if not line.strip():
                continue
            value = json.loads(line)
            if not isinstance(value, dict):
                raise TypeError(f"JSON object required at {path}:{line_number}")
            rows.append(value)
    return rows


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as stream:
        for row in rows:
            stream.write(json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n")


def join_rows(
    scored_rows: list[dict[str, Any]],
    variants: list[dict[str, Any]],
) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    by_record_id = {}
    for variant in variants:
        record_id = variant.get("record_id")
        if record_id in by_record_id:
            raise ValueError(f"duplicate variant record_id: {record_id}")
        by_record_id[record_id] = variant

    joined = []
    for row in scored_rows:
        record_id = row.get("record_id")
        variant = by_record_id.get(record_id)
        if variant is None:
            raise ValueError(f"missing variant for record_id: {record_id}")
        joined.append((row, variant))
    return joined


def validate_counts(
    rows: list[dict[str, Any]],
    enforce_production_counts: bool,
) -> dict[str, Any]:
    rows_per_arm = Counter(row.get("model") for row in rows)
    expected_models = set(LOGICAL_MODEL_ORDER)
    if set(rows_per_arm) != expected_models:
        raise ValueError(f"unexpected model arms: {dict(rows_per_arm)}")
    if enforce_production_counts:
        if len(rows) != PRODUCTION_TOTAL_ROWS:
            raise ValueError(
                f"total row count mismatch: {len(rows)} != {PRODUCTION_TOTAL_ROWS}"
            )
        for model in LOGICAL_MODEL_ORDER:
            if rows_per_arm[model] != PRODUCTION_TEST_ROWS_PER_ARM:
                raise ValueError(
                    f"{model} row count mismatch: "
                    f"{rows_per_arm[model]} != {PRODUCTION_TEST_ROWS_PER_ARM}"
                )
    return {
        "total_rows": len(rows),
        "rows_per_arm": {model: rows_per_arm[model] for model in LOGICAL_MODEL_ORDER},
        "failed_rows": {
            model: sum(
                1
                for row in rows
                if row.get("model") == model
                and (row.get("status") != "ok" or bool(row.get("row_failed")))
            )
            for model in LOGICAL_MODEL_ORDER
        },
    }


def summarize_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    summaries = []
    for model in LOGICAL_MODEL_ORDER:
        group = [row for row in rows if row.get("model") == model]
        values = [float(row["Audit Credibility Score"]) for row in group]
        summaries.append(
            {
                "model": model,
                "count": len(group),
                "failed_count": sum(1 for row in group if row.get("row_failed")),
                "mean": _round(statistics.fmean(values) if values else 0.0),
                "stddev": _round(statistics.pstdev(values) if len(values) > 1 else 0.0),
                "median": _round(statistics.median(values) if values else 0.0),
                "min": _round(min(values) if values else 0.0),
                "max": _round(max(values) if values else 0.0),
                "nonzero_count": sum(1 for value in values if value != 0.0),
            }
        )
    return summaries


def write_summary_csv(path: Path, summaries: list[dict[str, Any]]) -> None:
    fieldnames = (
        "model",
        "count",
        "failed_count",
        "mean",
        "stddev",
        "median",
        "min",
        "max",
        "nonzero_count",
    )
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(summaries)


def build_legacy_report(
    summaries: list[dict[str, Any]],
    counts: dict[str, Any],
) -> str:
    lines = [
        "# Strict Legacy Audit Credibility Rescoring",
        "",
        "Metric: original `Audit Credibility Score` from "
        "`compute_battery_audit_metrics()`.",
        "",
        f"Total rows: {counts['total_rows']}",
        "",
        "| model | count | failed_count | mean | stddev | median | min | max | nonzero_count |",
        "|-------|-------|--------------|------|--------|--------|-----|-----|---------------|",
    ]
    for row in summaries:
        lines.append(
            "| {model} | {count} | {failed_count} | {mean:.4f} | {stddev:.4f} | "
            "{median:.4f} | {min:.4f} | {max:.4f} | {nonzero_count} |".format(
                **row
            )
        )
    lines.extend(
        [
            "",
            "Caveat: this is a strict compatibility score over lightweight "
            "predictions. Missing policy, jurisdiction, governance, or parsing "
            "structures remain missing and can lower the legacy score.",
            "",
            "Failed rows receive all-zero legacy component scores.",
        ]
    )
    return "\n".join(lines) + "\n"


def assert_no_gold_leakage(
    report: str,
    gold: Any,
    *,
    allowed_sources: Any | None = None,
) -> None:
    if not isinstance(gold, dict):
        return
    allowed_strings = set(_iter_long_strings(allowed_sources))
    completion = gold.get("completion")
    for value in _iter_long_strings(completion):
        if value in report and value not in allowed_strings:
            raise ValueError("gold leakage detected in rendered report")


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _iter_long_strings(value: Any) -> list[str]:
    strings: list[str] = []
    if isinstance(value, str):
        if len(value) >= 24:
            strings.append(value)
    elif isinstance(value, dict):
        for child in value.values():
            strings.extend(_iter_long_strings(child))
    elif isinstance(value, list):
        for child in value:
            strings.extend(_iter_long_strings(child))
    return strings


def _git_commit() -> str | None:
    env_commit = os.environ.get("BATTERYCLAW_SOURCE_COMMIT")
    if env_commit:
        return env_commit
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    return result.stdout.strip()


def _round(value: float) -> float:
    return round(float(value), 6)


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _claim_text(claim: dict[str, Any]) -> str:
    parts = [str(claim.get("claim_id", "claim"))]
    rationale = str(claim.get("rationale", "")).strip()
    if rationale:
        parts.append(rationale)
    numeric = claim.get("numeric_assertions", []) or []
    if numeric:
        assertions = []
        for item in numeric:
            key = item.get("key", "value")
            value = item.get("value", "")
            unit = item.get("unit", "")
            ref = item.get("reference_id", "")
            assertions.append(f"{key}={value} {unit} @ {ref}".strip())
        parts.append("Numeric assertions: " + "; ".join(assertions))
    text = ": ".join(parts[:2])
    if len(parts) > 2:
        separator = " " if text.endswith((".", "!", "?")) else ". "
        text = f"{text}{separator}{parts[2]}"
    return text


def _escape_cell(value: str) -> str:
    return value.replace("|", "\\|").replace("\n", " ").strip()


def _uncertainty_level(prediction: dict[str, Any]) -> str:
    uncertainty = prediction.get("uncertainty", {}) or {}
    if isinstance(uncertainty, dict):
        return str(uncertainty.get("level", "unknown"))
    return "unknown"
