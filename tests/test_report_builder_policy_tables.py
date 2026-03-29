from __future__ import annotations

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
REPORT_SCRIPT = ROOT / "scripts" / "build_1000_result_report.py"


def load_module(path: Path, name: str):
    spec = spec_from_file_location(name, path)
    module = module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_report_builder_includes_policy_support_tables():
    module = load_module(REPORT_SCRIPT, "report_builder_policy_tables")
    source = {
        "rq1_standalone": {"Random Forest": {"MAPE_%": 1.1, "RMSE": 0.016, "Max_AE": 0.08}},
        "rq1_saber": {"RF (SABER)": {"MAPE_%": 0.8, "RMSE": 0.013, "Max_AE": 0.089}},
        "rq1a_protocol_binding": {"Overall": {"n_vehicles": 10, "soh_std_before": 0.03, "soh_std_after": 0.029, "reduction_pct": 3.0}},
        "rq3_rf": {"n": 5, "total_claims": 50, "path_a": {"hall": 0.8, "trace": 0.05, "meta": 0.02}, "path_b": {"hall": 0.0, "trace": 1.0, "meta": 1.0}},
        "rq3_svr": {"n": 5, "total_claims": 50, "path_a": {"hall": 0.7, "trace": 0.07, "meta": 0.01}, "path_b": {"hall": 0.0, "trace": 1.0, "meta": 1.0}},
        "hybrid_ablation": {"Raw only": {"MAPE_%": 1.1, "RMSE": 0.016, "Max_AE": 0.08}},
        "predictor_ablation_table7": {"Tabular only": {"MAPE_%": 0.8, "RMSE": 0.013, "Max_AE": 0.089}},
        "policy_support_eval_source": [
            {
                "Path": "Path B-full (AU-routed)",
                "Reports": 10,
                "Policy Citation Coverage": 1.0,
                "Policy Citation Validity": 1.0,
                "Compliance Gap Recall": 1.0,
                "Decision-Gating Accuracy": 1.0,
                "Jurisdiction Consistency": 1.0,
            }
        ],
        "policy_support_mixed_stress_source": [
            {
                "Mode": "mixed_corpus_stress",
                "Policy Citation Validity": 0.7,
                "Jurisdiction Consistency": 0.5,
                "Wrong-Jurisdiction Citation Rate": 0.5,
                "Decision-Gating Accuracy": 0.8,
            }
        ],
    }
    robust = {
        "aggregated_results": {},
        "llm_audit_per_scenario": {
            "Clean (baseline)": {},
            "20% corruption": {},
            "20% missingness": {},
            "20% miss + LLM": {},
        },
        "policy_support_eval_per_scenario": {
            "Clean (baseline)": {
                "RF(SABER)": {
                    "n_reports": 2,
                    "path_b_no_policy_policy_citation_coverage": 0.0,
                    "path_b_no_policy_policy_citation_validity": 0.0,
                    "path_b_no_policy_compliance_gap_recall": 0.0,
                    "path_b_no_policy_decision_gating_accuracy": 0.5,
                    "path_b_no_policy_jurisdiction_consistency": 1.0,
                    "path_b_full_policy_citation_coverage": 1.0,
                    "path_b_full_policy_citation_validity": 1.0,
                    "path_b_full_compliance_gap_recall": 1.0,
                    "path_b_full_decision_gating_accuracy": 1.0,
                    "path_b_full_jurisdiction_consistency": 1.0,
                }
            },
            "20% corruption": {},
            "20% missingness": {},
            "20% miss + LLM": {},
        },
    }

    source_parts, source_tables = module.build_source_tables(source)
    robust_parts, robust_tables = module.build_robustness_tables(robust)

    assert "source_policy_support_eval" in source_tables
    assert "mixed_corpus_jurisdiction_stress" in source_tables
    assert "robustness_policy_support__Clean (baseline)" in robust_tables
    assert "Source Policy Support Evaluation" in "\n".join(source_parts)
    assert "Mixed-Corpus Jurisdiction Stress Test" in "\n".join(source_parts)
    assert "Robustness Policy Support — Clean (baseline)" in "\n".join(robust_parts)
