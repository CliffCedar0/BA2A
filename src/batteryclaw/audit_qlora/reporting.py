from __future__ import annotations

from typing import Any


def liu_report_blocks() -> list[tuple[int, int]]:
    return [(1, 11), (12, 21), (22, 32)]


def build_final_report(summary: dict[str, Any]) -> str:
    lines = [
        "# Audit QLoRA Experiment Report",
        "",
        "## Selected checkpoints",
        _format_mapping(summary.get("selected_checkpoints", {})),
        "",
        "## Efficiency audit",
        _format_mapping(summary.get("adapter_sizes_mib", {})),
        "",
        "## Primary metrics",
        _format_mapping(summary.get("primary_metrics", {})),
        "",
        "## Liu vin93 stress test",
        "Liu vin93 is descriptive only; it has no confidence interval or success gate.",
        "",
        "## Success criteria",
        _format_mapping(summary.get("success_criteria", {})),
    ]
    return "\n".join(lines) + "\n"


def _format_mapping(value: dict[str, Any]) -> str:
    if not value:
        return "- none"
    return "\n".join(f"- {key}: {value[key]}" for key in sorted(value))
