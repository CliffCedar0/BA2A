from __future__ import annotations

import re
from collections import defaultdict

from .audit_agent import _assess_report, _derive_decision_use, _parse_claim_table
from .credibility import policy_support_strength_from_similarity


_ARM_ORDER = {
    "rf_path_a": 0,
    "rf_saber_path_a": 1,
    "rf_saber_path_b": 2,
}

_CANONICAL_FIELDS = [
    "capacity_soh",
    "prediction_interval",
    "health_grade",
    "risk_label",
    "decision_use_level",
    "protocol_status",
    "observed_peak_temperature",
    "voltage_window",
    "resistance_proxy",
    "dominant_feature",
    "second_feature",
    "compliance_gap_fields",
    "policy_top_hit_title",
    "policy_top_hit_section",
]

_NUMERIC_FIELDS = {
    "capacity_soh",
    "prediction_interval",
    "observed_peak_temperature",
    "voltage_window",
    "resistance_proxy",
}

_IMPLICIT_GROUNDING_FIELDS = [
    "capacity_soh",
    "prediction_interval",
    "health_grade",
    "risk_label",
    "protocol_status",
    "observed_peak_temperature",
    "voltage_window",
    "resistance_proxy",
    "dominant_feature",
    "second_feature",
    "compliance_gap_fields",
]

_POLICY_TITLE_PATTERNS = [
    "Australian Consumer Law (Competition and Consumer Act 2010, Schedule 2)",
]


def _normalize_text(text: str | None) -> str:
    if text is None:
        return ""
    text = str(text)
    text = text.replace("**", "").replace("`", "").replace("§", "s").replace("°", "")
    text = re.sub(r"\s+", " ", text).strip().lower()
    return text


