#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_csv(path: Path, rows: list[dict], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in fieldnames})


def fmt(value) -> str:
    if isinstance(value, float):
        return f"{value:.4f}"
    return str(value)


def best_map(rows: list[dict], directions: dict[str, str]) -> dict[tuple[int, str], bool]:
    marks: dict[tuple[int, str], bool] = {}
    for col, direction in directions.items():
        numeric: list[tuple[int, float]] = []
        for idx, row in enumerate(rows):
            value = row.get(col)
            if isinstance(value, (int, float)):
                numeric.append((idx, float(value)))
        if not numeric:
            continue
        target = min(v for _, v in numeric) if direction == "min" else max(v for _, v in numeric)
        for idx, value in numeric:
            if abs(value - target) < 1e-12:
                marks[(idx, col)] = True
    return marks


def md_table(
    title: str,
    rows: list[dict],
    columns: list[str],
    directions: dict[str, str] | None = None,
    note: str | None = None,
) -> str:
    directions = directions or {}
    marks = best_map(rows, directions)
    lines = [f"## {title}", ""]
    if note:
        lines.extend([note, ""])
    lines.append("| " + " | ".join(columns) + " |")
    lines.append("| " + " | ".join(["---"] * len(columns)) + " |")
    for row_idx, row in enumerate(rows):
        cells = []
        for col in columns:
            cell = fmt(row.get(col, ""))
            if marks.get((row_idx, col)):
                cell = f"**{cell}**"
            cells.append(cell)
        lines.append("| " + " | ".join(cells) + " |")
    lines.append("")
    return "\n".join(lines)


def build_source_benchmark_rows(source: dict) -> list[dict]:
    rows: list[dict] = []
    for model, metrics in source.get("rq1_standalone", {}).items():
        rows.append(
            {
                "Model": model,
                "Framework": "Standalone",
                "MAPE(%)": metrics["MAPE_%"],
                "RMSE": metrics["RMSE"],
                "Max AE": metrics["Max_AE"],
            }
        )
    for model, metrics in source.get("rq1_saber", {}).items():
        rows.append(
            {
                "Model": model,
                "Framework": "SABER",
                "MAPE(%)": metrics["MAPE_%"],
                "RMSE": metrics["RMSE"],
                "Max AE": metrics["Max_AE"],
            }
        )
    return rows


def build_timing_rows(source: dict) -> list[dict]:
    timing = source.get("timing_summary", {})
    return [
        {
            "Training(s)": float(timing.get("train_time_s", 0.0) or 0.0),
            "Validation(s)": float(timing.get("validation_time_s", 0.0) or 0.0),
            "Audit sample(s)": float(timing.get("audit_sample_time_s", timing.get("audit_time_s", 0.0)) or 0.0),
            "Audit export(s)": float(timing.get("audit_full_export_time_s", 0.0) or 0.0),
            "Audit total(s)": float(timing.get("audit_time_s", 0.0) or 0.0),
            "Total(s)": float(timing.get("total_time_s", 0.0) or 0.0),
        }
    ]


def build_audit_quality_rows(source: dict) -> list[dict]:
    summary = source.get("full_source_audit_summary", {}) or {}
    if not summary:
        return []
    reports = int(summary.get("reports", 0) or 0)
    return [
        {
            "Path": "PathA",
            "Reports": reports,
            "Hallucination": summary.get("path_a", {}).get("hallucination_rate"),
            "Traceability": summary.get("path_a", {}).get("evidence_traceability"),
            "Meta Coverage": summary.get("path_a", {}).get("meta_cognitive_declaration_coverage"),
        },
        {
            "Path": "PathB",
            "Reports": reports,
            "Hallucination": summary.get("path_b", {}).get("hallucination_rate"),
            "Traceability": summary.get("path_b", {}).get("evidence_traceability"),
            "Meta Coverage": summary.get("path_b", {}).get("meta_cognitive_declaration_coverage"),
        },
    ]


def build_path_rows(source: dict, limit: int = 10) -> list[dict]:
    rows = source.get("full_source_audit_paths", []) or []
    trimmed = rows[:limit]
    return [
        {
            "Vehicle ID": row.get("vehicle_id"),
            "Sample Index": row.get("sample_index"),
            "PathA Report": row.get("path_a_report_path"),
            "PathB Report": row.get("path_b_report_path"),
        }
        for row in trimmed
    ]


