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


def build_compare_report(
    source_json_path: Path,
    report_dir: Path,
    summary_dir: Path,
    report_title: str = "RF vs RF(SABER) LLM Audit Comparison",
) -> tuple[Path, Path]:
    source = load_json(source_json_path)
    report_dir.mkdir(parents=True, exist_ok=True)
    summary_dir.mkdir(parents=True, exist_ok=True)

    benchmark_rows = source.get("source_benchmark_compare", []) or []
    model_timing_rows = source.get("model_timing", []) or []
    timing_rows = source.get("audit_generation_timing", []) or []
    comparison_rows = source.get("llm_audit_comparison", []) or []
    factuality_rows = source.get("battery_audit_factuality", []) or []
    grounding_rows = source.get("battery_audit_grounding", []) or []
    governance_rows = source.get("battery_audit_governance", []) or []
    consumption_rows = source.get("evidence_package_consumption", []) or []
    credibility_rows = source.get("battery_audit_credibility", []) or []
    metric_rows = source.get("battery_audit_metric_rows", []) or []
    metric_rows_path = Path(source.get("battery_audit_metric_rows_path", summary_dir / "battery_audit_metric_rows.csv"))
    path_rows = source.get("audit_report_paths", []) or []
    manifest_path = source.get("audit_manifest_path", "")

    write_csv(
        summary_dir / "source_benchmark_compare.csv",
        benchmark_rows,
        ["Model", "Framework", "MAPE(%)", "RMSE", "Max AE"],
    )
    write_csv(
        summary_dir / "model_timing.csv",
        model_timing_rows,
        ["Model", "Framework", "train_time_s", "validation_time_s"],
    )
    write_csv(
        summary_dir / "audit_generation_timing.csv",
        timing_rows,
        ["Arm", "Reports", "llm_audit_time_s", "avg_time_per_report_s"],
    )
    write_csv(
        summary_dir / "llm_audit_comparison.csv",
        comparison_rows,
        ["Arm", "Model", "Reports", "Hallucination", "Traceability", "Meta Coverage"],
    )
    write_csv(
        summary_dir / "battery_audit_factuality.csv",
        factuality_rows,
        ["Arm", "Model", "Claim Support Precision", "Numeric Fidelity", "Unsupported Claim Rate"],
    )
    write_csv(
        summary_dir / "battery_audit_grounding.csv",
        grounding_rows,
        ["Arm", "Model", "Explicit Evidence Ref Resolution Rate", "Explicit Claim-to-Evidence Completeness", "Implicit Evidence Mapping Rate", "Traceability"],
    )
    write_csv(
        summary_dir / "battery_audit_governance.csv",
        governance_rows,
        ["Arm", "Model", "Implicit Boundary Declaration Coverage", "Implicit Decision-Gating Accuracy", "Explicit Policy Citation Validity", "Explicit Jurisdiction Consistency", "Implicit Policy Grounding Rate"],
    )
    write_csv(
        summary_dir / "evidence_package_consumption.csv",
        consumption_rows,
        ["Arm", "Model", "Physical-Evidence Mention Rate", "Uncertainty Mention Rate", "Data-Quality Mention Rate"],
    )
    write_csv(
        summary_dir / "battery_audit_credibility.csv",
        credibility_rows,
        ["Arm", "Model", "Audit Credibility Score", "Claim Verifiability", "Grounding Completeness", "Governance Alignment", "Policy Support Strength"],
    )
    write_csv(
        metric_rows_path,
        metric_rows,
        [
            "arm",
            "model",
            "vehicle_id",
            "sample_index",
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
            "report_file",
        ],
    )
    write_csv(
        summary_dir / "audit_report_paths.csv",
        path_rows,
        ["Vehicle ID", "Sample Index", "RF PathA", "RF(SABER) PathA", "RF(SABER) PathB"],
    )

    example_path = path_rows[0]["RF(SABER) PathB"] if path_rows else ""

    report_sections = [
        f"# {report_title}",
        "",
        "This report compares three source-only LLM audit arms over the sampled `Lu` source dataset: `RF -> PathA`, `RF(SABER) -> PathA`, and `RF(SABER) -> PathB`.",
        "",
        md_table(
            "Table 1. Source Benchmark (RF vs RF(SABER))",
            benchmark_rows,
            ["Model", "Framework", "MAPE(%)", "RMSE", "Max AE"],
            directions={"MAPE(%)": "min", "RMSE": "min", "Max AE": "min"},
        ),
        md_table(
            "Table 2. Model Timing",
            model_timing_rows,
            ["Model", "Framework", "train_time_s", "validation_time_s"],
            directions={"train_time_s": "min", "validation_time_s": "min"},
        ),
        md_table(
            "Table 3. Audit Timing",
            timing_rows,
            ["Arm", "Reports", "llm_audit_time_s", "avg_time_per_report_s"],
            directions={"llm_audit_time_s": "min", "avg_time_per_report_s": "min"},
        ),
        md_table(
            "Table 4. LLM Audit Comparison",
            comparison_rows,
            ["Arm", "Model", "Reports", "Hallucination", "Traceability", "Meta Coverage"],
            directions={"Hallucination": "min", "Traceability": "max", "Meta Coverage": "max"},
            note="`RF -> PathA` uses benchmark SOH + raw data summary. `RF(SABER) -> PathA` uses SABER evidence package without constraints. `RF(SABER) -> PathB` uses the constrained audit contract.",
        ),
        md_table(
            "Table 5. Battery Audit Factuality",
            factuality_rows,
            ["Arm", "Model", "Claim Support Precision", "Numeric Fidelity", "Unsupported Claim Rate"],
            directions={"Claim Support Precision": "max", "Numeric Fidelity": "max", "Unsupported Claim Rate": "min"},
        ),
        md_table(
            "Table 6. Battery Audit Grounding",
            grounding_rows,
            ["Arm", "Model", "Explicit Evidence Ref Resolution Rate", "Explicit Claim-to-Evidence Completeness", "Implicit Evidence Mapping Rate", "Traceability"],
            directions={
                "Explicit Evidence Ref Resolution Rate": "max",
                "Explicit Claim-to-Evidence Completeness": "max",
                "Implicit Evidence Mapping Rate": "max",
                "Traceability": "max",
            },
        ),
        md_table(
            "Table 7. Battery Audit Governance",
            governance_rows,
            ["Arm", "Model", "Implicit Boundary Declaration Coverage", "Implicit Decision-Gating Accuracy", "Explicit Policy Citation Validity", "Explicit Jurisdiction Consistency", "Implicit Policy Grounding Rate"],
            directions={
                "Implicit Boundary Declaration Coverage": "max",
                "Implicit Decision-Gating Accuracy": "max",
                "Explicit Policy Citation Validity": "max",
                "Explicit Jurisdiction Consistency": "max",
                "Implicit Policy Grounding Rate": "max",
            },
        ),
        md_table(
            "Table 8. Evidence Package Consumption",
            consumption_rows,
            ["Arm", "Model", "Physical-Evidence Mention Rate", "Uncertainty Mention Rate", "Data-Quality Mention Rate"],
            directions={
                "Physical-Evidence Mention Rate": "max",
                "Uncertainty Mention Rate": "max",
                "Data-Quality Mention Rate": "max",
            },
        ),
        md_table(
            "Table 9. Battery Audit Credibility",
            credibility_rows,
            ["Arm", "Model", "Audit Credibility Score", "Claim Verifiability", "Grounding Completeness", "Governance Alignment", "Policy Support Strength"],
            directions={
                "Audit Credibility Score": "max",
                "Claim Verifiability": "max",
                "Grounding Completeness": "max",
                "Governance Alignment": "max",
                "Policy Support Strength": "max",
            },
        ),
        md_table(
            "Table 10. Exported Report Paths",
            path_rows[:10],
            ["Vehicle ID", "Sample Index", "RF PathA", "RF(SABER) PathA", "RF(SABER) PathB"],
            note="Showing the first 10 aligned source samples. Full paths are saved in `summary/audit_report_paths.csv`.",
        ),
        "## Audit Output Notes",
        "",
        f"- Manifest: `{manifest_path}`",
        f"- Metric rows CSV: `{metric_rows_path}`",
        f"- Example `RF(SABER) -> PathB` report: `{example_path}`" if example_path else "- Example `RF(SABER) -> PathB` report: unavailable",
        "",
    ]
    report_path = report_dir / "experiment_report.md"
    report_path.write_text("\n".join(report_sections), encoding="utf-8")

    appendix_sections = [
        "# RF vs RF(SABER) LLM Audit Comparison Appendix Tables",
        "",
        md_table(
            "Table A1. Battery Audit Factuality",
            factuality_rows,
            ["Arm", "Model", "Claim Support Precision", "Numeric Fidelity", "Unsupported Claim Rate"],
            directions={"Claim Support Precision": "max", "Numeric Fidelity": "max", "Unsupported Claim Rate": "min"},
        ),
        md_table(
            "Table A2. Battery Audit Grounding",
            grounding_rows,
            ["Arm", "Model", "Explicit Evidence Ref Resolution Rate", "Explicit Claim-to-Evidence Completeness", "Implicit Evidence Mapping Rate", "Traceability"],
            directions={
                "Explicit Evidence Ref Resolution Rate": "max",
                "Explicit Claim-to-Evidence Completeness": "max",
                "Implicit Evidence Mapping Rate": "max",
                "Traceability": "max",
            },
        ),
        md_table(
            "Table A3. Battery Audit Governance",
            governance_rows,
            ["Arm", "Model", "Implicit Boundary Declaration Coverage", "Implicit Decision-Gating Accuracy", "Explicit Policy Citation Validity", "Explicit Jurisdiction Consistency", "Implicit Policy Grounding Rate"],
            directions={
                "Implicit Boundary Declaration Coverage": "max",
                "Implicit Decision-Gating Accuracy": "max",
                "Explicit Policy Citation Validity": "max",
                "Explicit Jurisdiction Consistency": "max",
                "Implicit Policy Grounding Rate": "max",
            },
        ),
        md_table(
            "Table A4. Evidence Package Consumption",
            consumption_rows,
            ["Arm", "Model", "Physical-Evidence Mention Rate", "Uncertainty Mention Rate", "Data-Quality Mention Rate"],
            directions={
                "Physical-Evidence Mention Rate": "max",
                "Uncertainty Mention Rate": "max",
                "Data-Quality Mention Rate": "max",
            },
        ),
        md_table(
            "Table A5. Battery Audit Credibility",
            credibility_rows,
            ["Arm", "Model", "Audit Credibility Score", "Claim Verifiability", "Grounding Completeness", "Governance Alignment", "Policy Support Strength"],
            directions={
                "Audit Credibility Score": "max",
                "Claim Verifiability": "max",
                "Grounding Completeness": "max",
                "Governance Alignment": "max",
                "Policy Support Strength": "max",
            },
        ),
        md_table(
            "Table A6. Full Exported Report Paths",
            path_rows,
            ["Vehicle ID", "Sample Index", "RF PathA", "RF(SABER) PathA", "RF(SABER) PathB"],
        ),
        f"Metric rows CSV: `{metric_rows_path}`",
        "",
        f"Manifest: `{manifest_path}`",
        "",
    ]
    appendix_path = report_dir / "experiment_appendix_tables.md"
    appendix_path.write_text("\n".join(appendix_sections), encoding="utf-8")
    return report_path, appendix_path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-json", type=Path, required=True)
    parser.add_argument("--report-dir", type=Path, required=True)
    parser.add_argument("--summary-dir", type=Path, required=True)
    parser.add_argument("--report-title", type=str, default="RF vs RF(SABER) LLM Audit Comparison")
    args = parser.parse_args()

    report_path, appendix_path = build_compare_report(
        source_json_path=args.source_json,
        report_dir=args.report_dir,
        summary_dir=args.summary_dir,
        report_title=args.report_title,
    )
    print(f"Report written to: {report_path}")
    print(f"Appendix written to: {appendix_path}")


if __name__ == "__main__":
    main()
