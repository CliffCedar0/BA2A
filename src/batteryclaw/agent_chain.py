from __future__ import annotations

from dataclasses import dataclass

from .audit_agent import AuditAgentOutput, run_audit_agent_legacy
from .computation_agent import ComputationAgentOutput, run_computation_agent
from .perception_agent import PerceptionAgentOutput, run_perception_agent
from .reporting import render_markdown_report
from .triage import triage_vehicle_file


@dataclass(frozen=True)
class TriageResult:
    passed: bool
    details: dict[str, object]


@dataclass(frozen=True)
class AgentChainResult:
    status: str
    triage: TriageResult
    perception: PerceptionAgentOutput
    computation: ComputationAgentOutput
    audit: AuditAgentOutput


def run_agent_chain(request) -> AgentChainResult:
    triage = _run_triage_gate(request.vehicle_file)
    strict = getattr(request, "strict", True)
    perception = run_perception_agent(
        vehicle_file=request.vehicle_file,
        model_checkpoint=request.model_checkpoint,
        ocv_table_path=request.ocv_table_path,
        strict=strict,
    )
    ground_truth = getattr(request, "ground_truth_soh", None)
    computation = run_computation_agent(perception, ground_truth_soh=ground_truth)
    constrained_report = render_markdown_report(computation.evidence)
    audit = run_audit_agent_legacy(computation, constrained_report)
    return AgentChainResult(
        status=perception.status,
        triage=triage,
        perception=perception,
        computation=computation,
        audit=audit,
    )


def _run_triage_gate(vehicle_file) -> TriageResult:
    details = triage_vehicle_file(vehicle_file)
    passed = details["candidate_segment_count"] > 0 and not details["quality_flags"]
    return TriageResult(passed=bool(passed), details=details)
