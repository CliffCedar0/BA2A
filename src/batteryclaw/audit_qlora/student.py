from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from typing import Any

from .contracts import validate_contract


class LeakageViolation(ValueError):
    """Raised when target/gold/oracle information is found in student-visible data."""


FORBIDDEN_STUDENT_FIELDS = frozenset(
    {
        "after",
        "audit_risk_level",
        "audit_summary",
        "before",
        "changed_fields",
        "changed_paths",
        "claim_mapping",
        "completion",
        "direction",
        "eval_gold",
        "expected_relation",
        "gold",
        "hard_negative_claim",
        "locked_oracle",
        "missing_evidence",
        "numeric_tolerances",
        "operator",
        "operator_version",
        "oracle",
        "risk_level",
        "severity",
        "sidecar",
        "soh_proxy",
        "status",
        "support_status",
        "target_completion",
        "target_hash",
    }
)

DEFAULT_FORBIDDEN_SIGNATURES = {
    field: field for field in sorted(FORBIDDEN_STUDENT_FIELDS)
}

_SCALAR_TYPES = (str, int, float, bool, type(None))
_RETRIEVAL_POLICY_SNIPPETS = (
    "Use only visible observations, visible claim text, raw presence bits, and public case metadata.",
    "Ignore unavailable hidden annotations and non-train records.",
)


@dataclass(frozen=True)
class RetrievalDocument:
    record_id: str
    parent_id: str
    variant_id: str
    split: str
    public_case_metadata: dict[str, Any]
    visible_raw_observations: list[dict[str, Any]]
    visible_claim_text: list[str]
    raw_presence_bitmap: dict[str, Any]
    policy_snippets: list[str]
    provenance: dict[str, list[str]]


RETRIEVAL_DOCUMENT_FIELDS = frozenset(RetrievalDocument.__dataclass_fields__)


def build_student_input(evidence: dict[str, Any]) -> dict[str, Any]:
    """Build the closed student input contract from an explicit positive allowlist."""

    _assert_no_forbidden_student_fields(evidence)
    case_id = _case_id(evidence)
    raw_features = _mapping_or_empty(evidence.get("raw_features"))
    mechanism_outputs = _mapping_or_empty(evidence.get("mechanism_model_outputs"))
    visible_evidence = _visible_evidence(raw_features, mechanism_outputs)

    student = {
        "schema_version": "student-input/v1",
        "case_id": case_id,
        "case_metadata": _case_metadata(evidence),
        "visible_evidence": visible_evidence,
        "visible_claims": _visible_claims(evidence.get("visible_claims")),
        "derived_flags": _derived_flags(evidence.get("quality_flags"), visible_evidence),
        "raw_presence_bitmap": _presence_bitmap(visible_evidence),
        "audit_instruction": (
            "Assess the battery case using only the supplied visible evidence, "
            "visible claim text, public metadata, and raw presence bitmap."
        ),
    }
    validate_contract("student_input", student)
    assert_no_leakage([student])
    return student


