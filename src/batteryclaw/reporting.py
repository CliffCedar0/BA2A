from __future__ import annotations


def render_markdown_report(evidence: dict[str, object]) -> str:
    if evidence["status"] != "ok":
        reasons = "\n".join(f"- {reason}" for reason in evidence["insufficiency_reasons"])
        return (
            "# Retired Battery Audit Decision Card\n\n"
            "## Status\n\n"
            "insufficient evidence\n\n"
            "## Agent Chain\n\n"
            "- Perception Agent: insufficient evidence\n"
            "- Computation Agent: schema package downgraded\n"
            "- Audit Agent: constrained refusal with meta-cognitive declaration\n\n"
            "## Reasons\n\n"
            f"{reasons}\n\n"
            "## Applicability Boundary\n\n"
            + "\n".join(f"- {note}" for note in evidence["applicability_boundary"]["notes"])
            + "\n"
        )

    claim_lines = "\n".join(
        f"- `{claim['claim_id']}`: {claim['text']}" for claim in evidence["claim_trace"]
    )
    quality_lines = "\n".join(f"- {flag}" for flag in evidence["quality_flags"]) or "- none"
    boundary_lines = "\n".join(
        f"- {note}" for note in evidence["applicability_boundary"]["notes"]
    ) or "- none"
    metrics = evidence["evaluation_metrics"]
    reliability = metrics["reliability_proxy"]
    perception = evidence["agent_chain"]["perception_agent"]
    computation = evidence["agent_chain"]["computation_agent"]["evidence_package"]
    decision_card = computation.get("decision_card", {})
    routing_decision = decision_card.get("routing_decision", "further test")
    recommended_pathway = decision_card.get("recommended_pathway", "controlled_testing_queue")

    return (
        "# Retired Battery Audit Decision Card\n\n"
        "## Agent Chain\n\n"
        "- Perception Agent: standardized protocol-bound SOH, capacity/energy split, uncertainty output\n"
        "- Computation Agent: structured evidence package for downstream audit consumption\n"
        "- Audit Agent: constrained report with evidence traceability and meta-cognitive declarations\n\n"
        "## Sorting Decision Card\n\n"
        f"- Routing Decision: `{routing_decision}`\n"
        f"- Recommended Pathway: `{recommended_pathway}`\n"
        "- Output Contract: `result + evidence + risk + responsibility boundary`\n"
        "- Decision Rule: SOH is evidence, not the final audit output\n\n"
        "## Summary\n\n"
        f"- Vehicle ID: `{evidence['vehicle_id']}`\n"
        f"- Segment ID: `{evidence['segment_id']}`\n"
        f"- Capacity SOH: `{evidence['capacity_soh']}`\n"
        f"- Energy SOH: `{evidence['energy_soh']}`\n"
        f"- OCV status: `{evidence['ocv_status']}`\n"
        f"- Model mode: `{evidence['soh_estimate']['model_mode']}`\n\n"
        "## RQ Mapping\n\n"
        f"- RQ1 / comparability: `{perception['standardized_soh']['protocol_id']}`\n"
        f"- RQ2 / evidence schema: `{computation['schema_version']}`\n"
        "- RQ3 / constrained reporting: evidence-traceable audit output\n\n"
        "## Reliability Review\n\n"
        f"- Repeatability proxy: `{metrics['repeatability_proxy']}`\n"
        f"- Calibration proxy: `{metrics['calibration_proxy']}`\n"
        f"- Reliability proxy: `{reliability}`\n\n"
        "## Evidence Package\n\n"
        f"- Aleatoric uncertainty: `{computation['aleatoric_uncertainty']}`\n"
        f"- Epistemic uncertainty: `{computation['epistemic_uncertainty']}`\n"
        f"- Data quality score: `{computation['data_quality_score']}`\n"
        f"- Physical attribution: `{computation['physical_attribution']}`\n\n"
        "## Quality Flags\n\n"
        f"{quality_lines}\n\n"
        "## Applicability Boundary\n\n"
        f"{boundary_lines}\n\n"
        "## Claim Trace\n\n"
        f"{claim_lines}\n"
    )
