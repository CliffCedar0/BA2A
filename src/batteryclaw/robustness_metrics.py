"""Robustness evaluation metrics: degradation and recovery ratios."""
from __future__ import annotations

from typing import Dict, Any


def compute_robustness_summary(
    clean_metrics: Dict[str, Any],
    scenario_metrics: Dict[str, Dict[str, Any]],
) -> Dict[str, Any]:
    """Compare scenario metrics against the clean baseline.

    Parameters
    ----------
    clean_metrics    : {"MAPE_%": float, "RMSE": float, "Max_AE": float}
    scenario_metrics : {scenario_name: {metric_name: value, ...}, ...}

    Returns
    -------
    summary : dict with per-scenario degradation ratios and recovery ratios
    """
    summary: Dict[str, Any] = {"clean_baseline": clean_metrics, "scenarios": {}}

    for scenario, s_met in scenario_metrics.items():
        entry: Dict[str, Any] = {"metrics": s_met, "degradation": {}, "recovery": {}}

        for metric_key in ("MAPE_%", "RMSE", "Max_AE"):
            clean_val = clean_metrics.get(metric_key, 0.0)
            scen_val = s_met.get(metric_key, 0.0)

            # Degradation ratio: how much worse is the scenario vs clean?
            # > 1 means worse, < 1 means (unexpectedly) better
            if clean_val > 1e-12:
                deg_ratio = round(scen_val / clean_val, 4)
            else:
                deg_ratio = 1.0 if abs(scen_val) < 1e-12 else float("inf")

            entry["degradation"][metric_key] = deg_ratio

        summary["scenarios"][scenario] = entry

    # Recovery ratio: (D_corruption - D_recovered) / (D_corruption - D_clean)
    # Requires both "corruption" and "missingness+LLM" scenarios to exist
    corruption_key = None
    recovered_key = None
    missingness_key = None
    for k in scenario_metrics:
        kl = k.lower()
        if "corrupt" in kl:
            corruption_key = k
        if "llm" in kl or "recover" in kl:
            recovered_key = k
        if "miss" in kl and "llm" not in kl:
            missingness_key = k

    if missingness_key and recovered_key:
        rec_entry: Dict[str, float] = {}
        for metric_key in ("MAPE_%", "RMSE", "Max_AE"):
            miss_val = scenario_metrics[missingness_key].get(metric_key, 0.0)
            rec_val = scenario_metrics[recovered_key].get(metric_key, 0.0)
            clean_val = clean_metrics.get(metric_key, 0.0)
            gap = miss_val - clean_val
            if abs(gap) > 1e-12:
                rec_entry[metric_key] = round((miss_val - rec_val) / gap, 4)
            else:
                rec_entry[metric_key] = 1.0
        summary["recovery_ratio_missingness_to_llm"] = rec_entry

    return summary


def format_robustness_table(
    model_summaries: Dict[str, Dict[str, Any]],
    scenario_names: list[str] | None = None,
) -> str:
    """Pretty-print a model x scenario robustness table.

    Parameters
    ----------
    model_summaries : {model_name: output of compute_robustness_summary, ...}
    scenario_names  : ordered list of scenario keys to display

    Returns
    -------
    table : multi-line string
    """
    if scenario_names is None:
        # Derive from first model
        first = next(iter(model_summaries.values()))
        scenario_names = list(first["scenarios"].keys())

    lines = []
    header_parts = [f"{'Model':<28}"]
    for s in scenario_names:
        header_parts.append(f"{s + ' MAPE':<14}")
        header_parts.append(f"{'Deg.Ratio':<11}")
    lines.append("  ".join(header_parts))
    lines.append("-" * len(lines[0]))

    for model_name, summary in model_summaries.items():
        parts = [f"{model_name:<28}"]
        for s in scenario_names:
            sc = summary["scenarios"].get(s, {})
            mape = sc.get("metrics", {}).get("MAPE_%", 0.0)
            deg = sc.get("degradation", {}).get("MAPE_%", 1.0)
            parts.append(f"{mape:<14.4f}")
            parts.append(f"{deg:<11.4f}")
        lines.append("  ".join(parts))

    return "\n".join(lines)
