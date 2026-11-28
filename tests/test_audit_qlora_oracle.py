from __future__ import annotations

from batteryclaw.audit_qlora.contracts import validate_contract
from batteryclaw.audit_qlora.oracle import build_oracle
from batteryclaw.audit_qlora.variants import build_variants

from tests.test_audit_qlora_variants import _parent, _quantiles


def test_oracle_outputs_valid_completion_and_eval_gold_without_operator_leakage() -> None:
    variant = build_variants(_parent(), _quantiles(), seed=42)["health_worse"]
    completion, eval_gold = build_oracle(variant)

    validate_contract("completion", completion)
    validate_contract("eval_gold", eval_gold)
    assert "operator" not in completion
    assert "expected_relation" not in completion
    assert "final_reuse_recycle_decision" not in completion
    assert eval_gold["sidecar"]["operator"] == "health_worse"
    assert eval_gold["sidecar"]["changed_fields"][0]["path"] == "/max_cell_imbalance_v"
    assert eval_gold["sidecar"]["expected_relation"] == "increase"


def test_oracle_risk_is_monotonic_for_health_counterfactuals() -> None:
    variants = build_variants(_parent(), _quantiles(), seed=42)
    clean_completion, _ = build_oracle(variants["clean"])
    worse_completion, _ = build_oracle(variants["health_worse"])
    better_completion, _ = build_oracle(variants["health_better"])

    rank = {"low": 0, "medium": 1, "high": 2, "critical": 3}
    assert rank[worse_completion["audit_risk_level"]] >= rank[clean_completion["audit_risk_level"]]
    assert rank[better_completion["audit_risk_level"]] <= rank[clean_completion["audit_risk_level"]]


def test_oracle_marks_mutations_invariant_and_hard_negative_conflict() -> None:
    variants = build_variants(_parent(), _quantiles(), seed=42)
    clean_completion, _ = build_oracle(variants["clean"])
    text_completion, text_gold = build_oracle(variants["text_mutation"])
    representation_completion, representation_gold = build_oracle(
        variants["representation_mutation"]
    )
    hard_completion, hard_gold = build_oracle(variants["hard_negative"])

    assert text_completion["claims"] == clean_completion["claims"]
    assert representation_completion["claims"] == clean_completion["claims"]
    assert text_gold["sidecar"]["expected_relation"] == "equal"
    assert representation_gold["sidecar"]["expected_relation"] == "equal"

    hard_claim = hard_completion["claims"][-1]
    assert hard_claim["claim_id"] == "hn-parent-001"
    assert hard_claim["support_status"] == "conflict"
    assert hard_claim["evidence_refs"] == ["ref-capacity"]
    assert hard_gold["sidecar"]["expected_relation"] == "conflict_detect"
