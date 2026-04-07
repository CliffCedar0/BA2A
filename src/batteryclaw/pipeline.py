from __future__ import annotations

from dataclasses import dataclass
import csv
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
    credibility_profile_path: Path | None = None
    domain_shift_factor: float = 1.0
    mmd_distance: float = 0.0
    coral_applied: bool = False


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
            credibility_profile_path=request.credibility_profile_path,
            domain_shift_factor=request.domain_shift_factor,
            mmd_distance=request.mmd_distance,
            coral_applied=request.coral_applied,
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
    _write_credibility_outputs(request.output_dir, vehicle_id, evidence)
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


def _write_credibility_outputs(output_dir: Path, vehicle_id: str, evidence: dict[str, object]) -> None:
    audit_admissibility = (
        dict(
            (
                dict(evidence.get("agent_chain", {}) or {})
                .get("audit_agent", {})
                .get("effective_evidence_package", {})
                .get("audit_admissibility", {})
            )
            or {}
        )
        or dict(
            (
                dict(evidence.get("agent_chain", {}) or {})
                .get("audit_agent", {})
                .get("audit_admissibility", {})
            )
            or {}
        )
    )
    process = (
        dict(
            (
                dict(evidence.get("agent_chain", {}) or {})
                .get("audit_agent", {})
                .get("effective_evidence_package", {})
                .get("process_credibility", {})
            )
            or {}
        )
        or dict(
            (
                dict(evidence.get("agent_chain", {}) or {})
                .get("computation_agent", {})
                .get("evidence_package", {})
                .get("process_credibility", {})
            )
            or {}
        )
    )
    if not process:
        return
    summary = dict(process.get("summary", {}) or {})
    triage = dict(process.get("triage", {}) or {})
    perception = dict(process.get("perception", {}) or {})
    computation = dict(process.get("computation", {}) or {})
    audit = dict(process.get("audit", {}) or {})

    summary_dir = output_dir / "summary"
    summary_dir.mkdir(parents=True, exist_ok=True)
    admissibility_row = {
        "vehicle_id": vehicle_id,
        "audit_admissibility_status": audit_admissibility.get("status"),
        "audit_admissibility_reasons": "; ".join(str(reason) for reason in list(audit_admissibility.get("reasons", []) or [])),
        "gating_status": summary.get("gating_status"),
        "triage_score": triage.get("score"),
        "triage_level": triage.get("level"),
    }
    _write_csv(
        summary_dir / "source_audit_admissibility_summary.csv",
        [admissibility_row],
        list(admissibility_row.keys()),
    )

    conditional_row = {
        "vehicle_id": vehicle_id,
        "evaluable": summary.get("evaluable"),
        "overall_score": summary.get("overall_score"),
        "overall_level": summary.get("overall_level"),
        "gating_status": summary.get("gating_status"),
        "bottleneck_stage": summary.get("bottleneck_stage"),
        "perception_score": perception.get("score"),
        "computation_score": computation.get("score"),
        "audit_score": audit.get("score"),
    }
    _write_csv(
        summary_dir / "source_conditional_process_credibility_summary.csv",
        [conditional_row],
        list(conditional_row.keys()),
    )

    credibility_score = float(conditional_row["overall_score"] or 0.0) if summary.get("evaluable") else 0.0
    threshold_rows = [
        {"threshold": threshold, "coverage": 1 if credibility_score >= threshold else 0}
        for threshold in (0.70, 0.80, 0.90)
    ]
    _write_csv(
        summary_dir / "credibility_thresholds.csv",
        threshold_rows,
        ["threshold", "coverage"],
    )


def _write_csv(path: Path, rows: list[dict[str, object]], fieldnames: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
