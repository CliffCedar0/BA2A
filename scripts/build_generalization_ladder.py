from __future__ import annotations

import argparse
import json
from pathlib import Path


ROOT = Path("/Users/cliffcedar/Desktop/code/Battery_A2A_Framework")

DEFAULT_SOURCE_ADMISSIBILITY = (
    ROOT
    / "results/20260403_two_level_credibility_rerun_no_llm/summary/source_audit_admissibility_summary.json"
)
DEFAULT_SOURCE_CONDITIONAL = (
    ROOT
    / "results/20260403_two_level_credibility_rerun_no_llm/summary/source_conditional_process_credibility_summary.json"
)
DEFAULT_VIN_RESULTS = ROOT / "results/20260403_cross_dataset_fullmodels_1000_no_llm/cross_dataset_results.json"
DEFAULT_VIN_ADMISSIBILITY = (
    ROOT
    / "results/20260403_two_level_credibility_rerun_no_llm/summary/cross_dataset_audit_admissibility_summary.json"
)
DEFAULT_VIN_CONDITIONAL = (
    ROOT
    / "results/20260403_two_level_credibility_rerun_no_llm/summary/cross_dataset_conditional_process_credibility_summary.json"
)
DEFAULT_BATICM_RESULTS = ROOT / "results/20260403_cross_dataset_baticm_1000_no_llm/baticm_cross_dataset_results.json"
DEFAULT_BATICM_ADMISSIBILITY = (
    ROOT
    / "results/20260403_cross_dataset_baticm_1000_no_llm/summary/baticm_audit_admissibility_summary.json"
)
DEFAULT_BATICM_CONDITIONAL = (
    ROOT
    / "results/20260403_cross_dataset_baticm_1000_no_llm/summary/baticm_conditional_process_credibility_summary.json"
)
DEFAULT_OUTPUT = ROOT / "results/current_output/generalization_ladder.md"


def _load_json(path: Path) -> dict:
    return json.loads(path.read_text())


def _fmt_ratio(numerator: int, denominator: int) -> str:
    if denominator == 0:
        return "N/A"
    return f"{numerator / denominator:.4f} ({numerator}/{denominator})"


def _max_abs_shift(shift: dict[str, dict]) -> tuple[str, float]:
    feature, payload = max(
        shift.items(),
        key=lambda item: abs(float(item[1].get("z_score", 0.0))),
    )
    return feature, abs(float(payload.get("z_score", 0.0)))


def _saber_noncollapsed(results: dict[str, dict]) -> tuple[int, int]:
    saber_rows = [
        payload for payload in results.values() if payload.get("framework") == "saber_skill"
    ]
    noncollapsed = sum(not bool(payload.get("collapse_flag", False)) for payload in saber_rows)
    return noncollapsed, len(saber_rows)