def build_all_path_rows(source: dict) -> list[dict]:
    rows = source.get("full_source_audit_paths", []) or []
    return [
        {
            "Vehicle ID": row.get("vehicle_id"),
            "Sample Index": row.get("sample_index"),
            "PathA Report": row.get("path_a_report_path"),
            "PathB Report": row.get("path_b_report_path"),
        }
        for row in rows
    ]


def build_source_audit_restore_report(
    source_json_path: Path,
    report_dir: Path,
    summary_dir: Path,
    report_title: str = "Source-1000 Audit Restore Report",
) -> tuple[Path, Path]:
    source = load_json(source_json_path)
    report_dir.mkdir(parents=True, exist_ok=True)
    summary_dir.mkdir(parents=True, exist_ok=True)

    benchmark_rows = build_source_benchmark_rows(source)
    timing_rows = build_timing_rows(source)
    audit_rows = build_audit_quality_rows(source)
    path_rows = build_path_rows(source, limit=10)
    all_path_rows = build_all_path_rows(source)

    write_csv(summary_dir / "source_audit_summary.csv", audit_rows, ["Path", "Reports", "Hallucination", "Traceability", "Meta Coverage"])
    write_csv(summary_dir / "source_audit_paths.csv", all_path_rows, ["Vehicle ID", "Sample Index", "PathA Report", "PathB Report"])

    example_path = ""
    if all_path_rows:
        example_path = all_path_rows[0]["PathB Report"]

    report_sections = [
        f"# {report_title}",
        "",
        "This report restores the source-only `1000`-sample audit export with explicit `PathA` and `PathB` markdown files, `AU-only routed` policy retrieval, and a standalone summary for the rerun.",
        "",
        md_table(
            "Table 1. Source Benchmark (Lu -> Lu Test)",
            benchmark_rows,
            ["Model", "Framework", "MAPE(%)", "RMSE", "Max AE"],
            directions={"MAPE(%)": "min", "RMSE": "min", "Max AE": "min"},
        ),
        md_table(
            "Table 2. Timing Summary",
            timing_rows,
            ["Training(s)", "Validation(s)", "Audit sample(s)", "Audit export(s)", "Audit total(s)", "Total(s)"],
            directions={"Training(s)": "min", "Validation(s)": "min", "Audit total(s)": "min", "Total(s)": "min"},
        ),
        md_table(
            "Table 3. Source Audit Quality (RF (SABER), full 1000-sample export)",
            audit_rows,
            ["Path", "Reports", "Hallucination", "Traceability", "Meta Coverage"],
            directions={"Hallucination": "min", "Traceability": "max", "Meta Coverage": "max"},
            note="`PathA` is the free-form baseline; `PathB` is the restored traceable audit contract.",
        ),
        md_table(
            "Table 4. Source Audit Report Paths",
            path_rows,
            ["Vehicle ID", "Sample Index", "PathA Report", "PathB Report"],
            note="Showing the first 10 exported source samples. Full path inventory is saved in `summary/source_audit_paths.csv` and `raw/source/audit_reports/audit_manifest.json`.",
        ),
        "## Report Output Notes",
        "",
        f"- Manifest: `{source.get('full_source_audit_manifest_path', '')}`",
        f"- Example PathB report: `{example_path}`" if example_path else "- Example PathB report: unavailable",
        "",
    ]
    report_text = "\n".join(report_sections)
    report_path = report_dir / "experiment_report.md"
    report_path.write_text(report_text, encoding="utf-8")

    appendix_sections = [
        "# Source-1000 Audit Restore Appendix Tables",
        "",
        md_table(
            "Table A1. Full Source Audit Report Paths",
            all_path_rows,
            ["Vehicle ID", "Sample Index", "PathA Report", "PathB Report"],
        ),
    ]
    appendix_path = report_dir / "experiment_appendix_tables.md"
    appendix_path.write_text("\n".join(appendix_sections), encoding="utf-8")
    return report_path, appendix_path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-json", type=Path, required=True)
    parser.add_argument("--report-dir", type=Path, required=True)
    parser.add_argument("--summary-dir", type=Path, required=True)
    parser.add_argument("--report-title", type=str, default="Source-1000 Audit Restore Report")
    args = parser.parse_args()

    report_path, appendix_path = build_source_audit_restore_report(
        source_json_path=args.source_json,
        report_dir=args.report_dir,
        summary_dir=args.summary_dir,
        report_title=args.report_title,
    )
    print(f"Report written to: {report_path}")
    print(f"Appendix written to: {appendix_path}")


if __name__ == "__main__":
    main()
