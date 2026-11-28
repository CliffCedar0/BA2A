from __future__ import annotations

from typing import Any

from .contracts import validate_contract


_MARKDOWN_ESCAPES = "\\`*_{}[]()#+-.!|>"


def render_completion_markdown(completion: dict[str, object]) -> str:
    validate_contract("completion", completion)

    lines: list[str] = [
        f"# Case {_escape(str(completion['case_id']))}",
        "",
        "## Audit Risk",
        "",
        _escape(str(completion["audit_risk_level"])),
        "",
        "## Claims",
        "",
    ]

    for claim in completion["claims"]:  # type: ignore[index]
        claim_dict = _dict(claim)
        lines.extend(_render_claim(claim_dict))

    lines.extend(["## Missing Evidence", ""])
    missing = completion["missing_evidence"]  # type: ignore[index]
    if missing:
        for item in missing:
            item_dict = _dict(item)
            lines.append(
                "- "
                f"{_escape(str(item_dict['missing_id']))} "
                f"\\({_escape(str(item_dict['severity']))}\\): "
                f"{_escape(str(item_dict['description']))}"
            )
    else:
        lines.append("- none")

    uncertainty = _dict(completion["uncertainty"])
    reasons = uncertainty["reasons"]
    reason_text = ", ".join(_escape(str(reason)) for reason in reasons) if reasons else "none"
    lines.extend(
        [
            "",
            "## Uncertainty",
            "",
            f"- Level: {_escape(str(uncertainty['level']))}",
            f"- Reasons: {reason_text}",
            "",
            "## Summary",
            "",
            _escape(str(completion["audit_summary"])),
        ]
    )
    return "\n".join(lines) + "\n"


def _render_claim(claim: dict[str, Any]) -> list[str]:
    evidence_refs = ", ".join(_escape(str(ref)) for ref in claim["evidence_refs"])
    numeric = claim.get("numeric_assertions") or []
    numeric_text = "; ".join(_render_numeric(_dict(item)) for item in numeric)
    if not numeric_text:
        numeric_text = "none"
    return [
        f"### {_escape(str(claim['claim_id']))}",
        "",
        f"- Status: {_escape(str(claim['support_status']))}",
        f"- Evidence: {evidence_refs or 'none'}",
        f"- Numeric: {numeric_text}",
        f"- Rationale: {_escape(str(claim['rationale']))}",
        "",
    ]


def _render_numeric(assertion: dict[str, Any]) -> str:
    value = assertion["value"]
    if isinstance(value, int):
        rendered = str(value)
    else:
        rendered = format(float(value), ".15g")
    return (
        f"{_escape(str(assertion['key']))} = {rendered} "
        f"{_escape(str(assertion['unit']))} "
        f"\\(ref: {_escape(str(assertion['reference_id']))}\\)"
    )


def _escape(value: str) -> str:
    escaped = []
    for char in value:
        if char in _MARKDOWN_ESCAPES:
            escaped.append(f"\\{char}")
        else:
            escaped.append(char)
    return "".join(escaped)


def _dict(value: object) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise TypeError("validated completion unexpectedly contained a non-object")
    return value