def build_retrieval_corpus(student_inputs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Project Train split student inputs into family-filterable retrieval documents."""

    corpus: list[dict[str, Any]] = []
    for student in student_inputs:
        validate_contract("student_input", student)
        metadata = student["case_metadata"]
        if metadata["split"] != "train":
            continue

        document = RetrievalDocument(
            record_id=student["case_id"],
            parent_id=metadata["parent_id"],
            variant_id=metadata["variant_id"],
            split=metadata["split"],
            public_case_metadata={
                "vehicle_id": metadata["vehicle_id"],
                "variant_id": metadata["variant_id"],
            },
            visible_raw_observations=[
                {
                    "evidence_id": item["evidence_id"],
                    "field_path": item["field_path"],
                    "label": item["label"],
                    "value": item["value"],
                    "unit": item["unit"],
                }
                for item in student["visible_evidence"]
            ],
            visible_claim_text=[claim["text"] for claim in student["visible_claims"]],
            raw_presence_bitmap=dict(student["raw_presence_bitmap"]),
            policy_snippets=list(_RETRIEVAL_POLICY_SNIPPETS),
            provenance=_retrieval_provenance(),
        )
        projected = asdict(document)
        _assert_closed_retrieval_document(projected)
        corpus.append(projected)

    assert_no_leakage([corpus])
    return corpus


def retrieve_family_excluded(
    corpus: list[dict[str, Any]],
    *,
    query_parent_id: str,
    sibling_record_ids: set[str],
    top_k: int,
) -> list[dict[str, Any]]:
    """Return retrieval documents excluding the query parent and its sibling variants."""

    if top_k <= 0:
        return []
    hits: list[dict[str, Any]] = []
    for document in corpus:
        if document["parent_id"] == query_parent_id:
            continue
        if document["record_id"] in sibling_record_ids:
            continue
        hits.append(document)
        if len(hits) >= top_k:
            break
    return hits


def assert_no_leakage(
    payloads: list[Any],
    *,
    forbidden_signatures: dict[str, str] | None = None,
) -> None:
    """Scan serialized payloads for forbidden field keys and exact target signatures."""

    signatures = forbidden_signatures or DEFAULT_FORBIDDEN_SIGNATURES
    for payload_index, payload in enumerate(payloads):
        _scan_keys(payload, payload_index=payload_index, path="$", signatures=signatures)
        serialized = json.dumps(
            payload,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        for name, signature in signatures.items():
            if not signature:
                continue
            if signature in serialized:
                raise LeakageViolation(
                    f"leakage detected for {name} in payload[{payload_index}]"
                )


def _case_id(evidence: dict[str, Any]) -> str:
    case_id = evidence.get("record_id") or evidence.get("case_id")
    if case_id:
        return str(case_id)
    return f"{evidence['parent_id']}:{evidence.get('variant_id', 'clean')}"


def _case_metadata(evidence: dict[str, Any]) -> dict[str, str]:
    metadata = _mapping_or_empty(evidence.get("input_segment_metadata"))
    vehicle_id = metadata.get("vehicle_id") or evidence.get("vehicle_id") or "unknown_vehicle"
    return {
        "parent_id": str(evidence["parent_id"]),
        "variant_id": str(evidence.get("variant_id", "clean")),
        "vehicle_id": str(vehicle_id),
        "split": str(evidence["split"]),
    }


def _visible_evidence(
    raw_features: dict[str, Any],
    mechanism_outputs: dict[str, Any],
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for group_name, prefix, values in (
        ("raw_features", "raw", raw_features),
        ("mechanism_model_outputs", "mechanism", mechanism_outputs),
    ):
        for key in sorted(values):
            value = values[key]
            if not isinstance(value, _SCALAR_TYPES):
                continue
            rows.append(
                {
                    "evidence_id": f"{prefix}.{key}",
                    "field_path": f"/{group_name}/{_escape_json_pointer(str(key))}",
                    "label": str(key),
                    "value": value,
                    "unit": _unit_for(str(key)),
                }
            )
    return rows


def _visible_claims(value: Any) -> list[dict[str, str]]:
    if not isinstance(value, list):
        return []

    claims: list[dict[str, str]] = []
    for index, item in enumerate(value):
        if isinstance(item, dict):
            claim_id = item.get("claim_id") or f"claim-{index + 1:03d}"
            text = item.get("text")
            if text is None:
                text = item.get("claim") or item.get("statement")
        else:
            claim_id = f"claim-{index + 1:03d}"
            text = item
        if text is None:
            continue
        claims.append({"claim_id": str(claim_id), "text": str(text)})
    return claims


def _derived_flags(value: Any, visible_evidence: list[dict[str, Any]]) -> list[dict[str, Any]]:
    flags = [
        {
            "flag_id": "visible_field_count",
            "name": "visible_field_count",
            "value": len(visible_evidence),
            "provenance": ["/raw_features", "/mechanism_model_outputs"],
        }
    ]
    if not isinstance(value, list):
        flags.append(
            {
                "flag_id": "quality_flags_count",
                "name": "quality_flags_count",
                "value": 0,
                "provenance": ["/quality_flags"],
            }
        )
        return flags

    flags.append(
        {
            "flag_id": "quality_flags_count",
            "name": "quality_flags_count",
            "value": len(value),
            "provenance": ["/quality_flags"],
        }
    )
    for index, flag in enumerate(value):
        flags.append(
            {
                "flag_id": f"quality.{index:03d}.{_slug(str(flag))}",
                "name": str(flag),
                "value": True,
                "provenance": [f"/quality_flags/{index}"],
            }
        )
    return flags


def _presence_bitmap(visible_evidence: list[dict[str, Any]]) -> dict[str, dict[str, bool]]:
    return {
        item["field_path"]: {
            "present": True,
            "is_null": item["value"] is None,
        }
        for item in visible_evidence
    }


def _mapping_or_empty(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    return {}


def _unit_for(key: str) -> str | None:
    if key.endswith("_ah_proxy") or "capacity_ah" in key:
        return "Ah"
    if key.endswith("_soh") or key.endswith("_proxy") or "resistance" in key:
        return "ratio"
    if key.endswith("_v") or "voltage" in key:
        return "V"
    if key.endswith("_mv"):
        return "mV"
    if key.endswith("_c") or "temp" in key:
        return "C"
    if "mileage" in key or key.endswith("_km"):
        return "km"
    if key.endswith("_rate"):
        return "ratio/cycle"
    return None


def _retrieval_provenance() -> dict[str, list[str]]:
    return {
        "record_id": ["/case_id"],
        "parent_id": ["/case_metadata/parent_id"],
        "variant_id": ["/case_metadata/variant_id"],
        "split": ["/case_metadata/split"],
        "public_case_metadata": ["/case_metadata"],
        "visible_raw_observations": ["/visible_evidence"],
        "visible_claim_text": ["/visible_claims"],
        "raw_presence_bitmap": ["/raw_presence_bitmap"],
        "policy_snippets": ["/audit_instruction"],
    }


def _assert_closed_retrieval_document(document: dict[str, Any]) -> None:
    fields = set(document)
    if fields != RETRIEVAL_DOCUMENT_FIELDS:
        unexpected = sorted(fields - RETRIEVAL_DOCUMENT_FIELDS)
        missing = sorted(RETRIEVAL_DOCUMENT_FIELDS - fields)
        raise ValueError(
            f"retrieval document field mismatch: unexpected={unexpected}, missing={missing}"
        )
    provenance = document["provenance"]
    if set(provenance) != fields - {"provenance"}:
        raise ValueError("retrieval document provenance must cover every public field")
    for field, pointers in provenance.items():
        if not pointers or not all(isinstance(pointer, str) and pointer.startswith("/") for pointer in pointers):
            raise ValueError(f"retrieval provenance for {field} must use JSON pointers")


def _assert_no_forbidden_student_fields(value: Any, *, path: str = "$") -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            key_text = str(key)
            if key_text in FORBIDDEN_STUDENT_FIELDS:
                raise ValueError(f"forbidden student field at {path}.{key_text}")
            _assert_no_forbidden_student_fields(child, path=f"{path}.{key_text}")
        return
    if isinstance(value, list):
        for index, child in enumerate(value):
            _assert_no_forbidden_student_fields(child, path=f"{path}[{index}]")


def _scan_keys(
    value: Any,
    *,
    payload_index: int,
    path: str,
    signatures: dict[str, str],
) -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            key_text = str(key)
            if key_text in signatures:
                raise LeakageViolation(
                    f"leakage detected for {key_text} in payload[{payload_index}] at {path}"
                )
            _scan_keys(
                child,
                payload_index=payload_index,
                path=f"{path}.{key_text}",
                signatures=signatures,
            )
        return
    if isinstance(value, list):
        for index, child in enumerate(value):
            _scan_keys(
                child,
                payload_index=payload_index,
                path=f"{path}[{index}]",
                signatures=signatures,
            )


def _escape_json_pointer(value: str) -> str:
    return value.replace("~", "~0").replace("/", "~1")


def _slug(value: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", value.strip().lower()).strip("-")
    return slug or "flag"
