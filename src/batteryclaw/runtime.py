from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
import json
from pathlib import Path
import time

from .agent_chain import AgentChainResult, run_agent_chain


@dataclass(frozen=True)
class AgentRuntimeRequest:
    dataset_root: Path
    vehicle_file: Path
    task_type: str
    report_mode: str
    model_checkpoint: Path | None
    ocv_table_path: Path | None
    language: str
    output_dir: Path | None = None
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
class AgentRuntimeResult:
    status: str
    vehicle_id: str
    triage: object
    perception: object
    computation: object
    audit: object
    evidence: dict[str, object]
    evidence_package: dict[str, object]
    path_a_report_text: str
    path_b_report_text: str
    path_a_report_path: Path | None = None
    path_b_report_path: Path | None = None
    audit_manifest_path: Path | None = None
    audit_manifest_row: dict[str, object] | None = None


def run_agent_runtime(request: AgentRuntimeRequest) -> AgentRuntimeResult:
    chain = run_agent_chain(request)
    evidence = _prepare_runtime_evidence(chain)
    path_a_report_path = None
    path_b_report_path = None
    audit_manifest_path = None
    audit_manifest_row = None
    if request.output_dir is not None:
        request.output_dir.mkdir(parents=True, exist_ok=True)
        path_a_report_path, path_b_report_path, audit_manifest_path, audit_manifest_row = export_audit_reports(
            request.output_dir,
            vehicle_id=chain.perception.vehicle_id,
            audit=chain.audit,
            timestamp=request.export_timestamp,
        )
        evidence["agent_chain"]["audit_agent"]["path_a_report_path"] = (
            str(path_a_report_path) if path_a_report_path is not None else None
        )
        evidence["agent_chain"]["audit_agent"]["path_b_report_path"] = (
            str(path_b_report_path) if path_b_report_path is not None else None
        )
        evidence["agent_chain"]["audit_agent"]["audit_manifest_row"] = audit_manifest_row
    return AgentRuntimeResult(
        status=chain.status,
        vehicle_id=chain.perception.vehicle_id,
        triage=chain.triage,
        perception=chain.perception,
        computation=chain.computation,
        audit=chain.audit,
        evidence=evidence,
        evidence_package=chain.audit.effective_evidence_package or chain.computation.evidence_package,
        path_a_report_text=chain.audit.unconstrained_report,
        path_b_report_text=chain.audit.constrained_report,
        path_a_report_path=path_a_report_path,
        path_b_report_path=path_b_report_path,
        audit_manifest_path=audit_manifest_path,
        audit_manifest_row=audit_manifest_row,
    )


def _prepare_runtime_evidence(chain: AgentChainResult) -> dict[str, object]:
    effective_evidence = chain.audit.effective_evidence_package or chain.computation.evidence_package
    evidence = deepcopy(chain.computation.evidence)
    evidence["agent_chain"]["triage_gate"] = {
        "decision_status": chain.triage.decision_status,
        "passed": chain.triage.passed,
        "restricted": chain.triage.restricted,
        "blocked": chain.triage.blocked,
        "details": chain.triage.details,
        "process_credibility": dict(
            ((chain.audit.effective_evidence_package or {}).get("process_credibility", {}) or {}).get("triage", {})
            or {}
        ),
    }
    evidence["agent_chain"]["perception_agent"] = {
        **dict(evidence["agent_chain"].get("perception_agent", {}) or {}),
        "process_credibility": dict(
            ((chain.audit.effective_evidence_package or {}).get("process_credibility", {}) or {}).get("perception", {})
            or {}
        ),
    }
    evidence["agent_chain"]["computation_agent"] = {
        "evidence_package": effective_evidence,
        "process_credibility": dict(
            ((chain.audit.effective_evidence_package or {}).get("process_credibility", {}) or {}).get("computation", {})
            or {}
        ),
    }
    evidence["agent_chain"]["audit_agent"] = {
        "effective_evidence_package": effective_evidence,
        "unconstrained_assessment": chain.audit.unconstrained_assessment,
        "constrained_assessment": chain.audit.constrained_assessment,
        "comparison": chain.audit.comparison,
        "audit_mode": chain.audit.audit_mode,
        "path_a_input_mode": chain.audit.path_a_input_mode,
        "policy_routing_mode": chain.audit.policy_routing_mode,
        "audit_admissibility": dict(
            ((chain.audit.effective_evidence_package or {}).get("audit_admissibility", {}) or {})
        ),
        "process_credibility": chain.audit.process_credibility,
    }
    return evidence


def export_audit_reports(
    output_dir: Path,
    *,
    vehicle_id: str,
    audit,
    timestamp: str | None = None,
) -> tuple[Path | None, Path | None, Path | None, dict[str, object] | None]:
    export_root = output_dir / "audit_reports"
    path_a_dir = export_root / "path_a"
    path_b_dir = export_root / "path_b"
    path_a_dir.mkdir(parents=True, exist_ok=True)
    path_b_dir.mkdir(parents=True, exist_ok=True)
    ts_token = timestamp or time.strftime("%Y%m%dT%H%M%S")

    path_a_path = path_a_dir / f"{vehicle_id}_sample0_PathA_{ts_token}.md"
    path_b_path = path_b_dir / f"{vehicle_id}_sample0_PathB_{ts_token}.md"
    path_a_path.write_text(audit.unconstrained_report or "", encoding="utf-8")
    path_b_path.write_text(audit.constrained_report or "", encoding="utf-8")

    manifest_row = {
        "vehicle_id": vehicle_id,
        "sample_index": 0,
        "path_a_file": str(path_a_path),
        "path_b_file": str(path_b_path),
        "audit_mode": audit.audit_mode,
        "path_a_input_mode": audit.path_a_input_mode,
        "policy_mode": audit.policy_routing_mode,
        "status": audit.status,
    }
    manifest_path = export_root / "audit_manifest.json"
    manifest_path.write_text(json.dumps([manifest_row], indent=2, ensure_ascii=False), encoding="utf-8")
    return path_a_path, path_b_path, manifest_path, manifest_row
