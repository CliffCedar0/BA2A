from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path

from .agent_chain import run_agent_chain
from .evidence import finalize_artifact_hashes


@dataclass(frozen=True)
class AuditRequest:
    dataset_root: Path
    vehicle_file: Path
    task_type: str
    report_mode: str
    model_checkpoint: Path | None
    ocv_table_path: Path | None
    language: str
    output_dir: Path
    ground_truth_soh: float | None = None
    strict: bool = True


@dataclass(frozen=True)
class AuditResult:
    status: str
    evidence_path: Path
    report_path: Path
    evidence: dict[str, object]


def run_audit_pipeline(request: AuditRequest) -> AuditResult:
    request.output_dir.mkdir(parents=True, exist_ok=True)
    chain = run_agent_chain(request)
    evidence = chain.computation.evidence
    evidence["agent_chain"]["audit_agent"] = {
        "unconstrained_assessment": chain.audit.unconstrained_assessment,
        "constrained_assessment": chain.audit.constrained_assessment,
        "comparison": chain.audit.comparison,
    }
    return _write_artifacts(
        request=request,
        vehicle_id=chain.perception.vehicle_id,
        evidence=evidence,
        report_text=chain.audit.constrained_report,
    )


def _write_artifacts(
    request: AuditRequest,
    vehicle_id: str,
    evidence: dict[str, object],
    report_text: str,
) -> AuditResult:
    evidence = finalize_artifact_hashes(evidence, report_text)
    evidence_path = request.output_dir / f"{vehicle_id}.evidence.json"
    report_path = request.output_dir / f"{vehicle_id}.audit.md"
    evidence_path.write_text(json.dumps(evidence, indent=2, sort_keys=True), encoding="utf-8")
    report_path.write_text(report_text, encoding="utf-8")
    return AuditResult(
        status=str(evidence["status"]),
        evidence_path=evidence_path,
        report_path=report_path,
        evidence=evidence,
    )