def build_markdown(
    *,
    source_admissibility: dict,
    source_conditional: dict,
    vin_results: dict,
    vin_admissibility: dict,
    vin_conditional: dict,
    baticm_results: dict,
    baticm_admissibility: dict,
    baticm_conditional: dict,
    paths: dict[str, Path],
) -> str:
    vin_top_feature, vin_shift = _max_abs_shift(vin_results["source_target_shift"])
    vin_saber_noncollapsed, vin_saber_total = _saber_noncollapsed(vin_results["results"])

    baticm_top_feature, baticm_shift = _max_abs_shift(baticm_results["source_target_shift"])
    baticm_saber_noncollapsed, baticm_saber_total = _saber_noncollapsed(baticm_results["results"])

    source_admissible = int(source_admissibility["pass"]) + int(source_admissibility["restricted"])
    vin_admissible = int(vin_admissibility["pass"]) + int(vin_admissibility["restricted"])
    baticm_admissible = int(baticm_admissibility["pass"]) + int(baticm_admissibility["restricted"])

    md: list[str] = []
    md.append("# Generalization Ladder")
    md.append("")
    md.append(
        "This page compresses the paper's second innovation into a single **generalization governance ladder**. "
        "It is not a cross-domain accuracy ladder. Instead, it shows how the same audit core moves from the reference domain "
        "to the first external target and then to the second external target while remaining shift-aware and conservatively governed."
    )
    md.append("")
    md.append("## Inputs")
    md.append("")
    md.append(f"- Source admissibility: `{paths['source_admissibility']}`")
    md.append(f"- Source conditional credibility: `{paths['source_conditional']}`")
    md.append(f"- vin93 transfer: `{paths['vin_results']}`")
    md.append(f"- vin93 admissibility: `{paths['vin_admissibility']}`")
    md.append(f"- vin93 conditional credibility: `{paths['vin_conditional']}`")
    md.append(f"- BatICM transfer: `{paths['baticm_results']}`")
    md.append(f"- BatICM admissibility: `{paths['baticm_admissibility']}`")
    md.append(f"- BatICM conditional credibility: `{paths['baticm_conditional']}`")
    md.append("")
    md.append("## Table 1. Generalization Governance Ladder")
    md.append("")
    md.append("| Domain | Role | Shift Intensity | Non-collapsed SABER Models | Admissible Ratio | Evaluable Ratio | Interpretation |")
    md.append("| --- | --- | --- | --- | --- | --- | --- |")
    md.append(
        f"| Source | Reference domain | `0.00 (reference)` | `N/A (reference)` | `{_fmt_ratio(source_admissible, int(source_admissibility['completed']))}` | `{_fmt_ratio(int(source_conditional['evaluable_samples']), int(source_admissibility['completed']))}` | Reference-domain baseline for evidence and governance. Benchmark-usable windows are not automatically audit-admissible. |"
    )
    md.append(
        f"| vin93 | External target 1 | `{vin_shift:.2f}` | `{vin_saber_noncollapsed}/{vin_saber_total}` | `{_fmt_ratio(vin_admissible, int(vin_admissibility['completed']))}` | `{_fmt_ratio(int(vin_conditional['evaluable_samples']), int(vin_admissibility['completed']))}` | First external target under strong shift; transfer remains operational, but governance blocks all target-side audit use under current evidence requirements. |"
    )
    md.append(
        f"| BatICM | External target 2 | `{baticm_shift:.2f}` | `{baticm_saber_noncollapsed}/{baticm_saber_total}` | `{_fmt_ratio(baticm_admissible, int(baticm_admissibility['completed']))}` | `{_fmt_ratio(int(baticm_conditional['evaluable_samples']), int(baticm_admissibility['completed']))}` | Second external target shows reusable audit-core behavior with conservative gating and a non-zero admissible/evaluable subset. |"
    )
    md.append("")
    md.append("## Table 2. How To Read This Ladder")
    md.append("")
    md.append("| Rule | Meaning |")
    md.append("| --- | --- |")
    md.append("| `source` is reference | It anchors the framework but does not participate in target-side collapse comparison. |")
    md.append("| `vin93` and `BatICM` are external targets | Their rows summarize **transfer behavior + governance**, not cross-domain accuracy. |")
    md.append("| `Non-collapsed SABER Models` is SABER-only | This isolates framework-level transfer stability instead of mixing in standalone baselines. |")
    md.append("")
    md.append("## Shift Notes")
    md.append("")
    md.append(f"- `vin93` top shifted feature: `{vin_top_feature}` with max absolute z-score `{vin_shift:.2f}`.")
    md.append(f"- `BatICM` top shifted feature: `{baticm_top_feature}` with max absolute z-score `{baticm_shift:.2f}`.")
    md.append("")
    md.append("## Interpretation")
    md.append("")
    md.append(
        "The ladder should be read as a framework-level generalization result. "
        "Generalization here does not mean that external domains automatically receive high-confidence audit output. "
        "It means the same evidence interface and audit core remain reusable, SABER transfer stays non-collapsed on external targets, "
        "and stronger shift leads to more conservative admissibility and conditional credibility outcomes rather than overconfident reporting."
    )
    md.append("")
    return "\n".join(md)


def main() -> None:
    parser = argparse.ArgumentParser(description="Build a generalization ladder markdown report.")
    parser.add_argument("--source-admissibility", type=Path, default=DEFAULT_SOURCE_ADMISSIBILITY)
    parser.add_argument("--source-conditional", type=Path, default=DEFAULT_SOURCE_CONDITIONAL)
    parser.add_argument("--vin-results", type=Path, default=DEFAULT_VIN_RESULTS)
    parser.add_argument("--vin-admissibility", type=Path, default=DEFAULT_VIN_ADMISSIBILITY)
    parser.add_argument("--vin-conditional", type=Path, default=DEFAULT_VIN_CONDITIONAL)
    parser.add_argument("--baticm-results", type=Path, default=DEFAULT_BATICM_RESULTS)
    parser.add_argument("--baticm-admissibility", type=Path, default=DEFAULT_BATICM_ADMISSIBILITY)
    parser.add_argument("--baticm-conditional", type=Path, default=DEFAULT_BATICM_CONDITIONAL)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    content = build_markdown(
        source_admissibility=_load_json(args.source_admissibility),
        source_conditional=_load_json(args.source_conditional),
        vin_results=_load_json(args.vin_results),
        vin_admissibility=_load_json(args.vin_admissibility),
        vin_conditional=_load_json(args.vin_conditional),
        baticm_results=_load_json(args.baticm_results),
        baticm_admissibility=_load_json(args.baticm_admissibility),
        baticm_conditional=_load_json(args.baticm_conditional),
        paths={
            "source_admissibility": args.source_admissibility,
            "source_conditional": args.source_conditional,
            "vin_results": args.vin_results,
            "vin_admissibility": args.vin_admissibility,
            "vin_conditional": args.vin_conditional,
            "baticm_results": args.baticm_results,
            "baticm_admissibility": args.baticm_admissibility,
            "baticm_conditional": args.baticm_conditional,
        },
    )
    args.output.write_text(content, encoding="utf-8")
    print(f"Wrote: {args.output}")


if __name__ == "__main__":
    main()
