#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import os
from pathlib import Path
from typing import Iterable


ROOT = Path("/Users/cliffcedar/Desktop/code/Battery_A2A_Framework")
RESULTS = ROOT / "results"
REPORT_ROOT = RESULTS / "1000_result"
DEFAULT_SOURCE_JSON = RESULTS / "a2a_vs_standalone.json"
DEFAULT_CROSS_JSON = RESULTS / "cross_dataset" / "cross_dataset_results.json"
DEFAULT_ROBUST_JSON = RESULTS / "robustness_20pct_eval" / "robustness_eval.json"
DEFAULT_SOURCE_TIMING_JSON = RESULTS / "source_timing_summary.json"
DEFAULT_CROSS_TIMING_JSON = RESULTS / "cross_dataset" / "cross_timing_summary.json"
DEFAULT_FULL_TIMING_JSON = RESULTS / "timing" / "full_timing.json"
DEFAULT_REPORT_TITLE = "1000 Result Report"

def load_json(path: Path) -> dict:
    return json.loads(path.read_text())


def write_csv(path: Path, rows: list[dict], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows([{k: row.get(k, "") for k in fieldnames} for row in rows])


def fmt(value) -> str:
    if isinstance(value, float):
        return f"{value:.4f}"
    return str(value)


def build_run_times(source: dict, cross: dict, source_timing_path: Path, cross_timing_path: Path) -> list[dict]:
    source_timing = load_json(source_timing_path) if source_timing_path.exists() else source.get("timing_summary", {})
    cross_timing = load_json(cross_timing_path) if cross_timing_path.exists() else cross.get("timing_summary", {})
    rows: list[dict] = []
    for experiment, dataset, timing in [
        ("Source benchmark + LLM audit", "Lu -> Lu test", source_timing),
        ("Cross-dataset transfer + LLM audit", "Lu train -> Liu vin93", cross_timing),
    ]:
        train_s = float(timing.get("train_time_s", 0.0) or 0.0)
        validation_s = float(timing.get("validation_time_s", 0.0) or 0.0)
        audit_s = float(timing.get("audit_time_s", 0.0) or 0.0)
        total_s = float(timing.get("total_time_s", train_s + validation_s + audit_s) or 0.0)
        rows.append(
            {
                "experiment": experiment,
                "dataset": dataset,
                "training_seconds": round(train_s, 3),
                "validation_seconds": round(validation_s, 3),
                "audit_seconds": round(audit_s, 3),
                "total_seconds": round(total_s, 3),
            }
        )
    return rows


def build_per_model_timing(full_timing_path: Path) -> tuple[list[dict], list[dict]]:
    if not full_timing_path.exists():
        return [], []
    payload = load_json(full_timing_path)
    models = payload.get("models", [])
    source_rows: list[dict] = []
    cross_rows: list[dict] = []
    for rec in models:
        audit_s = rec.get("audit_per_report_s")
        audit_num = float(audit_s) if isinstance(audit_s, (int, float)) else None
        source_total = float(rec.get("train_s", 0.0)) + float(rec.get("src_predict_s", 0.0)) + (audit_num or 0.0)
        cross_total = float(rec.get("train_s", 0.0)) + float(rec.get("cross_predict_s", 0.0)) + (audit_num or 0.0)
        common = {
            "Model": rec["name"],
            "Framework": rec["fw"],
            "Training(s)": rec["train_s"],
            "Audit/report(s)": audit_s if audit_s is not None else "N/A",
        }
        source_rows.append(
            {
                **common,
                "Validation(s)": rec["src_predict_s"],
                "Total(s)": round(source_total, 4),
            }
        )
        cross_rows.append(
            {
                **common,
                "Validation(s)": rec["cross_predict_s"],
                "Total(s)": round(cross_total, 4),
            }
        )
    return source_rows, cross_rows


def best_map(rows: list[dict], directions: dict[str, str]) -> dict[tuple[int, str], bool]:
    marks: dict[tuple[int, str], bool] = {}
    for col, direction in directions.items():
        vals: list[tuple[int, float]] = []
        for idx, row in enumerate(rows):
            val = row.get(col)
            if isinstance(val, (int, float)):
                vals.append((idx, float(val)))
        if not vals:
            continue
        if direction.startswith("closest:"):
            target_value = float(direction.split(":", 1)[1])
            target = min(abs(v - target_value) for _, v in vals)
            for idx, val in vals:
                if abs(abs(val - target_value) - target) < 1e-12:
                    marks[(idx, col)] = True
            continue
        target = min(v for _, v in vals) if direction == "min" else max(v for _, v in vals)
        for idx, val in vals:
            if abs(val - target) < 1e-12:
                marks[(idx, col)] = True
    return marks


def md_table(title: str, rows: list[dict], columns: list[str], directions: dict[str, str] | None = None, note: str | None = None, level: str = "##") -> str:
    directions = directions or {}
    marks = best_map(rows, directions)
    lines = [f"{level} {title}", ""]
    if note:
        lines.extend([note, ""])
    header = "| " + " | ".join(columns) + " |"
    sep = "| " + " | ".join(["---"] * len(columns)) + " |"
    lines.extend([header, sep])
    for idx, row in enumerate(rows):
        cells = []
        for col in columns:
            text = fmt(row.get(col, ""))
            if marks.get((idx, col)):
                text = f"**{text}**"
            cells.append(text)
        lines.append("| " + " | ".join(cells) + " |")
    lines.append("")
    return "\n".join(lines)


def appendixed_tables(report_text: str, title: str) -> str:
    appendix_titles = [
        "Table 1. Source Per-Model Timing (Train + Source Validation + Audit)",
        "Table 2. Cross-Dataset Per-Model Timing (Train + Cross Validation + Audit)",
        "Table 3. Source Benchmark (Lu -> Lu Test)",
        "Table 4. Protocol Binding / Temperature Stratification",
        "Table 5. Source LLM Audit Quality",
        "Table 6. Source Uncertainty Calibration",
        "Table 7. Source Audit Path Ablation",
        "Table 8. SABER Hybrid Feature Ablation",
        "Table 9. SABER 3-Head Predictor Ablation",
        "Table 10. Source Policy Support Evaluation",
        "Table 11. Mixed-Corpus Jurisdiction Stress Test",
        "Table 12. Cross-Dataset Transfer Summary (Lu Train -> Liu vin93 Test)",
        "Table 13. Cross-Dataset LLM Audit Summary",
        "Table 14. Robustness MAPE (%)",
        "Table 15. Robustness RMSE",
        "Table 16. Robustness Max AE",
        "Table 17. Robustness LLM Audit — Clean (baseline)",
        "Table 18. Robustness LLM Audit — 20% corruption",
        "Table 19. Robustness LLM Audit — 20% missingness",
        "Table 20. Robustness LLM Audit — 20% miss + LLM",
        "Table 21. Robustness Audit Path Ablation — Clean (baseline)",
        "Table 22. Robustness Audit Path Ablation — 20% corruption",
        "Table 23. Robustness Audit Path Ablation — 20% missingness",
        "Table 24. Robustness Audit Path Ablation — 20% miss + LLM",
        "Table 25. Robustness Policy Support — Clean (baseline)",
        "Table 26. Robustness Policy Support — 20% corruption",
        "Table 27. Robustness Policy Support — 20% missingness",
        "Table 28. Robustness Policy Support — 20% miss + LLM",
    ]
    lines = report_text.splitlines()
    title_iter = iter(appendix_titles)
    rewritten: list[str] = []
    for line in lines:
        if line.startswith("## "):
            try:
                rewritten.append(f"## {next(title_iter)}")
            except StopIteration:
                rewritten.append(line)
        else:
            rewritten.append(line)
    output = "\n".join(rewritten)
    output = output.replace(f"# {title}", "# 1000 Result Appendix Tables", 1)
    return output


def build_source_tables(source: dict) -> tuple[list[str], dict[str, list[dict]]]:
    tables: dict[str, list[dict]] = {}

    source_rows: list[dict] = []
    for model, metrics in source["rq1_standalone"].items():
        source_rows.append(
            {
                "Model": model,
                "Framework": "Standalone",
                "MAPE(%)": metrics["MAPE_%"],
                "RMSE": metrics["RMSE"],
                "Max AE": metrics["Max_AE"],
            }
        )
    for model, metrics in source["rq1_saber"].items():
        source_rows.append(
            {
                "Model": model,
                "Framework": "SABER",
                "MAPE(%)": metrics["MAPE_%"],
                "RMSE": metrics["RMSE"],
                "Max AE": metrics["Max_AE"],
            }
        )
    tables["source_benchmark"] = source_rows

    protocol_rows: list[dict] = []
    for bucket, metrics in source["rq1a_protocol_binding"].items():
        protocol_rows.append(
            {
                "Bucket": bucket,
                "Vehicles": metrics["n_vehicles"],
                "SOH Std Before": metrics["soh_std_before"],
                "SOH Std After": metrics["soh_std_after"],
                "Reduction %": metrics["reduction_pct"],
            }
        )
    tables["source_protocol_binding"] = protocol_rows

    source_audit_rows: list[dict] = []
    for model_name, key in (("RF (SABER)", "rq3_rf"), ("SVR (SABER)", "rq3_svr")):
        rec = source[key]
        source_audit_rows.append(
            {
                "Model": model_name,
                "Reports": rec["n"],
                "Claims": rec["total_claims"],
                "Path A Hall": rec["path_a"]["hall"],
                "Path A Trace": rec["path_a"]["trace"],
                "Path A Meta": rec["path_a"]["meta"],
                "Path B Hall": rec["path_b"]["hall"],
                "Path B Trace": rec["path_b"]["trace"],
                "Path B Meta": rec["path_b"]["meta"],
            }
        )
    overall_claims = sum(r["Claims"] for r in source_audit_rows)
    source_audit_rows.append(
        {
            "Model": "Overall",
            "Reports": sum(r["Reports"] for r in source_audit_rows),
            "Claims": overall_claims,
            "Path A Hall": sum(r["Path A Hall"] * r["Claims"] for r in source_audit_rows) / overall_claims,
            "Path A Trace": sum(r["Path A Trace"] * r["Claims"] for r in source_audit_rows) / overall_claims,
            "Path A Meta": sum(r["Path A Meta"] * r["Claims"] for r in source_audit_rows) / overall_claims,
            "Path B Hall": sum(r["Path B Hall"] * r["Claims"] for r in source_audit_rows) / overall_claims,
            "Path B Trace": sum(r["Path B Trace"] * r["Claims"] for r in source_audit_rows) / overall_claims,
            "Path B Meta": sum(r["Path B Meta"] * r["Claims"] for r in source_audit_rows) / overall_claims,
        }
    )
    tables["source_audit"] = source_audit_rows

    uncertainty_rows = list(source.get("uncertainty_calibration", []))
    tables["source_uncertainty_calibration"] = uncertainty_rows

    audit_path_rows = list(source.get("audit_path_ablation_source", []))
    tables["source_audit_path_ablation"] = audit_path_rows

    hybrid_rows: list[dict] = []
    for variant, metrics in source["hybrid_ablation"].items():
        hybrid_rows.append(
            {
                "Variant": variant,
                "MAPE(%)": metrics["MAPE_%"],
                "RMSE": metrics["RMSE"],
                "Max AE": metrics["Max_AE"],
            }
        )
    tables["source_hybrid_ablation"] = hybrid_rows

    predictor_rows: list[dict] = []
    for variant, metrics in source["predictor_ablation_table7"].items():
        predictor_rows.append(
            {
                "Variant": variant,
                "MAPE(%)": metrics["MAPE_%"],
                "RMSE": metrics["RMSE"],
                "Max AE": metrics["Max_AE"],
            }
        )
    tables["source_predictor_ablation"] = predictor_rows

    policy_rows = list(source.get("policy_support_eval_source", []))
    tables["source_policy_support_eval"] = policy_rows

    mixed_stress_rows = list(source.get("policy_support_mixed_stress_source", []))
    tables["mixed_corpus_jurisdiction_stress"] = mixed_stress_rows

    parts = [
        md_table(
            "Source Benchmark (Lu -> Lu Test)",
            source_rows,
            ["Model", "Framework", "MAPE(%)", "RMSE", "Max AE"],
            {"MAPE(%)": "min", "RMSE": "min", "Max AE": "min"},
        ),
        md_table(
            "Protocol Binding / Temperature Stratification",
            protocol_rows,
            ["Bucket", "Vehicles", "SOH Std Before", "SOH Std After", "Reduction %"],
            {"SOH Std After": "min", "Reduction %": "max"},
        ),
        md_table(
            "Source LLM Audit Quality",
            source_audit_rows,
            ["Model", "Reports", "Claims", "Path A Hall", "Path A Trace", "Path A Meta", "Path B Hall", "Path B Trace", "Path B Meta"],
            {
                "Path A Hall": "min",
                "Path A Trace": "max",
                "Path A Meta": "max",
                "Path B Hall": "min",
                "Path B Trace": "max",
                "Path B Meta": "max",
            },
        ),
        md_table(
            "Source Uncertainty Calibration",
            uncertainty_rows,
            ["Model", "Framework", "PICP@80", "PICP@90", "MPIW@80", "MPIW@90", "CalErr@80", "CalErr@90"],
            {
                "PICP@80": "closest:0.8",
                "PICP@90": "closest:0.9",
                "MPIW@80": "min",
                "MPIW@90": "min",
                "CalErr@80": "min",
                "CalErr@90": "min",
            },
        ),
        md_table(
            "Source Audit Path Ablation",
            audit_path_rows,
            ["Path", "Reports", "Claims", "Hallucination", "Traceability", "Meta Coverage"],
            {
                "Hallucination": "min",
                "Traceability": "max",
                "Meta Coverage": "max",
            },
        ),
        md_table(
            "SABER Hybrid Feature Ablation",
            hybrid_rows,
            ["Variant", "MAPE(%)", "RMSE", "Max AE"],
            {"MAPE(%)": "min", "RMSE": "min", "Max AE": "min"},
        ),
        md_table(
            "SABER 3-Head Predictor Ablation",
            predictor_rows,
            ["Variant", "MAPE(%)", "RMSE", "Max AE"],
            {"MAPE(%)": "min", "RMSE": "min", "Max AE": "min"},
        ),
    ]
    if policy_rows:
        parts.append(
            md_table(
                "Source Policy Support Evaluation",
                policy_rows,
                [
                    "Path",
                    "Reports",
                    "Policy Citation Coverage",
                    "Policy Citation Validity",
                    "Compliance Gap Recall",
                    "Decision-Gating Accuracy",
                    "Jurisdiction Consistency",
                ],
                {
                    "Policy Citation Coverage": "max",
                    "Policy Citation Validity": "max",
                    "Compliance Gap Recall": "max",
                    "Decision-Gating Accuracy": "max",
                    "Jurisdiction Consistency": "max",
                },
            )
        )
    if mixed_stress_rows:
        parts.append(
            md_table(
                "Mixed-Corpus Jurisdiction Stress Test",
                mixed_stress_rows,
                [
                    "Mode",
                    "Policy Citation Validity",
                    "Jurisdiction Consistency",
                    "Wrong-Jurisdiction Citation Rate",
                    "Decision-Gating Accuracy",
                ],
                {
                    "Policy Citation Validity": "max",
                    "Jurisdiction Consistency": "max",
                    "Wrong-Jurisdiction Citation Rate": "min",
                    "Decision-Gating Accuracy": "max",
                },
            )
        )
    return [p for p in parts if p], tables


def build_cross_tables(cross: dict) -> tuple[list[str], dict[str, list[dict]]]:
    tables: dict[str, list[dict]] = {}
    rows: list[dict] = []
    for model, metrics in cross["results"].items():
        rows.append(
            {
                "Model": model,
                "Framework": metrics["framework"],
                "Segments": metrics["n_segments"],
                "MAPE(%)": "N/A",
                "RMSE": "N/A",
                "Max AE": "N/A",
                "SOH Mean": metrics["soh_mean"],
                "SOH Std": metrics["soh_std"],
                "Spread": metrics["prediction_spread"],
                "Unique Ratio": metrics["unique_prediction_ratio"],
                "Collapse": "YES" if metrics["collapse_flag"] else "No",
            }
        )
    tables["cross_dataset_transfer"] = rows

    audit_rows = [
        {
            "Dataset Pair": f'{cross["train_dataset"]} -> {cross["test_dataset"]}',
            "Audit Reports": len(cross.get("llm_reports", [])),
            "Hallucination": "N/A (not scored for no-ground-truth transfer audit)",
            "Traceability": "N/A (not scored for no-ground-truth transfer audit)",
            "Meta Coverage": "N/A (not scored for no-ground-truth transfer audit)",
        }
    ]
    tables["cross_dataset_audit"] = audit_rows

    parts = [
        md_table(
            "Cross-Dataset Transfer Summary (Lu Train -> Liu vin93 Test)",
            rows,
            ["Model", "Framework", "Segments", "MAPE(%)", "RMSE", "Max AE", "SOH Mean", "SOH Std", "Spread", "Unique Ratio", "Collapse"],
            {"Spread": "max", "Unique Ratio": "max"},
            note="No target-side ground truth exists for Liu vin93, so `SOH Mean` is not an accuracy metric. Bolded values mark the largest observed transfer spread and unique-prediction ratio.",
        ),
        md_table(
            "Cross-Dataset LLM Audit Summary",
            audit_rows,
            ["Dataset Pair", "Audit Reports", "Hallucination", "Traceability", "Meta Coverage"],
        ),
    ]
    return [p for p in parts if p], tables


def build_robustness_tables(robust: dict) -> tuple[list[str], dict[str, list[dict]]]:
    tables: dict[str, list[dict]] = {}
    scen_order = ["A", "B", "C", "D"]
    scen_labels = {"A": "A: Clean", "B": "B: Corrupt", "C": "C: Missing", "D": "D: Miss+LLM"}
    metric_map = {"mape": "MAPE_%", "rmse": "RMSE", "max_ae": "Max_AE"}
    llm_scenario_order = [
        "Clean (baseline)",
        "20% corruption",
        "20% missingness",
        "20% miss + LLM",
    ]

    for short_name, json_metric in metric_map.items():
        rows: list[dict] = []
        for model, scen_dict in robust["aggregated_results"].items():
            row = {"Model": model}
            row["Type"] = "SABER" if "(SABER)" in model else "Standalone"
            for scen in scen_order:
                row[scen_labels[scen]] = scen_dict[scen][json_metric]["mean"]
            rows.append(row)
        tables[f"robustness_{short_name}"] = rows

    llm_rows: list[dict] = []
    for scen_label in llm_scenario_order:
        model_dict = robust["llm_audit_per_scenario"].get(scen_label, {})
        scenario_rows: list[dict] = []
        for model, metrics in model_dict.items():
            if "error" in metrics:
                continue
            row = {
                "Scenario": scen_label,
                "Model": model,
                "Reports": metrics["n_reports"],
                "Path A Hall": metrics["path_a_hallucination"],
                "Path A Trace": metrics["path_a_traceability"],
                "Path B Hall": metrics["path_b_hallucination"],
                "Path B Trace": metrics["path_b_traceability"],
            }
            llm_rows.append(row)
            scenario_rows.append(row)
        tables[f"robustness_llm_audit__{scen_label}"] = scenario_rows
    tables["robustness_llm_audit"] = llm_rows

    ablation_rows_all: list[dict] = []
    for scen_label in llm_scenario_order:
        model_dict = robust.get("audit_path_ablation_per_scenario", {}).get(scen_label, {})
        scenario_rows: list[dict] = []
        for model, metrics in model_dict.items():
            if not metrics or "error" in metrics:
                continue
            row = {
                "Scenario": scen_label,
                "Model": model,
                "Reports": metrics["n_reports"],
                "Path A Hall": metrics["path_a_hallucination"],
                "Path A Trace": metrics["path_a_traceability"],
                "Path A Meta": metrics["path_a_meta_coverage"],
                "Path B-no-policy Hall": metrics["path_b_no_policy_hallucination"],
                "Path B-no-policy Trace": metrics["path_b_no_policy_traceability"],
                "Path B-no-policy Meta": metrics["path_b_no_policy_meta_coverage"],
                "Path B-full Hall": metrics["path_b_full_hallucination"],
                "Path B-full Trace": metrics["path_b_full_traceability"],
                "Path B-full Meta": metrics["path_b_full_meta_coverage"],
            }
            ablation_rows_all.append(row)
            scenario_rows.append(row)
        tables[f"robustness_audit_path_ablation__{scen_label}"] = scenario_rows
    tables["robustness_audit_path_ablation"] = ablation_rows_all

    policy_eval = robust.get("policy_support_eval_per_scenario", {})
    for scen_label in llm_scenario_order:
        model_dict = policy_eval.get(scen_label, {})
        scenario_rows: list[dict] = []
        for model, metrics in model_dict.items():
            if not metrics or "error" in metrics:
                continue
            scenario_rows.append(
                {
                    "Model": model,
                    "Reports": metrics["n_reports"],
                    "Path B-no-policy Coverage": metrics["path_b_no_policy_policy_citation_coverage"],
                    "Path B-no-policy Validity": metrics["path_b_no_policy_policy_citation_validity"],
                    "Path B-no-policy Gap Recall": metrics["path_b_no_policy_compliance_gap_recall"],
                    "Path B-no-policy Gate": metrics["path_b_no_policy_decision_gating_accuracy"],
                    "Path B-no-policy Jurisdiction": metrics["path_b_no_policy_jurisdiction_consistency"],
                    "Path B-full Coverage": metrics["path_b_full_policy_citation_coverage"],
                    "Path B-full Validity": metrics["path_b_full_policy_citation_validity"],
                    "Path B-full Gap Recall": metrics["path_b_full_compliance_gap_recall"],
                    "Path B-full Gate": metrics["path_b_full_decision_gating_accuracy"],
                    "Path B-full Jurisdiction": metrics["path_b_full_jurisdiction_consistency"],
                }
            )
        tables[f"robustness_policy_support__{scen_label}"] = scenario_rows

    parts = [
        md_table(
            "Robustness MAPE (%)",
            tables["robustness_mape"],
            ["Model", "Type", "A: Clean", "B: Corrupt", "C: Missing", "D: Miss+LLM"],
            {"A: Clean": "min", "B: Corrupt": "min", "C: Missing": "min", "D: Miss+LLM": "min"},
        ),
        md_table(
            "Robustness RMSE",
            tables["robustness_rmse"],
            ["Model", "Type", "A: Clean", "B: Corrupt", "C: Missing", "D: Miss+LLM"],
            {"A: Clean": "min", "B: Corrupt": "min", "C: Missing": "min", "D: Miss+LLM": "min"},
        ),
        md_table(
            "Robustness Max AE",
            tables["robustness_max_ae"],
            ["Model", "Type", "A: Clean", "B: Corrupt", "C: Missing", "D: Miss+LLM"],
            {"A: Clean": "min", "B: Corrupt": "min", "C: Missing": "min", "D: Miss+LLM": "min"},
        ),
    ]
    for scen_label in llm_scenario_order:
        parts.append(
            md_table(
                f"Robustness LLM Audit — {scen_label}",
                tables[f"robustness_llm_audit__{scen_label}"],
                ["Model", "Reports", "Path A Hall", "Path A Trace", "Path B Hall", "Path B Trace"],
                {"Path A Hall": "min", "Path A Trace": "max", "Path B Hall": "min", "Path B Trace": "max"},
            )
        )
    for scen_label in llm_scenario_order:
        parts.append(
            md_table(
                f"Robustness Audit Path Ablation — {scen_label}",
                tables[f"robustness_audit_path_ablation__{scen_label}"],
                [
                    "Model", "Reports",
                    "Path A Hall", "Path A Trace", "Path A Meta",
                    "Path B-no-policy Hall", "Path B-no-policy Trace", "Path B-no-policy Meta",
                    "Path B-full Hall", "Path B-full Trace", "Path B-full Meta",
                ],
                {
                    "Path A Hall": "min",
                    "Path A Trace": "max",
                    "Path A Meta": "max",
                    "Path B-no-policy Hall": "min",
                    "Path B-no-policy Trace": "max",
                    "Path B-no-policy Meta": "max",
                    "Path B-full Hall": "min",
                    "Path B-full Trace": "max",
                    "Path B-full Meta": "max",
                },
            )
        )
    for scen_label in llm_scenario_order:
        parts.append(
            md_table(
                f"Robustness Policy Support — {scen_label}",
                tables[f"robustness_policy_support__{scen_label}"],
                [
                    "Model",
                    "Reports",
                    "Path B-no-policy Coverage",
                    "Path B-no-policy Validity",
                    "Path B-no-policy Gap Recall",
                    "Path B-no-policy Gate",
                    "Path B-no-policy Jurisdiction",
                    "Path B-full Coverage",
                    "Path B-full Validity",
                    "Path B-full Gap Recall",
                    "Path B-full Gate",
                    "Path B-full Jurisdiction",
                ],
                {
                    "Path B-no-policy Coverage": "max",
                    "Path B-no-policy Validity": "max",
                    "Path B-no-policy Gap Recall": "max",
                    "Path B-no-policy Gate": "max",
                    "Path B-no-policy Jurisdiction": "max",
                    "Path B-full Coverage": "max",
                    "Path B-full Validity": "max",
                    "Path B-full Gap Recall": "max",
                    "Path B-full Gate": "max",
                    "Path B-full Jurisdiction": "max",
                },
            )
        )
    return parts, tables


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-json")
    parser.add_argument("--cross-json")
    parser.add_argument("--robust-json")
    parser.add_argument("--source-timing-json")
    parser.add_argument("--cross-timing-json")
    parser.add_argument("--full-timing-json")
    parser.add_argument("--report-root")
    parser.add_argument("--summary-dir")
    parser.add_argument("--report-path")
    parser.add_argument("--appendix-path")
    parser.add_argument("--title", default=os.environ.get("BATTERYCLAW_REPORT_TITLE", DEFAULT_REPORT_TITLE))
    return parser.parse_args()


def _resolve_path(raw: str | None, default: Path) -> Path:
    return Path(raw).resolve() if raw else default.resolve()


def main() -> None:
    args = parse_args()
    source_json = _resolve_path(args.source_json, DEFAULT_SOURCE_JSON)
    cross_json = _resolve_path(args.cross_json, DEFAULT_CROSS_JSON)
    robust_json = _resolve_path(args.robust_json, DEFAULT_ROBUST_JSON)
    source_timing_json = _resolve_path(args.source_timing_json, DEFAULT_SOURCE_TIMING_JSON)
    cross_timing_json = _resolve_path(args.cross_timing_json, DEFAULT_CROSS_TIMING_JSON)
    full_timing_json = _resolve_path(args.full_timing_json, DEFAULT_FULL_TIMING_JSON)
    report_root = _resolve_path(args.report_root, REPORT_ROOT)
    summary_dir = _resolve_path(args.summary_dir, report_root / "summary")
    report_md = _resolve_path(args.report_path, report_root / "1000_result_report.md")
    appendix_md = _resolve_path(args.appendix_path, report_root / "1000_result_appendix_tables.md")

    source = load_json(source_json)
    cross = load_json(cross_json)
    robust = load_json(robust_json)
    run_times = build_run_times(source, cross, source_timing_json, cross_timing_json)
    source_model_timing, cross_model_timing = build_per_model_timing(full_timing_json)

    summary_dir.mkdir(parents=True, exist_ok=True)

    write_csv(
        summary_dir / "run_times.csv",
        run_times,
        ["experiment", "dataset", "training_seconds", "validation_seconds", "audit_seconds", "total_seconds"],
    )
    if source_model_timing:
        write_csv(
            summary_dir / "source_timing_per_model.csv",
            source_model_timing,
            ["Model", "Framework", "Training(s)", "Validation(s)", "Audit/report(s)", "Total(s)"],
        )
    if cross_model_timing:
        write_csv(
            summary_dir / "cross_timing_per_model.csv",
            cross_model_timing,
            ["Model", "Framework", "Training(s)", "Validation(s)", "Audit/report(s)", "Total(s)"],
        )

    report_parts = [
        f"# {args.title}",
        "",
        "This report consolidates the rerun source benchmark, cross-dataset transfer experiment, source robustness stress test, and all available LLM audit quality outputs. Best results in directly comparable columns are shown in **bold**.",
        "",
    ]
    if source_model_timing:
        report_parts.append(
            md_table(
                "Source Per-Model Timing (Train + Source Validation + Audit)",
                source_model_timing,
                ["Model", "Framework", "Training(s)", "Validation(s)", "Audit/report(s)", "Total(s)"],
                {"Training(s)": "min", "Validation(s)": "min", "Audit/report(s)": "min", "Total(s)": "min"},
            )
        )
    if cross_model_timing:
        report_parts.append(
            md_table(
                "Cross-Dataset Per-Model Timing (Train + Cross Validation + Audit)",
                cross_model_timing,
                ["Model", "Framework", "Training(s)", "Validation(s)", "Audit/report(s)", "Total(s)"],
                {"Training(s)": "min", "Validation(s)": "min", "Audit/report(s)": "min", "Total(s)": "min"},
            )
        )
    if not source_model_timing and not cross_model_timing:
        report_parts.append(
            md_table(
                "Experiment Timing Summary",
                run_times,
                ["experiment", "dataset", "training_seconds", "validation_seconds", "audit_seconds", "total_seconds"],
                {"training_seconds": "min", "validation_seconds": "min", "audit_seconds": "min", "total_seconds": "min"},
            )
        )

    source_parts, source_tables = build_source_tables(source)
    cross_parts, cross_tables = build_cross_tables(cross)
    robust_parts, robust_tables = build_robustness_tables(robust)

    report_parts.extend(source_parts)
    report_parts.extend(cross_parts)
    report_parts.extend(robust_parts)

    report_text = "\n".join(report_parts)
    report_md.write_text(report_text)
    appendix_md.write_text(appendixed_tables(report_text, args.title))

    write_csv(summary_dir / "source_benchmark_summary.csv", source_tables["source_benchmark"], ["Model", "Framework", "MAPE(%)", "RMSE", "Max AE"])
    write_csv(summary_dir / "source_protocol_binding.csv", source_tables["source_protocol_binding"], ["Bucket", "Vehicles", "SOH Std Before", "SOH Std After", "Reduction %"])
    write_csv(summary_dir / "source_audit_summary.csv", source_tables["source_audit"], ["Model", "Reports", "Claims", "Path A Hall", "Path A Trace", "Path A Meta", "Path B Hall", "Path B Trace", "Path B Meta"])
    write_csv(summary_dir / "source_uncertainty_calibration.csv", source_tables["source_uncertainty_calibration"], ["Model", "Framework", "PICP@80", "PICP@90", "MPIW@80", "MPIW@90", "CalErr@80", "CalErr@90"])
    write_csv(summary_dir / "source_audit_path_ablation.csv", source_tables["source_audit_path_ablation"], ["Path", "Reports", "Claims", "Hallucination", "Traceability", "Meta Coverage"])
    write_csv(summary_dir / "source_hybrid_ablation.csv", source_tables["source_hybrid_ablation"], ["Variant", "MAPE(%)", "RMSE", "Max AE"])
    write_csv(summary_dir / "source_predictor_ablation.csv", source_tables["source_predictor_ablation"], ["Variant", "MAPE(%)", "RMSE", "Max AE"])
    if source_tables.get("source_policy_support_eval") is not None:
        write_csv(
            summary_dir / "source_policy_support_eval.csv",
            source_tables["source_policy_support_eval"],
            ["Path", "Reports", "Policy Citation Coverage", "Policy Citation Validity", "Compliance Gap Recall", "Decision-Gating Accuracy", "Jurisdiction Consistency"],
        )
    if source_tables.get("mixed_corpus_jurisdiction_stress") is not None:
        write_csv(
            summary_dir / "mixed_corpus_jurisdiction_stress.csv",
            source_tables["mixed_corpus_jurisdiction_stress"],
            ["Mode", "Policy Citation Validity", "Jurisdiction Consistency", "Wrong-Jurisdiction Citation Rate", "Decision-Gating Accuracy"],
        )

    write_csv(summary_dir / "cross_dataset_summary.csv", cross_tables["cross_dataset_transfer"], ["Model", "Framework", "Segments", "MAPE(%)", "RMSE", "Max AE", "SOH Mean", "SOH Std", "Spread", "Unique Ratio", "Collapse"])
    write_csv(summary_dir / "cross_dataset_audit_summary.csv", cross_tables["cross_dataset_audit"], ["Dataset Pair", "Audit Reports", "Hallucination", "Traceability", "Meta Coverage"])

    write_csv(summary_dir / "robustness_mape.csv", robust_tables["robustness_mape"], ["Model", "Type", "A: Clean", "B: Corrupt", "C: Missing", "D: Miss+LLM"])
    write_csv(summary_dir / "robustness_rmse.csv", robust_tables["robustness_rmse"], ["Model", "Type", "A: Clean", "B: Corrupt", "C: Missing", "D: Miss+LLM"])
    write_csv(summary_dir / "robustness_max_ae.csv", robust_tables["robustness_max_ae"], ["Model", "Type", "A: Clean", "B: Corrupt", "C: Missing", "D: Miss+LLM"])
    write_csv(summary_dir / "robustness_llm_audit_summary.csv", robust_tables["robustness_llm_audit"], ["Scenario", "Model", "Reports", "Path A Hall", "Path A Trace", "Path B Hall", "Path B Trace"])
    write_csv(summary_dir / "robustness_llm_audit_clean.csv", robust_tables["robustness_llm_audit__Clean (baseline)"], ["Model", "Reports", "Path A Hall", "Path A Trace", "Path B Hall", "Path B Trace"])
    write_csv(summary_dir / "robustness_llm_audit_corruption.csv", robust_tables["robustness_llm_audit__20% corruption"], ["Model", "Reports", "Path A Hall", "Path A Trace", "Path B Hall", "Path B Trace"])
    write_csv(summary_dir / "robustness_llm_audit_missingness.csv", robust_tables["robustness_llm_audit__20% missingness"], ["Model", "Reports", "Path A Hall", "Path A Trace", "Path B Hall", "Path B Trace"])
    write_csv(summary_dir / "robustness_llm_audit_miss_llm.csv", robust_tables["robustness_llm_audit__20% miss + LLM"], ["Model", "Reports", "Path A Hall", "Path A Trace", "Path B Hall", "Path B Trace"])
    write_csv(summary_dir / "robustness_audit_path_ablation_clean.csv", robust_tables["robustness_audit_path_ablation__Clean (baseline)"], ["Model", "Reports", "Path A Hall", "Path A Trace", "Path A Meta", "Path B-no-policy Hall", "Path B-no-policy Trace", "Path B-no-policy Meta", "Path B-full Hall", "Path B-full Trace", "Path B-full Meta"])
    write_csv(summary_dir / "robustness_audit_path_ablation_corruption.csv", robust_tables["robustness_audit_path_ablation__20% corruption"], ["Model", "Reports", "Path A Hall", "Path A Trace", "Path A Meta", "Path B-no-policy Hall", "Path B-no-policy Trace", "Path B-no-policy Meta", "Path B-full Hall", "Path B-full Trace", "Path B-full Meta"])
    write_csv(summary_dir / "robustness_audit_path_ablation_missingness.csv", robust_tables["robustness_audit_path_ablation__20% missingness"], ["Model", "Reports", "Path A Hall", "Path A Trace", "Path A Meta", "Path B-no-policy Hall", "Path B-no-policy Trace", "Path B-no-policy Meta", "Path B-full Hall", "Path B-full Trace", "Path B-full Meta"])
    write_csv(summary_dir / "robustness_audit_path_ablation_miss_llm.csv", robust_tables["robustness_audit_path_ablation__20% miss + LLM"], ["Model", "Reports", "Path A Hall", "Path A Trace", "Path A Meta", "Path B-no-policy Hall", "Path B-no-policy Trace", "Path B-no-policy Meta", "Path B-full Hall", "Path B-full Trace", "Path B-full Meta"])
    write_csv(summary_dir / "robustness_policy_support_clean.csv", robust_tables["robustness_policy_support__Clean (baseline)"], ["Model", "Reports", "Path B-no-policy Coverage", "Path B-no-policy Validity", "Path B-no-policy Gap Recall", "Path B-no-policy Gate", "Path B-no-policy Jurisdiction", "Path B-full Coverage", "Path B-full Validity", "Path B-full Gap Recall", "Path B-full Gate", "Path B-full Jurisdiction"])
    write_csv(summary_dir / "robustness_policy_support_corruption.csv", robust_tables["robustness_policy_support__20% corruption"], ["Model", "Reports", "Path B-no-policy Coverage", "Path B-no-policy Validity", "Path B-no-policy Gap Recall", "Path B-no-policy Gate", "Path B-no-policy Jurisdiction", "Path B-full Coverage", "Path B-full Validity", "Path B-full Gap Recall", "Path B-full Gate", "Path B-full Jurisdiction"])
    write_csv(summary_dir / "robustness_policy_support_missingness.csv", robust_tables["robustness_policy_support__20% missingness"], ["Model", "Reports", "Path B-no-policy Coverage", "Path B-no-policy Validity", "Path B-no-policy Gap Recall", "Path B-no-policy Gate", "Path B-no-policy Jurisdiction", "Path B-full Coverage", "Path B-full Validity", "Path B-full Gap Recall", "Path B-full Gate", "Path B-full Jurisdiction"])
    write_csv(summary_dir / "robustness_policy_support_miss_llm.csv", robust_tables["robustness_policy_support__20% miss + LLM"], ["Model", "Reports", "Path B-no-policy Coverage", "Path B-no-policy Validity", "Path B-no-policy Gap Recall", "Path B-no-policy Gate", "Path B-no-policy Jurisdiction", "Path B-full Coverage", "Path B-full Validity", "Path B-full Gap Recall", "Path B-full Gate", "Path B-full Jurisdiction"])

    print(f"Wrote report: {report_md}")
    print(f"Wrote appendix: {appendix_md}")
    print(f"Wrote summaries to: {summary_dir}")


if __name__ == "__main__":
    main()
