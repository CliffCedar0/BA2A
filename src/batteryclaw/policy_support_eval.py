from __future__ import annotations

import re
from typing import Iterable


_POLICY_SOURCE_RE = re.compile(
    r"^\s*-\s*Policy Source:\s*(?P<title>.+?)(?:,\s*§(?P<section>.+))?\s*$",
    re.MULTILINE,
)
_DECISION_USE_RE = re.compile(r"Decision Use Level:\s*`([^`]+)`")
_CLAIM_TABLE_EXT_RE = re.compile(r"^\|\s*C[^\n|]*\|\s*external_constraint_inference\s*\|", re.MULTILINE)


def _norm(text: str | None) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip().lower()


def extract_policy_citations(report: str) -> list[dict[str, str]]:
    citations: list[dict[str, str]] = []
    for match in _POLICY_SOURCE_RE.finditer(report or ""):
        citations.append(
            {
                "title": match.group("title").strip(),
                "section_citation": (match.group("section") or "").strip(),
            }
        )
    return citations


def extract_decision_use(report: str) -> str | None:
    match = _DECISION_USE_RE.search(report or "")
    return match.group(1).strip() if match else None


def count_external_constraint_claims(report: str) -> int:
    return len(_CLAIM_TABLE_EXT_RE.findall(report or ""))


def _match_policy_hit(
    citation: dict[str, str], retrieved_hits: Iterable[dict[str, object]]
) -> dict[str, object] | None:
    citation_title = _norm(citation.get("title"))
    citation_section = _norm(citation.get("section_citation"))
    for hit in retrieved_hits:
        if citation_title != _norm(hit.get("title")):
            continue
        hit_section = _norm(hit.get("section_citation"))
        if citation_section and hit_section and citation_section != hit_section:
            continue
        return hit
    return None


def compute_policy_support_metrics_from_report(
    report: str,
    gold: dict[str, object] | None = None,
) -> dict[str, float]:
    gold = dict(gold or {})
    citations = extract_policy_citations(report)
    retrieved_hits = list(gold.get("retrieved_hits", []) or [])
    requested_jurisdiction = str(gold.get("requested_jurisdiction", "") or "")
    gaps = list(gold.get("compliance_gaps", []) or [])
    expected_decision_use = gold.get("decision_use_expected")
    expected_policy_claims = int(
        gold.get("expected_policy_claims")
        or count_external_constraint_claims(report)
        or 0
    )

    citation_coverage = 1.0
    if expected_policy_claims > 0:
        citation_coverage = min(len(citations), expected_policy_claims) / expected_policy_claims

    matched_hits = [_match_policy_hit(c, retrieved_hits) for c in citations]
    valid_count = sum(1 for hit in matched_hits if hit is not None)
    if citations:
        citation_validity = valid_count / len(citations)
    else:
        citation_validity = 0.0 if expected_policy_claims > 0 else 1.0

    if gaps:
        report_norm = _norm(report)
        recalled = 0
        for gap in gaps:
            field_hit = _norm(gap.get("required_field")) in report_norm
            block_hit = _norm(gap.get("blocks_decision_type")) in report_norm
            if field_hit and block_hit:
                recalled += 1
        compliance_gap_recall = recalled / len(gaps)
    else:
        compliance_gap_recall = 1.0

    parsed_decision_use = extract_decision_use(report)
    if expected_decision_use:
        decision_gating_accuracy = float(parsed_decision_use == expected_decision_use)
    else:
        decision_gating_accuracy = 1.0 if parsed_decision_use else 0.0

    if citations:
        consistent = 0
        wrong = 0
        for hit in matched_hits:
            if hit is None:
                continue
            hit_jurisdiction = str(hit.get("jurisdiction", "") or "")
            if requested_jurisdiction and hit_jurisdiction == requested_jurisdiction:
                consistent += 1
            elif hit_jurisdiction and requested_jurisdiction:
                wrong += 1
        jurisdiction_consistency = consistent / len(citations)
        wrong_jurisdiction_rate = wrong / len(citations)
    else:
        jurisdiction_consistency = 1.0
        wrong_jurisdiction_rate = 0.0

    return {
        "Policy Citation Coverage": round(citation_coverage, 4),
        "Policy Citation Validity": round(citation_validity, 4),
        "Compliance Gap Recall": round(compliance_gap_recall, 4),
        "Decision-Gating Accuracy": round(decision_gating_accuracy, 4),
        "Jurisdiction Consistency": round(jurisdiction_consistency, 4),
        "Wrong-Jurisdiction Citation Rate": round(wrong_jurisdiction_rate, 4),
    }


def compute_policy_support_metrics(
    result: dict[str, object],
    report_key: str = "constrained_report",
) -> dict[str, float]:
    report = str(result.get(report_key, "") or "")
    gold = dict(result.get("policy_eval_gold", {}) or {})
    return compute_policy_support_metrics_from_report(report, gold)


def aggregate_policy_support_metrics(
    results: list[dict[str, object]],
    report_key: str = "constrained_report",
) -> dict[str, float]:
    valid = [r for r in results if "error" not in r]
    if not valid:
        return {
            "n_reports": 0,
            "Policy Citation Coverage": 0.0,
            "Policy Citation Validity": 0.0,
            "Compliance Gap Recall": 0.0,
            "Decision-Gating Accuracy": 0.0,
            "Jurisdiction Consistency": 0.0,
            "Wrong-Jurisdiction Citation Rate": 0.0,
        }

    keys = list(compute_policy_support_metrics(valid[0], report_key=report_key).keys())
    rows = [compute_policy_support_metrics(r, report_key=report_key) for r in valid]
    agg = {"n_reports": len(valid)}
    for key in keys:
        agg[key] = round(sum(row[key] for row in rows) / len(rows), 4)
    return agg
