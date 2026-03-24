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

    return {
        "vehicle_file": str(source.resolve()),
        "required_columns": REQUIRED_COLUMNS,
        "row_count": int(len(frame)),
        "charging_row_count": int((frame["totalcurrent"] > 1.0).sum()),
        "candidate_segment_count": len(candidate_segments),
        "quality_flags": consistency_flags + failure_flags,
        "recommended_next_step": "run_liu_soh_evaluation" if candidate_segments else "collect_better_charging_evidence",
    }
