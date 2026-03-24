from __future__ import annotations

import json
from pathlib import Path


def review_evidence_file(path: str | Path) -> dict[str, object]:
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return {
        "vehicle_id": payload["vehicle_id"],
        "status": payload["status"],
        "error_metrics": payload["evaluation_metrics"]["error_metrics"],
        "repeatability_proxy": payload["evaluation_metrics"]["repeatability_proxy"],
        "calibration_proxy": payload["evaluation_metrics"]["calibration_proxy"],
        "reliability_proxy": payload["evaluation_metrics"]["reliability_proxy"],
        "applicability_boundary": payload["applicability_boundary"],
        "audit_comparison": payload.get("agent_chain", {}).get("audit_agent", {}).get("comparison"),
        "constrained_assessment": payload.get("agent_chain", {}).get("audit_agent", {}).get("constrained_assessment"),
    }
