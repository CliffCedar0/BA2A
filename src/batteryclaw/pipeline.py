from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path

from .evidence import finalize_artifact_hashes
from .runtime import AgentRuntimeRequest, run_agent_runtime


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
    retrieval_index: object | None = None
    policy_corpus: object | None = None
    jurisdiction: str = "Australia"
    retrieval_enabled: bool = True
    policy_enabled: bool = True
    audit_mode: str = "path_b_full"
    policy_routing_mode: str = "jurisdiction_routed"
    path_a_input_mode: str = "saber_evidence"
    export_timestamp: str | None = None


@dataclass(frozen=True)
class AuditResult:
    status: str
    evidence_path: Path
    report_path: Path
    evidence: dict[str, object]
    path_a_report_path: Path | None = None
    path_b_report_path: Path | None = None
    audit_manifest_path: Path | None = None
    audit_manifest_row: dict[str, object] | None = None


def run_audit_pipeline(request: AuditRequest) -> AuditResult:
    request.output_dir.mkdir(parents=True, exist_ok=True)
    runtime_result = run_agent_runtime(
        AgentRuntimeRequest(
            dataset_root=request.dataset_root,
            vehicle_file=request.vehicle_file,
            task_type=request.task_type,
            report_mode=request.report_mode,
            model_checkpoint=request.model_checkpoint,
            ocv_table_path=request.ocv_table_path,
            language=request.language,
            output_dir=request.output_dir,
            ground_truth_soh=request.ground_truth_soh,
            strict=request.strict,
            retrieval_index=request.retrieval_index,
            policy_corpus=request.policy_corpus,
            jurisdiction=request.jurisdiction,
            retrieval_enabled=request.retrieval_enabled,
            policy_enabled=request.policy_enabled,
            audit_mode=request.audit_mode,
            policy_routing_mode=request.policy_routing_mode,
            path_a_input_mode=request.path_a_input_mode,
            export_timestamp=request.export_timestamp,
        )
    )
    return _write_artifacts(
        request=request,
        vehicle_id=runtime_result.vehicle_id,
        evidence=runtime_result.evidence,
        report_text=runtime_result.path_b_report_text,
        path_a_report_path=runtime_result.path_a_report_path,
        path_b_report_path=runtime_result.path_b_report_path,
        audit_manifest_path=runtime_result.audit_manifest_path,
        audit_manifest_row=runtime_result.audit_manifest_row,
    )


def _write_artifacts(
    request: AuditRequest,
    vehicle_id: str,
    evidence: dict[str, object],
    report_text: str,
    *,
    path_a_report_path: Path | None,
    path_b_report_path: Path | None,
    audit_manifest_path: Path | None,
    audit_manifest_row: dict[str, object] | None,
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
        path_a_report_path=path_a_report_path,
        path_b_report_path=path_b_report_path,
        audit_manifest_path=audit_manifest_path,
        audit_manifest_row=audit_manifest_row,
    )
