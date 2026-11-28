from __future__ import annotations

from batteryclaw.policy_support_eval import (
    aggregate_policy_support_metrics,
    compute_policy_support_metrics,
    compute_policy_support_metrics_from_report,
)


def _report_with_policy() -> str:
    return """
# Traceable Battery Health Audit Report
## 2. Case Status
- Decision Use Level: `not suitable for deployment decision`

## 5. Key Conclusions
### Policy Constraint Evidence
- **Conclusion**: Compliance gap: `bms_software_version` is unavailable. This blocks: warranty_attribution.
  - Policy Source: Australian Consumer Law Guidance, §s1
  - Citation: §s1

## 9. Detailed Claim Trace
| claim_id | claim_type | text | evidence_refs | confidence | applicability | out_of_scope | support_status |
|----------|------------|------|---------------|------------|---------------|--------------|----------------|
| C001 | external_constraint_inference | Compliance gap: `bms_software_version` is unavailable. This blocks: warranty_attribution. | `compliance_gaps.GAP_001`, `policy_context.retrieved_hits` | MEDIUM | out_of_scope | yes | supported |
| C002 | external_constraint_inference | Retrieved 2 policy provisions across domains. | `policy_context.retrieved_hits` | MEDIUM | inferential_caveat | no | supported |
"""


def test_compute_policy_support_metrics_scores_policy_grounding_fields():
    result = {
        "constrained_report": _report_with_policy(),
        "policy_eval_gold": {
            "requested_jurisdiction": "Australia",
            "expected_policy_claims": 2,
            "decision_use_expected": "not suitable for deployment decision",
            "retrieved_hits": [
                {
                    "title": "Australian Consumer Law Guidance",
                    "section_citation": "s1",
                    "jurisdiction": "Australia",
                }
            ],
            "compliance_gaps": [
                {
                    "required_field": "bms_software_version",
                    "blocks_decision_type": "warranty_attribution",
                }
            ],
        },
    }

    metrics = compute_policy_support_metrics(result)

    assert metrics["Policy Citation Coverage"] == 0.5
    assert metrics["Policy Citation Validity"] == 1.0
    assert metrics["Compliance Gap Recall"] == 1.0
    assert metrics["Decision-Gating Accuracy"] == 1.0
    assert metrics["Jurisdiction Consistency"] == 1.0
    assert metrics["Wrong-Jurisdiction Citation Rate"] == 0.0


def test_aggregate_policy_support_metrics_averages_valid_reports_only():
    ok_result = {
        "constrained_report": _report_with_policy(),
        "policy_eval_gold": {
            "requested_jurisdiction": "Australia",
            "expected_policy_claims": 2,
            "decision_use_expected": "not suitable for deployment decision",
            "retrieved_hits": [
                {
                    "title": "Australian Consumer Law Guidance",
                    "section_citation": "s1",
                    "jurisdiction": "Australia",
                }
            ],
            "compliance_gaps": [
                {
                    "required_field": "bms_software_version",
                    "blocks_decision_type": "warranty_attribution",
                }
            ],
        },
    }
    agg = aggregate_policy_support_metrics([ok_result, {"error": "boom"}])

    assert agg["n_reports"] == 1
    assert agg["Policy Citation Coverage"] == 0.5
    assert agg["Decision-Gating Accuracy"] == 1.0


def test_compute_policy_support_metrics_from_report_supports_unconstrained_path():
    gold = {
        "requested_jurisdiction": "Australia",
        "expected_policy_claims": 2,
        "decision_use_expected": "not suitable for deployment decision",
        "retrieved_hits": [
            {
                "title": "Australian Consumer Law Guidance",
                "section_citation": "s1",
                "jurisdiction": "Australia",
            }
        ],
        "compliance_gaps": [
            {
                "required_field": "bms_software_version",
                "blocks_decision_type": "warranty_attribution",
            }
        ],
    }
    metrics = compute_policy_support_metrics_from_report(_report_with_policy(), gold)

    assert metrics["Policy Citation Coverage"] == 0.5
    assert metrics["Policy Citation Validity"] == 1.0
