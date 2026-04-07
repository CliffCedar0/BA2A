from __future__ import annotations

from dataclasses import dataclass

from .audit_agent import AuditAgentOutput, run_audit_agent_runtime
from .computation_agent import ComputationAgentOutput, run_computation_agent
from .credibility_profile import load_credibility_profile
from .perception_agent import PerceptionAgentOutput, run_perception_agent
from .triage import triage_vehicle_file


@dataclass(frozen=True)
class TriageResult:
    decision_status: str
    passed: bool
    restricted: bool
    blocked: bool
    details: dict[str, object]


@dataclass(frozen=True)
class AgentChainResult:
    status: str
    triage: TriageResult
    perception: PerceptionAgentOutput
    computation: ComputationAgentOutput
    audit: AuditAgentOutput


def run_agent_chain(request) -> AgentChainResult:
    credibility_profile = load_credibility_profile(getattr(request, "credibility_profile_path", None))
    triage = _run_triage_gate(request.vehicle_file)
    strict = getattr(request, "strict", True)
    perception = run_perception_agent(
        vehicle_file=request.vehicle_file,
        model_checkpoint=request.model_checkpoint,
        ocv_table_path=request.ocv_table_path,
        strict=strict,
    )
    ground_truth = getattr(request, "ground_truth_soh", None)
    computation = run_computation_agent(
        perception,
        ground_truth_soh=ground_truth,
        domain_shift_factor=getattr(request, "domain_shift_factor", 1.0),
        mmd_distance=getattr(request, "mmd_distance", 0.0),
        coral_applied=getattr(request, "coral_applied", False),
    )
    computation.evidence["agent_chain"]["triage_gate"] = {
        "decision_status": triage.decision_status,
        "passed": triage.passed,
        "restricted": triage.restricted,
        "blocked": triage.blocked,
        "details": triage.details,
    }
    computation.evidence["agent_chain"]["computation_agent"]["evidence_package"] = computation.evidence_package
    audit = run_audit_agent_runtime(
        computation.evidence_package,
        vehicle_id=perception.vehicle_id,
        status=perception.status,
        retrieval_index=getattr(request, "retrieval_index", None),
        policy_corpus=getattr(request, "policy_corpus", None),
        jurisdiction=getattr(request, "jurisdiction", "Australia"),
        retrieval_enabled=getattr(request, "retrieval_enabled", True),
        policy_enabled=getattr(request, "policy_enabled", True),
        audit_mode=getattr(request, "audit_mode", "path_b_full"),
        policy_routing_mode=getattr(request, "policy_routing_mode", "jurisdiction_routed"),
        path_a_input_mode=getattr(request, "path_a_input_mode", "saber_evidence"),
        triage_decision=triage.decision_status,
        triage_details=triage.details,
        credibility_profile=credibility_profile,
    )
    return AgentChainResult(
        status=perception.status,
        triage=triage,
        perception=perception,
        computation=computation,
        audit=audit,
    )


def _run_triage_gate(vehicle_file) -> TriageResult:
    details = triage_vehicle_file(vehicle_file)
    decision_status = str(details.get("triage_decision", "block"))
    return TriageResult(
        decision_status=decision_status,
        passed=decision_status == "pass",
        restricted=decision_status == "restricted",
        blocked=decision_status == "block",
        details=details,
    )