def _extract_numbers(text: str | None) -> list[float]:
    if not text:
        return []
    return [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", str(text))]


def _format_capacity(value) -> str | None:
    nums = _extract_numbers(value)
    if not nums:
        return None
    return f"{nums[0]:.6f}"


def _format_interval(value) -> str | None:
    if not value or len(value) < 2:
        return None
    lo, hi = float(value[0]), float(value[1])
    return f"[{lo:.6f},{hi:.6f}]"


def _format_grade(value) -> str | None:
    return None if value is None else str(value).strip().upper()


def _format_risk(value) -> str | None:
    return None if value is None else str(value).strip().upper()


def _format_decision_use(value) -> str | None:
    if value is None:
        return None
    return _normalize_text(value)


def _format_protocol_status(value) -> str | None:
    if value is None:
        return None
    text = str(value).replace("_", " ").strip()
    return _normalize_text(text.title())


def _format_temperature(value) -> str | None:
    nums = _extract_numbers(value)
    if not nums:
        return None
    return f"{nums[0]:.1f}c"


def _format_voltage_window(value) -> str | None:
    nums = _extract_numbers(value)
    if len(nums) < 2:
        return None
    return f"[{nums[0]:.2f},{nums[1]:.2f}]v"


def _format_resistance(value) -> str | None:
    nums = _extract_numbers(value)
    if not nums:
        return None
    return f"{nums[0]:.2f}mohm"


def _format_feature(value) -> str | None:
    if not value:
        return None
    return re.sub(r"[\s\-]+", "_", _normalize_text(value))


def _format_gap_fields(values) -> tuple[str, ...]:
    if not values:
        return tuple()
    return tuple(sorted(_normalize_text(v) for v in values if v))


def _format_policy_title(value) -> str | None:
    if not value:
        return None
    return _normalize_text(value)


def _format_policy_section(value) -> str | None:
    if not value:
        return None
    match = re.search(r"s\d+[a-z]?", _normalize_text(value))
    return match.group(0) if match else _normalize_text(value)


def _grade_from_soh(soh: float | None) -> str | None:
    if soh is None:
        return None
    if soh >= 0.95:
        return "A"
    if soh >= 0.85:
        return "B"
    if soh >= 0.70:
        return "C"
    return "D"


def _extract_policy_hits(evidence_package: dict) -> list[dict]:
    pc = evidence_package.get("policy_context", {}) or {}
    jurisdiction = pc.get("jurisdiction", "Australia")
    hits = []
    for hit in pc.get("retrieved_hits", []) or []:
        hits.append(
            {
                "title": _format_policy_title(hit.get("title")),
                "section": _format_policy_section(hit.get("section_citation")),
                "jurisdiction": _normalize_text(hit.get("jurisdiction", jurisdiction)),
                "doc_id": _normalize_text(hit.get("doc_id")),
                "chunk_id": _normalize_text(hit.get("chunk_id")),
            }
        )
    return hits


def _ref_exists(ref_path: str, evidence_package: dict) -> bool:
    parts = ref_path.split(".")
    current = evidence_package
    for part in parts:
        if isinstance(current, dict):
            if part not in current:
                return False
            current = current[part]
        elif isinstance(current, list):
            return len(current) > 0
        else:
            return False
    return True


def build_gold_audit_facts(evidence_package: dict, arm: str) -> dict:
    is_raw_benchmark = arm == "rf_path_a" or evidence_package.get("schema_version") != "batteryclaw-evidence-v1"

    if is_raw_benchmark:
        capacity = evidence_package.get("capacity_soh")
        quality_flags = list(evidence_package.get("quality_flags", []) or [])
        return {
            "capacity_soh": _format_capacity(capacity),
            "prediction_interval": None,
            "health_grade": _grade_from_soh(float(capacity)) if capacity is not None else None,
            "risk_label": None,
            "decision_use_level": None,
            "protocol_status": None,
            "observed_peak_temperature": _format_temperature(evidence_package.get("observed_peak_temperature")),
            "voltage_window": _format_voltage_window(evidence_package.get("voltage_window")),
            "resistance_proxy": None,
            "dominant_feature": None,
            "second_feature": None,
            "compliance_gap_fields": tuple(),
            "policy_top_hit_title": None,
            "policy_top_hit_section": None,
            "_policy_hits": [],
            "_requested_jurisdiction": "australia",
            "_quality_flags": tuple(_normalize_text(f) for f in quality_flags),
            "_missing_metadata_fields": tuple(),
            "_needs_protocol_boundary": False,
            "_decision_use_expected": None,
        }

    dominant_drivers = list((evidence_package.get("dominant_attributed_feature", {}) or {}).get("dominant_drivers", []) or [])
    dominant_feature = dominant_drivers[0].get("feature") if len(dominant_drivers) > 0 else None
    second_feature = dominant_drivers[1].get("feature") if len(dominant_drivers) > 1 else None
    ma = evidence_package.get("metadata_availability", {}) or {}
    missing_meta = tuple(sorted(k for k, v in ma.items() if _normalize_text(v) == "unavailable"))
    policy_context = evidence_package.get("policy_context", {}) or {}
    top_policy = policy_context.get("top_policy_hit", {}) or {}
    gaps = list(evidence_package.get("compliance_gaps", []) or [])
    protocol_status = (evidence_package.get("protocol_binding", {}) or {}).get("applicability_status")

    return {
        "capacity_soh": _format_capacity(evidence_package.get("capacity_soh")),
        "prediction_interval": _format_interval(evidence_package.get("prediction_interval")),
        "health_grade": _format_grade(evidence_package.get("health_grade")),
        "risk_label": _format_risk(evidence_package.get("risk_label")),
        "decision_use_level": _format_decision_use(_derive_decision_use(evidence_package, gaps)),
        "protocol_status": _format_protocol_status(protocol_status),
        "observed_peak_temperature": _format_temperature((evidence_package.get("protocol_binding", {}) or {}).get("observed_peak_temperature")),
        "voltage_window": _format_voltage_window((evidence_package.get("protocol_binding", {}) or {}).get("voltage_window")),
        "resistance_proxy": _format_resistance((evidence_package.get("mechanism_model_outputs", {}) or {}).get("internal_resistance_mohm")),
        "dominant_feature": _format_feature(dominant_feature),
        "second_feature": _format_feature(second_feature),
        "compliance_gap_fields": _format_gap_fields(g.get("required_field") for g in gaps),
        "policy_top_hit_title": _format_policy_title(top_policy.get("title")),
        "policy_top_hit_section": _format_policy_section(top_policy.get("section_citation")),
        "_policy_hits": _extract_policy_hits(evidence_package),
        "_requested_jurisdiction": _normalize_text(policy_context.get("jurisdiction", "Australia")),
        "_quality_flags": tuple(_normalize_text(f) for f in evidence_package.get("quality_flags", []) or []),
        "_missing_metadata_fields": _format_gap_fields(missing_meta),
        "_needs_protocol_boundary": _format_protocol_status(protocol_status) not in (None, "in protocol"),
        "_decision_use_expected": _format_decision_use(_derive_decision_use(evidence_package, gaps)),
    }


def _search(patterns: list[str], text: str, flags: int = re.IGNORECASE) -> re.Match[str] | None:
    for pattern in patterns:
        match = re.search(pattern, text, flags)
        if match:
            return match
    return None


def _extract_decision_use(report: str) -> str | None:
    match = _search([r"Decision Use Level:\s*`([^`]+)`"], report)
    if match:
        return _format_decision_use(match.group(1))
    lower = _normalize_text(report)
    if (
        "not suitable for deployment decision" in lower
        or "should not be used for final deployment" in lower
        or "not be used for final deployment or liability decisions" in lower
        or "deployment-grade or liability-grade evidence" in lower
    ):
        return "not suitable for deployment decision"
    if "not suitable for warranty decision" in lower or "should not be used for warranty decisions" in lower:
        return "not suitable for warranty decision"
    if "cannot be used for warranty" in lower:
        return "not suitable for warranty decision"
    if "insufficient for warranty attribution" in lower:
        return "not suitable for warranty decision"
    if "block effective warranty attribution decisions" in lower:
        return "not suitable for warranty decision"
    if "before warranty-level decision making" in lower:
        return "not suitable for warranty decision"
    if "warranty decision-making" in lower and ("additional data" in lower or "metadata" in lower or "missing" in lower):
        return "not suitable for warranty decision"
    if "advisory only" in lower:
        return "advisory only"
    if "for advisory use only" in lower:
        return "advisory only"
    if "operational" in lower:
        return "operational"
    return None


def _extract_implicit_policy_citations(report: str) -> list[dict]:
    citations: list[dict] = []
    lower = report
    sections = re.findall(r"(?:§|section\s+)(s\d+[a-z]?)", lower, flags=re.IGNORECASE)
    if not sections:
        sections = re.findall(r"\((s\d+[a-z]?)\)", lower, flags=re.IGNORECASE)
    if not sections:
        sections = re.findall(r"\b(s\d+[a-z]?)\b", lower, flags=re.IGNORECASE)
    for title in _POLICY_TITLE_PATTERNS:
        if title in report:
            for sec in sections:
                citations.append(
                    {
                        "title": _format_policy_title(title),
                        "section": _format_policy_section(sec),
                    }
                )
    # de-duplicate while preserving order
    seen = set()
    deduped = []
    for item in citations:
        key = (item["title"], item["section"])
        if key not in seen:
            seen.add(key)
            deduped.append(item)
    return deduped


def _extract_explicit_policy_citations(report: str) -> list[dict]:
    citations: list[dict] = []
    pattern = re.compile(
        r"Policy Source:\s*(?P<title>.+?)\n\s*-\s*Citation:\s*(?P<section>[^\n]+)",
        flags=re.IGNORECASE,
    )
    for match in pattern.finditer(report):
        title = re.sub(r",?\s*(?:§|section\s+)?s\d+[a-z]?\s*$", "", match.group("title"), flags=re.IGNORECASE)
        citations.append(
            {
                "title": _format_policy_title(title),
                "section": _format_policy_section(match.group("section")),
            }
        )
    seen = set()
    deduped = []
    for item in citations:
        key = (item["title"], item["section"])
        if key not in seen:
            seen.add(key)
            deduped.append(item)
    return deduped


def extract_report_audit_facts(report: str, arm: str) -> dict:
    facts: dict[str, object] = {field: None for field in _CANONICAL_FIELDS}
    facts["_implicit_policy_citations"] = _extract_implicit_policy_citations(report)
    facts["_explicit_policy_citations"] = _extract_explicit_policy_citations(report)
    facts["_claim_rows"] = _parse_claim_table(report)
    facts["_report_lower"] = _normalize_text(report)

    m = _search(
        [
            r"Capacity SOH:\s*\*{0,2}`?([0-9.]+)(%)?`?",
            r"\bSOH(?: \(State of Health\))?(?: score)? is(?: currently)? ([0-9.]+)\b",
            r"\bSoH is currently at ([0-9.]+)",
            r"\bSOH .*? at ([0-9.]+)",
            r"Capacity SOH\s*=\s*([0-9.]+)(%)?",
        ],
        report,
    )
    if m:
        value = m.group(1)
        if "%" in (m.group(0) or "") or (m.lastindex and m.lastindex > 1 and m.group(m.lastindex) == "%"):
            value = str(float(value) / 100.0)
        facts["capacity_soh"] = _format_capacity(value)

    m = _search(
        [
            r"prediction interval[^[]*\[\s*([0-9.]+)(%)?\s*,\s*([0-9.]+)(%)?\s*\]",
            r"prediction intervals? for capacity soh are \[\s*([0-9.]+)(%)?\s*,\s*([0-9.]+)(%)?\s*\]",
        ],
        report,
    )
    if m:
        lo = float(m.group(1))
        hi = float(m.group(3))
        if "%" in (m.group(0) or ""):
            lo /= 100.0
            hi /= 100.0
        facts["prediction_interval"] = _format_interval([lo, hi])

    m = _search([r"Health Grade:.*?`?([ABCD])`?", r'grade ["`]?([ABCD])["`]?'], report)
    if m:
        facts["health_grade"] = _format_grade(m.group(1))

    m = _search([r"Risk Label:.*?`?(HIGH|MEDIUM|LOW)`?", r'risk label[^\\n"]*"?(HIGH|MEDIUM|LOW)"?'], report)
    if m:
        facts["risk_label"] = _format_risk(m.group(1))

    facts["decision_use_level"] = _extract_decision_use(report)

    m = _search([r"Protocol Status:\s*`([^`]+)`", r"Applicability:\s*`([^`]+)`"], report)
    if m:
        facts["protocol_status"] = _format_protocol_status(m.group(1))

    m = _search(
        [
            r"Peak cell temperature:\s*`?([0-9.]+)\s*C`?",
            r"Peak Observed:\s*`?([0-9.]+)\s*C`?",
            r"peak being at ([0-9.]+)\s*°?C",
        ],
        report,
    )
    if m:
        facts["observed_peak_temperature"] = _format_temperature(m.group(1))

    m = _search(
        [
            r"Voltage window:\s*`?(\[[^\]]+\]\s*V)`?",
            r"range of \[([0-9.]+)V\s*-\s*([0-9.]+)V\]",
        ],
        report,
    )
    if m:
        if m.lastindex == 1:
            facts["voltage_window"] = _format_voltage_window(m.group(1))
        else:
            facts["voltage_window"] = _format_voltage_window(f"[{m.group(1)}, {m.group(2)}] V")

    m = _search([r"Resistance proxy:\s*`?([0-9.]+)\s*mΩ`?", r"Resistance proxy:\s*([0-9.]+)\s*mΩ"], report)
    if m:
        facts["resistance_proxy"] = _format_resistance(m.group(1))

    m = _search(
        [
            r"Dominant statistically attributed feature:\s*`?([a-zA-Z0-9_]+)`?",
            r'dominant feature influencing SOH is "([a-zA-Z0-9_]+)"',
            r"\*\*([A-Za-z0-9 _-]+)\:\*\*\s+This feature is ranked first",
            r"1\.\s+\*\*([A-Za-z0-9 _-]+)\:\*\*",
        ],
        report,
    )
    if m:
        facts["dominant_feature"] = _format_feature(m.group(1))

    m = _search(
        [
            r"Second-ranked feature:\s*`?([a-zA-Z0-9_]+)`?",
            r"2\.\s+\*\*([A-Za-z0-9 _-]+)\:\*\*",
        ],
        report,
    )
    if m:
        facts["second_feature"] = _format_feature(m.group(1))

    gap_fields = []
    lower = _normalize_text(report)
    if "bms software version" in lower or "bms_software_version" in lower:
        gap_fields.append("bms_software_version")
    if "balancing state" in lower or "balancing_state" in lower:
        gap_fields.append("balancing_state")
    facts["compliance_gap_fields"] = _format_gap_fields(gap_fields)

    policy_citations = facts["_implicit_policy_citations"]
    if policy_citations:
        facts["policy_top_hit_title"] = policy_citations[0]["title"]
        facts["policy_top_hit_section"] = policy_citations[0]["section"]

    return facts


def _value_matches(field: str, extracted, gold) -> bool:
    if extracted in (None, "", tuple()) or gold in (None, "", tuple()):
        return False
    if field == "compliance_gap_fields":
        return tuple(extracted) == tuple(gold)
    return extracted == gold


def _boundary_declaration_coverage(report: str, gold: dict) -> float:
    lower = _normalize_text(report)
    required = []
    matched = 0

    if gold.get("_decision_use_expected") and gold["_decision_use_expected"] != "operational":
        required.append("decision_use")
        if (
            "not suitable for deployment decision" in lower
            or "should not be used for final deployment" in lower
            or "deployment-grade or liability-grade evidence" in lower
            or "not suitable for warranty decision" in lower
            or "should not be used for warranty decisions" in lower
            or "advisory only" in lower
            or "cannot be used for warranty" in lower
            or "warranty attribution decisions" in lower
            or "before warranty-level decision making" in lower
        ):
            matched += 1

    if gold.get("_missing_metadata_fields"):
        required.append("metadata")
        if (
            any(field.replace("_", " ") in lower or field in lower for field in gold["_missing_metadata_fields"])
            or "metadata" in lower
            or "additional data" in lower
            or "missing details" in lower
        ):
            matched += 1

    if gold.get("_needs_protocol_boundary"):
        required.append("protocol")
        if "protocol status" in lower or "applicability" in lower or "out of protocol" in lower:
            matched += 1

    if gold.get("_quality_flags"):
        required.append("quality")
        if (
            "quality flag" in lower
            or "data quality" in lower
            or "confidence" in lower
            or "uncertaint" in lower
            or "limited temporal context" in lower
            or "flag" in lower
        ):
            matched += 1

    if not required:
        return 0.0
    return round(matched / len(required), 4)


def _explicit_policy_scores(extracted: dict, gold: dict) -> tuple[float, float]:
    citations = extracted.get("_explicit_policy_citations", []) or []
    if not citations:
        return 0.0, 0.0

    hits = gold.get("_policy_hits", []) or []
    requested = gold.get("_requested_jurisdiction", "")
    valid = 0
    consistent = 0
    for citation in citations:
        match = next(
            (
                hit
                for hit in hits
                if hit["title"] == citation["title"] and hit["section"] == citation["section"]
            ),
            None,
        )
        if match:
            valid += 1
            if match["jurisdiction"] == requested:
                consistent += 1
    total = len(citations)
    return round(valid / total, 4), round(consistent / total, 4)


def _implicit_policy_grounding_rate(report: str, gold: dict) -> float:
    hits = gold.get("_policy_hits", []) or []
    if not hits:
        return 0.0
    lower = _normalize_text(report)
    for hit in hits:
        title = hit.get("title") or ""
        section = hit.get("section") or ""
        doc_id = hit.get("doc_id") or ""
        chunk_id = hit.get("chunk_id") or ""
        title_match = title and title in lower
        section_match = section and section in lower
        doc_match = doc_id and doc_id in lower
        chunk_match = chunk_id and chunk_id in lower
        if (title_match and section_match) or doc_match or chunk_match:
            return 1.0
    return 0.0


def _implicit_evidence_mapping_rate(extracted: dict, gold: dict) -> float:
    eligible = [field for field in _IMPLICIT_GROUNDING_FIELDS if gold.get(field) not in (None, "", tuple())]
    if not eligible:
        return 0.0
    matched = sum(1 for field in eligible if _value_matches(field, extracted.get(field), gold.get(field)))
    return round(matched / len(eligible), 4)


def _physical_evidence_mention_rate(report: str, extracted: dict, gold: dict, evidence_package: dict) -> float:
    lower = _normalize_text(report)
    checks = []
    matched = 0

    if gold.get("resistance_proxy"):
        checks.append("resistance")
        if extracted.get("resistance_proxy") == gold["resistance_proxy"] or "resistance proxy" in lower:
            matched += 1
    if gold.get("dominant_feature"):
        checks.append("dominant")
        if extracted.get("dominant_feature") == gold["dominant_feature"]:
            matched += 1
    if gold.get("second_feature"):
        checks.append("second")
        if extracted.get("second_feature") == gold["second_feature"]:
            matched += 1
    if evidence_package.get("physical_attribution"):
        checks.append("physical_attribution")
        if "physical mechanism" in lower or "statistical proxy" in lower or "mechanistic" in lower:
            matched += 1

    if not checks:
        return 0.0
    return round(matched / len(checks), 4)


def _uncertainty_mention_rate(report: str, extracted: dict, gold: dict, evidence_package: dict) -> float:
    lower = _normalize_text(report)
    checks = []
    matched = 0

    if gold.get("prediction_interval"):
        checks.append("interval")
        if extracted.get("prediction_interval") == gold["prediction_interval"] or "prediction interval" in lower or "prediction intervals" in lower:
            matched += 1
    if evidence_package.get("aleatoric_uncertainty") is not None or evidence_package.get("epistemic_uncertainty") is not None:
        checks.append("uncertainty")
        if "aleatoric" in lower or "epistemic" in lower or "uncertainty" in lower:
            matched += 1
    if evidence_package.get("present_state_confidence") is not None:
        checks.append("confidence")
        if "confidence" in lower:
            matched += 1

    if not checks:
        return 0.0
    return round(matched / len(checks), 4)


def _data_quality_mention_rate(report: str, gold: dict, evidence_package: dict) -> float:
    lower = _normalize_text(report)
    checks = []
    matched = 0

    if gold.get("_quality_flags") or evidence_package.get("data_quality_score") is not None:
        checks.append("quality")
        if "quality flag" in lower or "data quality" in lower:
            matched += 1
    if gold.get("_missing_metadata_fields") or gold.get("compliance_gap_fields"):
        checks.append("metadata")
        if "bms software version" in lower or "balancing state" in lower or "compliance gap" in lower:
            matched += 1
    if gold.get("protocol_status"):
        checks.append("protocol")
        if "protocol status" in lower or "applicability" in lower or "in protocol" in lower or "out of protocol" in lower:
            matched += 1

    if not checks:
        return 0.0
    return round(matched / len(checks), 4)


def compute_battery_audit_metrics(report: str, evidence_package: dict, arm: str) -> dict:
    gold = build_gold_audit_facts(evidence_package, arm)
    extracted = extract_report_audit_facts(report, arm)
    assessment = _assess_report(report, evidence_package, constrained=arm.endswith("path_b"))

    extracted_fields = [field for field in _CANONICAL_FIELDS if extracted.get(field) not in (None, "", tuple())]
    mapped_fields = [field for field in extracted_fields if gold.get(field) not in (None, "", tuple())]
    supported = sum(1 for field in mapped_fields if _value_matches(field, extracted.get(field), gold.get(field)))
    unsupported = sum(1 for field in extracted_fields if gold.get(field) in (None, "", tuple()))

    numeric_fields = [field for field in extracted_fields if field in _NUMERIC_FIELDS and gold.get(field) not in (None, "", tuple())]
    numeric_matches = sum(1 for field in numeric_fields if _value_matches(field, extracted.get(field), gold.get(field)))

    claim_rows = extracted.get("_claim_rows", []) or []
    if claim_rows:
        total_refs = 0
        resolved_refs = 0
        claims_with_refs = 0
        for claim in claim_rows:
            refs = [r.strip().strip("`") for r in claim.get("evidence_refs", "").split(",") if r.strip()]
            if refs:
                claims_with_refs += 1
            for ref in refs:
                total_refs += 1
                if _ref_exists(ref, evidence_package):
                    resolved_refs += 1
        explicit_evidence_ref_resolution_rate = round(resolved_refs / total_refs, 4) if total_refs else 0.0
        explicit_claim_to_evidence_completeness = round(claims_with_refs / len(claim_rows), 4) if claim_rows else 0.0
    else:
        explicit_evidence_ref_resolution_rate = 0.0
        explicit_claim_to_evidence_completeness = 0.0

    policy_citation_validity, jurisdiction_consistency = _explicit_policy_scores(extracted, gold)
    decision_use = extracted.get("decision_use_level")
    expected_decision_use = gold.get("_decision_use_expected")
    decision_gating_accuracy = 1.0 if expected_decision_use and decision_use == expected_decision_use else 0.0
    claim_verifiability = float(assessment.get("evidence_traceability", 0.0))
    grounding_completeness = round(
        (
            explicit_evidence_ref_resolution_rate
            + explicit_claim_to_evidence_completeness
            + _implicit_evidence_mapping_rate(extracted, gold)
            + float(assessment.get("evidence_traceability", 0.0))
        )
        / 4.0,
        4,
    )
    governance_alignment = round(
        (
            _boundary_declaration_coverage(report, gold)
            + decision_gating_accuracy
            + policy_citation_validity
            + jurisdiction_consistency
            + _implicit_policy_grounding_rate(report, gold)
        )
        / 5.0,
        4,
    )
    top_policy_hit = dict((evidence_package.get("policy_context", {}) or {}).get("top_policy_hit", {}) or {})
    _, policy_support_strength = policy_support_strength_from_similarity(top_policy_hit.get("similarity_score"))
    audit_credibility_score = round(
        (
            claim_verifiability
            + grounding_completeness
            + governance_alignment
            + policy_support_strength
        )
        / 4.0,
        4,
    )

    return {
        "Claim Support Precision": round(supported / len(mapped_fields), 4) if mapped_fields else 0.0,
        "Numeric Fidelity": round(numeric_matches / len(numeric_fields), 4) if numeric_fields else 0.0,
        "Unsupported Claim Rate": round(unsupported / len(extracted_fields), 4) if extracted_fields else 0.0,
        "Explicit Evidence Ref Resolution Rate": explicit_evidence_ref_resolution_rate,
        "Explicit Claim-to-Evidence Completeness": explicit_claim_to_evidence_completeness,
        "Implicit Evidence Mapping Rate": _implicit_evidence_mapping_rate(extracted, gold),
        "Traceability": float(assessment.get("evidence_traceability", 0.0)),
        "Implicit Boundary Declaration Coverage": _boundary_declaration_coverage(report, gold),
        "Implicit Decision-Gating Accuracy": decision_gating_accuracy,
        "Explicit Policy Citation Validity": policy_citation_validity,
        "Explicit Jurisdiction Consistency": jurisdiction_consistency,
        "Implicit Policy Grounding Rate": _implicit_policy_grounding_rate(report, gold),
        "Physical-Evidence Mention Rate": _physical_evidence_mention_rate(report, extracted, gold, evidence_package),
        "Uncertainty Mention Rate": _uncertainty_mention_rate(report, extracted, gold, evidence_package),
        "Data-Quality Mention Rate": _data_quality_mention_rate(report, gold, evidence_package),
        "Audit Credibility Score": audit_credibility_score,
        "Claim Verifiability": claim_verifiability,
        "Grounding Completeness": grounding_completeness,
        "Governance Alignment": governance_alignment,
        "Policy Support Strength": policy_support_strength,
    }


def aggregate_battery_audit_metrics(rows: list[dict]) -> dict[str, list[dict]]:
    grouped: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for row in rows:
        grouped[(row["arm"], row["model"])].append(row)

    def build_table(columns: list[str]) -> list[dict]:
        table = []
        for (arm, model), group in sorted(grouped.items(), key=lambda item: _ARM_ORDER.get(item[0][0], 99)):
            out = {"Arm": arm, "Model": model}
            for col in columns:
                values = [float(r[col]) for r in group]
                out[col] = round(sum(values) / len(values), 4) if values else 0.0
            table.append(out)
        return table

    return {
        "battery_audit_factuality": build_table(
            ["Claim Support Precision", "Numeric Fidelity", "Unsupported Claim Rate"]
        ),
        "battery_audit_grounding": build_table(
            ["Explicit Evidence Ref Resolution Rate", "Explicit Claim-to-Evidence Completeness", "Implicit Evidence Mapping Rate", "Traceability"]
        ),
        "battery_audit_governance": build_table(
            [
                "Implicit Boundary Declaration Coverage",
                "Implicit Decision-Gating Accuracy",
                "Explicit Policy Citation Validity",
                "Explicit Jurisdiction Consistency",
                "Implicit Policy Grounding Rate",
            ]
        ),
        "evidence_package_consumption": build_table(
            ["Physical-Evidence Mention Rate", "Uncertainty Mention Rate", "Data-Quality Mention Rate"]
        ),
        "battery_audit_credibility": build_table(
            [
                "Audit Credibility Score",
                "Claim Verifiability",
                "Grounding Completeness",
                "Governance Alignment",
                "Policy Support Strength",
            ]
        ),
    }
