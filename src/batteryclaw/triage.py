from __future__ import annotations

from pathlib import Path

from .ingest import REQUIRED_COLUMNS, load_liu_csv, validate_sequence_consistency
from .segments import diagnose_segment_failure, find_candidate_segments


def triage_vehicle_file(path: str | Path) -> dict[str, object]:
    source = Path(path)
    frame = load_liu_csv(source)
    consistency_flags = validate_sequence_consistency(frame)
    candidate_segments = find_candidate_segments(frame)
    failure_flags = [] if candidate_segments else diagnose_segment_failure(frame)
    quality_flags = consistency_flags + failure_flags
    decision_status = _derive_triage_decision(
        candidate_segment_count=len(candidate_segments),
        quality_flags=quality_flags,
    )

    return {
        "vehicle_file": str(source.resolve()),
        "required_columns": REQUIRED_COLUMNS,
        "row_count": int(len(frame)),
        "charging_row_count": int((frame["totalcurrent"] > 1.0).sum()),
        "candidate_segment_count": len(candidate_segments),
        "consistency_flags": consistency_flags,
        "failure_flags": failure_flags,
        "quality_flags": quality_flags,
        "triage_decision": decision_status,
        "recommended_next_step": _recommended_next_step(decision_status),
    }


def _derive_triage_decision(*, candidate_segment_count: int, quality_flags: list[str]) -> str:
    if candidate_segment_count <= 0:
        return "block"
    if quality_flags:
        return "restricted"
    return "pass"


def _recommended_next_step(decision_status: str) -> str:
    if decision_status == "pass":
        return "run_liu_soh_evaluation"
    if decision_status == "restricted":
        return "run_guarded_audit_with_restrictions"
    return "collect_better_charging_evidence"
