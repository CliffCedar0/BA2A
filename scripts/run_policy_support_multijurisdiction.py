#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
from sklearn.ensemble import RandomForestRegressor

try:
    from tqdm.auto import tqdm
except Exception:  # pragma: no cover - fallback when tqdm is unavailable
    def tqdm(iterable=None, *args, **kwargs):
        return iterable


PROJ_ROOT = Path(__file__).resolve().parent.parent
RESULTS_ROOT = PROJ_ROOT / "results"
DEFAULT_BASE_RUN = RESULTS_ROOT / "20260329_abser_rerun_1000"

sys.path.insert(0, str(PROJ_ROOT / "src"))
sys.path.insert(0, str(PROJ_ROOT / "scripts"))

import a2a_vs_standalone as a2a_module
from build_policy_corpus import build_corpus
from a2a_vs_standalone import (
    FEATURE_NAMES_RAW,
    FEATURE_NAMES_SABER,
    MECH_FEATURE_NAMES,
    build_evidence_package,
    build_predictor_bundle,
    load_dataset,
    run_llm_audit,
    split_records,
    train_sklearn,
)
from batteryclaw.policy_support_eval import aggregate_policy_support_metrics
from batteryclaw.prediction_skill import ThreeHeadPredictionSkill
from batteryclaw.retrieval import build_evidence_index
from batteryclaw.policy_retrieval import load_local_corpus
from robustness_eval import (
    LLM_AUDIT_N_VEHICLES,
    apply_scenario,
    build_hybrid,
    train_and_eval_saber,
)
from batteryclaw.robustness import inject_missingness


os.environ["BATTERYCLAW_LLM_BACKEND"] = "openai"
os.environ.setdefault("BATTERYCLAW_LLM_MODEL", "qwen2.5:7b")
os.environ.setdefault("OPENAI_API_KEY", "ollama")
os.environ.setdefault("OPENAI_BASE_URL", "http://localhost:11434/v1")


SCENARIO_ORDER = ["A", "B", "C", "D"]
SCENARIO_LABELS = {
    "A": "Clean (baseline)",
    "B": "20% corruption",
    "C": "20% missingness",
    "D": "20% miss + LLM",
}
SABER_MODELS = ["SVR(SABER)", "RF(SABER)", "GB(SABER)", "XGB(SABER)", "GPR(SABER)", "LSTM(SABER)"]
SOURCE_AUDIT_CONFIGS = [
    ("RF (SABER)", 10, "random_forest"),
    ("SVR (SABER)", 5, "svr"),
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-run", default=str(DEFAULT_BASE_RUN))
    parser.add_argument(
        "--output-dir",
        default=str(RESULTS_ROOT / f"{time.strftime('%Y%m%d')}_policy_multijurisdiction_rerun"),
    )
    parser.add_argument("--llm-model", default=os.environ.get("BATTERYCLAW_LLM_MODEL", "qwen2.5:7b"))
    parser.add_argument("--n", type=int, default=1000)
    parser.add_argument("--source-policy-audits", type=int, default=3)
    parser.add_argument("--robust-policy-audits", type=int, default=1)
    return parser.parse_args()


def _load_json(path: Path) -> dict:
    return json.loads(path.read_text())


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False, default=str))


def _copy_base_run(base_run: Path, output_dir: Path) -> None:
    if output_dir.exists():
        raise FileExistsError(f"Output directory already exists: {output_dir}")
    shutil.copytree(base_run, output_dir)


def _feature_selection(base_source: dict, data: dict | None = None) -> tuple[list[int], np.ndarray]:
    mech_idx = [i for i, name in enumerate(FEATURE_NAMES_SABER) if name in MECH_FEATURE_NAMES]
    hybrid_names = FEATURE_NAMES_RAW + [FEATURE_NAMES_SABER[i] for i in mech_idx]
    selected_feature_payload = base_source["feature_engineering"].get("selected_features")
    if isinstance(selected_feature_payload, list):
        selected_names = set(selected_feature_payload)
        selected_mask = np.array([name in selected_names for name in hybrid_names], dtype=bool)
    else:
        if data is None:
            raise RuntimeError("Feature-selection recompute requires source arrays")
        X_hybrid_train = np.hstack([data["X_raw_train"], data["X_saber_train"][:, mech_idx]])
        m_rf_hybrid_sel, _ = train_sklearn(
            RandomForestRegressor,
            X_hybrid_train,
            data["y_train"],
            n_estimators=300,
            max_depth=10,
            random_state=42,
        )
        selected_mask = m_rf_hybrid_sel.feature_importances_ >= 0.005
    if not selected_mask.any():
        raise RuntimeError("Selected feature mask is empty")
    return mech_idx, selected_mask


def _prepare_source_arrays():
    records, _ = load_dataset()
    train, val, test = split_records(records)
    return {
        "records": records,
        "train": train,
        "val": val,
        "test": test,
        "X_raw_train": np.array([r["raw_features"] for r in train]),
        "X_raw_val": np.array([r["raw_features"] for r in val]),
        "X_raw_test": np.array([r["raw_features"] for r in test]),
        "X_saber_train": np.array([r["saber_features"] for r in train]),
        "X_saber_val": np.array([r["saber_features"] for r in val]),
        "X_saber_test": np.array([r["saber_features"] for r in test]),
        "y_train": np.array([r["soh_proxy"] for r in train]),
        "y_val": np.array([r["soh_proxy"] for r in val]),
        "y_test": np.array([r["soh_proxy"] for r in test]),
    }


def _build_retrieval_index_for_audit(data: dict):
    """Build a compact retrieval index from segment-level train/val records.

    The policy-support rerun only needs enough historical context for audit
    grounding. Building an index over every raw telemetry row explodes the
    embedding workload and is not aligned with this rerun's scope.
    """
    train_val_records = list(data["train"]) + list(data["val"])
    grouped: dict[str, list[dict]] = {}
    for rec in train_val_records:
        grouped.setdefault(str(rec["car"]), []).append(rec)

    retrieval_records: list[dict] = []
    per_vehicle_cap = 4
    for vehicle_id in sorted(grouped):
        rows = grouped[vehicle_id]
        if len(rows) <= per_vehicle_cap:
            retrieval_records.extend(rows)
            continue
        take_idx = np.linspace(0, len(rows) - 1, num=per_vehicle_cap, dtype=int)
        retrieval_records.extend(rows[i] for i in sorted(set(int(i) for i in take_idx)))

    print(
        f"  Building compact retrieval index from {len(retrieval_records)} source segments "
        f"across {len(grouped)} vehicles (cap={per_vehicle_cap}/vehicle) ..."
    )
    return build_evidence_index(retrieval_records, vehicle_id_field="car")


def _policy_row(path_label: str, results: list[dict], report_key: str = "constrained_report") -> dict:
    agg = aggregate_policy_support_metrics(results, report_key=report_key)
    return {
        "Path": path_label,
        "Reports": agg["n_reports"],
        "Policy Citation Coverage": agg["Policy Citation Coverage"],
        "Policy Citation Validity": agg["Policy Citation Validity"],
        "Compliance Gap Recall": agg["Compliance Gap Recall"],
        "Decision-Gating Accuracy": agg["Decision-Gating Accuracy"],
        "Jurisdiction Consistency": agg["Jurisdiction Consistency"],
    }


def _mixed_row(mode: str, results: list[dict]) -> dict:
    agg = aggregate_policy_support_metrics(results)
    return {
        "Mode": mode,
        "Policy Citation Validity": agg["Policy Citation Validity"],
        "Jurisdiction Consistency": agg["Jurisdiction Consistency"],
        "Wrong-Jurisdiction Citation Rate": agg["Wrong-Jurisdiction Citation Rate"],
        "Decision-Gating Accuracy": agg["Decision-Gating Accuracy"],
    }


def _count_atomic_claims(report_text: str) -> int:
    return sum(1 for line in report_text.splitlines() if line.strip().startswith("| C0"))


def _aggregate_rq3(llm_results: list[dict]) -> dict | None:
    valid = [r for r in llm_results if "error" not in r]
    if not valid:
        return None
    total_claims = sum(_count_atomic_claims(r.get("constrained_report", "")) for r in valid)
    return {
        "n": len(valid),
        "total_claims": total_claims,
        "path_a": {
            "hall": float(np.mean([r["path_a"]["hallucination_rate"] for r in valid])),
            "trace": float(np.mean([r["path_a"]["evidence_traceability"] for r in valid])),
            "meta": float(np.mean([r["path_a"]["meta_cognitive_declaration_coverage"] for r in valid])),
        },
        "path_b": {
            "hall": float(np.mean([r["path_b"]["hallucination_rate"] for r in valid])),
            "trace": float(np.mean([r["path_b"]["evidence_traceability"] for r in valid])),
            "meta": float(np.mean([r["path_b"]["meta_cognitive_declaration_coverage"] for r in valid])),
        },
    }


def _summarize_audit_path_ablation(full_results: list[dict], no_policy_results: list[dict]) -> list[dict]:
    valid_full = [r for r in full_results if "error" not in r]
    valid_no_policy = [r for r in no_policy_results if "error" not in r]
    claim_total = sum(_count_atomic_claims(r.get("constrained_report", "")) for r in valid_full)

    def _mean(rows: list[dict], path_key: str, metric_key: str) -> float:
        vals = [float(r[path_key][metric_key]) for r in rows if path_key in r]
        return round(float(np.mean(vals)), 4) if vals else 0.0

    return [
        {
            "Path": "Path A",
            "Reports": len(valid_full),
            "Claims": claim_total,
            "Hallucination": _mean(valid_full, "path_a", "hallucination_rate"),
            "Traceability": _mean(valid_full, "path_a", "evidence_traceability"),
            "Meta Coverage": _mean(valid_full, "path_a", "meta_cognitive_declaration_coverage"),
        },
        {
            "Path": "Path B-no-policy",
            "Reports": len(valid_no_policy),
            "Claims": claim_total,
            "Hallucination": _mean(valid_no_policy, "path_b", "hallucination_rate"),
            "Traceability": _mean(valid_no_policy, "path_b", "evidence_traceability"),
            "Meta Coverage": _mean(valid_no_policy, "path_b", "meta_cognitive_declaration_coverage"),
        },
        {
            "Path": "Path B-full",
            "Reports": len(valid_full),
            "Claims": claim_total,
            "Hallucination": _mean(valid_full, "path_b", "hallucination_rate"),
            "Traceability": _mean(valid_full, "path_b", "evidence_traceability"),
            "Meta Coverage": _mean(valid_full, "path_b", "meta_cognitive_declaration_coverage"),
        },
    ]


def _rebase_policy_gold(target_results: list[dict], gold_results: list[dict]) -> list[dict]:
    gold_by_vehicle = {
        r.get("vehicle_id"): r.get("policy_eval_gold")
        for r in gold_results
        if "error" not in r and r.get("vehicle_id")
    }
    patched: list[dict] = []
    for idx, result in enumerate(target_results):
        updated = dict(result)
        if "error" not in updated:
            gold = gold_by_vehicle.get(updated.get("vehicle_id"))
            if gold is None and idx < len(gold_results):
                gold = gold_results[idx].get("policy_eval_gold")
            if gold is not None:
                updated["policy_eval_gold"] = gold
        patched.append(updated)
    return patched


def _load_policy_corpus_checked():
    policy_corpus = load_local_corpus()
    if policy_corpus is None:
        raise RuntimeError("Local dual-jurisdiction policy corpus not found after rebuild")
    if getattr(policy_corpus, "_embeddings", None) is None:
        raise RuntimeError("Local policy corpus loaded without embeddings; routing experiment would be meaningless")
    return policy_corpus


def rerun_source_policy_support(base_source: dict, policy_corpus, retrieval_index, source_policy_audits: int) -> dict:
    data = _prepare_source_arrays()
    mech_idx, selected_mask = _feature_selection(base_source, data)
    X_hybrid_train = np.hstack([data["X_raw_train"], data["X_saber_train"][:, mech_idx]])
    X_hybrid_val = np.hstack([data["X_raw_val"], data["X_saber_val"][:, mech_idx]])
    X_hybrid_test = np.hstack([data["X_raw_test"], data["X_saber_test"][:, mech_idx]])
    mech_idx_prior = [i for i, name in enumerate(FEATURE_NAMES_SABER) if name in MECH_FEATURE_NAMES]
    X_mech_train = data["X_saber_train"][:, mech_idx_prior]
    X_mech_val = data["X_saber_val"][:, mech_idx_prior]
    X_mech_test = data["X_saber_test"][:, mech_idx_prior]

    from sklearn.ensemble import RandomForestRegressor
    from sklearn.svm import SVR

    configs = {
        "Random Forest (SABER)": (
            RandomForestRegressor,
            {"n_estimators": 500, "max_depth": 12, "random_state": 42, "min_samples_leaf": 2, "min_samples_split": 4},
            10,
            "random_forest",
        ),
        "SVR (SABER)": (
            SVR,
            {"kernel": "rbf", "C": 50.0, "epsilon": 0.002, "gamma": "scale"},
            5,
            "svr",
        ),
    }

    full_results: dict[str, list[dict]] = {}
    no_policy_results: dict[str, list[dict]] = {}
    mixed_results: dict[str, list[dict]] = {}

    model_bar = tqdm(configs.items(), desc="Source audit models", leave=False)
    for model_name, (backbone_cls, backbone_params, n_audit, algo_family) in model_bar:
        model_bar.set_postfix_str(model_name)
        n_audit = min(n_audit, source_policy_audits)
        skill = ThreeHeadPredictionSkill(backbone_cls=backbone_cls, backbone_params=backbone_params)
        skill.fit(
            X_hybrid_train,
            data["X_raw_train"],
            X_mech_train,
            data["y_train"],
            X_hybrid_val,
            data["X_raw_val"],
            X_mech_val,
            data["y_val"],
            selected_mask,
        )
        y_pred, y_std, heads = skill.predict(X_hybrid_test, data["X_raw_test"], X_mech_test)
        rf_importance = skill._tab_model.feature_importances_ if hasattr(skill._tab_model, "feature_importances_") else None
        evidence_packages = []
        for i in range(len(data["test"])):
            predictor_bundle = build_predictor_bundle(
                prior_soh=heads["prior_pred"][i],
                tabular_pred=heads["tabular_pred"][i],
                seq_residual_pred=heads["sequence_pred"][i] - heads["prior_pred"][i],
                prior_for_seq=heads["prior_pred"][i],
                y_std=y_std[i],
                final_soh=y_pred[i],
            )
            ep = build_evidence_package(
                data["test"][i],
                y_pred[i],
                y_std[i],
                algo_family,
                importance=rf_importance,
                rf_model=skill._tab_model if algo_family == "random_forest" else None,
                rf_scaler=skill._tab_scaler if algo_family == "random_forest" else None,
                selected_mask=selected_mask if algo_family == "random_forest" else None,
                fleet_records=data["records"],
                predictor_bundle=predictor_bundle,
            )
            evidence_packages.append(ep)

        full_results[model_name] = run_llm_audit(
            evidence_packages,
            n_audit=n_audit,
            retrieval_index=retrieval_index,
            policy_corpus=policy_corpus,
            audit_mode="path_b_full",
            policy_routing_mode="jurisdiction_routed",
            progress_label=f"{model_name} routed",
        )
        no_policy_results[model_name] = _rebase_policy_gold(
            run_llm_audit(
                evidence_packages,
                n_audit=n_audit,
                retrieval_index=retrieval_index,
                policy_corpus=policy_corpus,
                audit_mode="path_b_no_policy",
                policy_routing_mode="jurisdiction_routed",
                progress_label=f"{model_name} no-policy",
            ),
            full_results[model_name],
        )
        mixed_results[model_name] = run_llm_audit(
            evidence_packages,
            n_audit=n_audit,
            retrieval_index=retrieval_index,
            policy_corpus=policy_corpus,
            audit_mode="path_b_full",
            policy_routing_mode="mixed_corpus_stress",
            progress_label=f"{model_name} mixed",
        )

    full_all = full_results["Random Forest (SABER)"] + full_results["SVR (SABER)"]
    no_policy_all = no_policy_results["Random Forest (SABER)"] + no_policy_results["SVR (SABER)"]
    mixed_all = mixed_results["Random Forest (SABER)"] + mixed_results["SVR (SABER)"]

    source_policy_rows = [
        _policy_row("Path A", full_all, report_key="unconstrained_report"),
        _policy_row("Path B-no-policy", no_policy_all),
        _policy_row("Path B-full (AU-routed)", full_all),
    ]
    mixed_rows = [
        _mixed_row("Path B-full (AU-routed)", full_all),
        _mixed_row("Path B-full (mixed-corpus stress)", mixed_all),
    ]

    return {
        "llm_reports_rf": full_results["Random Forest (SABER)"],
        "llm_reports_svr": full_results["SVR (SABER)"],
        "llm_reports_rf_no_policy": no_policy_results["Random Forest (SABER)"],
        "llm_reports_svr_no_policy": no_policy_results["SVR (SABER)"],
        "llm_reports_rf_mixed_policy": mixed_results["Random Forest (SABER)"],
        "llm_reports_svr_mixed_policy": mixed_results["SVR (SABER)"],
        "rq3_rf": _aggregate_rq3(full_results["Random Forest (SABER)"]),
        "rq3_svr": _aggregate_rq3(full_results["SVR (SABER)"]),
        "audit_path_ablation_source": _summarize_audit_path_ablation(full_all, no_policy_all),
        "policy_support_eval_source": source_policy_rows,
        "policy_support_mixed_stress_source": mixed_rows,
        "policy_support_source_raw": {
            "full_routed": full_results,
            "no_policy": no_policy_results,
            "mixed_corpus_stress": mixed_results,
        },
    }


def rerun_robustness_policy_support(base_source: dict, policy_corpus, retrieval_index, robust_policy_audits: int) -> dict:
    data = _prepare_source_arrays()
    mech_idx, selected_mask = _feature_selection(base_source, data)

    X_hybrid_train = build_hybrid(data["X_raw_train"], data["X_saber_train"], mech_idx)

    raw_train_stats = {"mean": {}, "std": {}, "min": {}, "max": {}, "median": {}}
    for ci, fn in enumerate(FEATURE_NAMES_RAW):
        col = data["X_raw_train"][:, ci]
        raw_train_stats["mean"][fn] = float(np.nanmean(col))
        raw_train_stats["std"][fn] = float(np.nanstd(col))
        raw_train_stats["min"][fn] = float(np.nanmin(col))
        raw_train_stats["max"][fn] = float(np.nanmax(col))
        raw_train_stats["median"][fn] = float(np.nanmedian(col))

    saber_train_stats = {"mean": {}, "std": {}, "min": {}, "max": {}, "median": {}}
    for ci, fn in enumerate(FEATURE_NAMES_SABER):
        col = data["X_saber_train"][:, ci]
        saber_train_stats["mean"][fn] = float(np.nanmean(col))
        saber_train_stats["std"][fn] = float(np.nanstd(col))
        saber_train_stats["min"][fn] = float(np.nanmin(col))
        saber_train_stats["max"][fn] = float(np.nanmax(col))
        saber_train_stats["median"][fn] = float(np.nanmedian(col))

    _, _, audit_mask_raw = inject_missingness(
        data["X_raw_test"],
        fraction=0.2,
        seed=42,
        ensure_llm_eligible=True,
        feature_names=FEATURE_NAMES_RAW,
    )
    _, _, audit_mask_saber = inject_missingness(
        data["X_saber_test"],
        fraction=0.2,
        seed=1042,
        ensure_llm_eligible=True,
        feature_names=list(FEATURE_NAMES_SABER),
    )

    llm_audit_per_scenario: dict[str, dict] = {}
    audit_path_ablation_per_scenario: dict[str, dict] = {}
    policy_support_eval_per_scenario: dict[str, dict] = {}
    raw_payload: dict[str, dict] = {}

    scenario_bar = tqdm(SCENARIO_ORDER, desc="Robustness scenarios", leave=False)
    for scen in scenario_bar:
        scen_label = SCENARIO_LABELS[scen]
        scenario_bar.set_postfix_str(scen_label)
        _em_raw = audit_mask_raw if scen in ("C", "D") else None
        _em_saber = audit_mask_saber if scen in ("C", "D") else None
        _, X_raw_test_mod, _, _ = apply_scenario(
            scen,
            data["X_raw_train"],
            data["X_raw_test"],
            42,
            feature_names=FEATURE_NAMES_RAW,
            existing_mask=_em_raw,
            X_train_stats=raw_train_stats,
        )
        _, X_saber_test_mod, _, _ = apply_scenario(
            scen,
            data["X_saber_train"],
            data["X_saber_test"],
            1042,
            feature_names=list(FEATURE_NAMES_SABER),
            existing_mask=_em_saber,
            X_train_stats=saber_train_stats,
        )
        X_hybrid_test_mod = build_hybrid(X_raw_test_mod, X_saber_test_mod, mech_idx)

        llm_audit_per_scenario[scen_label] = {}
        audit_path_ablation_per_scenario[scen_label] = {}
        policy_support_eval_per_scenario[scen_label] = {}
        raw_payload[scen_label] = {}

        model_bar = tqdm(SABER_MODELS, desc=f"{scen_label} models", leave=False)
        for model_name in model_bar:
            model_bar.set_postfix_str(model_name)
            _, _, extras = train_and_eval_saber(
                model_name,
                X_hybrid_train,
                X_hybrid_test_mod,
                data["y_train"],
                data["y_test"],
                selected_mask,
                data["X_raw_train"],
                X_raw_test_mod,
                data["X_saber_train"],
                X_saber_test_mod,
                mech_idx,
                data["val"],
                data["X_raw_val"],
                data["X_saber_val"],
                data["y_val"],
            )
            evidence_pkgs = []
            audit_n = min(LLM_AUDIT_N_VEHICLES, robust_policy_audits, len(data["test"]))
            for i in range(audit_n):
                ep = build_evidence_package(
                    data["test"][i],
                    extras["y_pred"][i],
                    extras["y_std"][i],
                    model_name.replace("(SABER)", "").lower().strip(),
                    extras.get("rf_importance"),
                    rf_model=extras.get("m_tab"),
                    rf_scaler=extras.get("s_tab"),
                    selected_mask=selected_mask,
                    fleet_records=data["records"],
                )
                evidence_pkgs.append(ep)

            full_results = run_llm_audit(
                evidence_pkgs,
                n_audit=audit_n,
                retrieval_index=retrieval_index,
                policy_corpus=policy_corpus,
                audit_mode="path_b_full",
                policy_routing_mode="jurisdiction_routed",
                progress_label=f"{scen} {model_name} routed",
            )
            no_policy_results = _rebase_policy_gold(
                run_llm_audit(
                    evidence_pkgs,
                    n_audit=audit_n,
                    retrieval_index=retrieval_index,
                    policy_corpus=policy_corpus,
                    audit_mode="path_b_no_policy",
                    policy_routing_mode="jurisdiction_routed",
                    progress_label=f"{scen} {model_name} no-policy",
                ),
                full_results,
            )

            valid_full = [r for r in full_results if "error" not in r]
            valid_no_policy = [r for r in no_policy_results if "error" not in r]
            if valid_full:
                llm_audit_per_scenario[scen_label][model_name] = {
                    "n_reports": len(valid_full),
                    "path_a_hallucination": float(np.mean([r["path_a"]["hallucination_rate"] for r in valid_full])),
                    "path_a_traceability": float(np.mean([r["path_a"]["evidence_traceability"] for r in valid_full])),
                    "path_a_meta_coverage": float(np.mean([r["path_a"]["meta_cognitive_declaration_coverage"] for r in valid_full])),
                    "path_b_hallucination": float(np.mean([r["path_b"]["hallucination_rate"] for r in valid_full])),
                    "path_b_traceability": float(np.mean([r["path_b"]["evidence_traceability"] for r in valid_full])),
                    "path_b_meta_coverage": float(np.mean([r["path_b"]["meta_cognitive_declaration_coverage"] for r in valid_full])),
                }
            else:
                llm_audit_per_scenario[scen_label][model_name] = {"error": "no valid reports"}

            audit_path_ablation_per_scenario[scen_label][model_name] = {
                "n_reports": len(valid_full),
                "path_a_hallucination": round(float(np.mean([r["path_a"]["hallucination_rate"] for r in valid_full])) if valid_full else 0.0, 4),
                "path_a_traceability": round(float(np.mean([r["path_a"]["evidence_traceability"] for r in valid_full])) if valid_full else 0.0, 4),
                "path_a_meta_coverage": round(float(np.mean([r["path_a"]["meta_cognitive_declaration_coverage"] for r in valid_full])) if valid_full else 0.0, 4),
                "path_b_no_policy_hallucination": round(float(np.mean([r["path_b"]["hallucination_rate"] for r in valid_no_policy])) if valid_no_policy else 0.0, 4),
                "path_b_no_policy_traceability": round(float(np.mean([r["path_b"]["evidence_traceability"] for r in valid_no_policy])) if valid_no_policy else 0.0, 4),
                "path_b_no_policy_meta_coverage": round(float(np.mean([r["path_b"]["meta_cognitive_declaration_coverage"] for r in valid_no_policy])) if valid_no_policy else 0.0, 4),
                "path_b_full_hallucination": round(float(np.mean([r["path_b"]["hallucination_rate"] for r in valid_full])) if valid_full else 0.0, 4),
                "path_b_full_traceability": round(float(np.mean([r["path_b"]["evidence_traceability"] for r in valid_full])) if valid_full else 0.0, 4),
                "path_b_full_meta_coverage": round(float(np.mean([r["path_b"]["meta_cognitive_declaration_coverage"] for r in valid_full])) if valid_full else 0.0, 4),
            }

            no_policy_agg = aggregate_policy_support_metrics(no_policy_results)
            full_agg = aggregate_policy_support_metrics(full_results)
            policy_support_eval_per_scenario[scen_label][model_name] = {
                "n_reports": len(valid_full),
                "path_b_no_policy_policy_citation_coverage": no_policy_agg["Policy Citation Coverage"],
                "path_b_no_policy_policy_citation_validity": no_policy_agg["Policy Citation Validity"],
                "path_b_no_policy_compliance_gap_recall": no_policy_agg["Compliance Gap Recall"],
                "path_b_no_policy_decision_gating_accuracy": no_policy_agg["Decision-Gating Accuracy"],
                "path_b_no_policy_jurisdiction_consistency": no_policy_agg["Jurisdiction Consistency"],
                "path_b_full_policy_citation_coverage": full_agg["Policy Citation Coverage"],
                "path_b_full_policy_citation_validity": full_agg["Policy Citation Validity"],
                "path_b_full_compliance_gap_recall": full_agg["Compliance Gap Recall"],
                "path_b_full_decision_gating_accuracy": full_agg["Decision-Gating Accuracy"],
                "path_b_full_jurisdiction_consistency": full_agg["Jurisdiction Consistency"],
            }
            raw_payload[scen_label][model_name] = {
                "full_routed": full_results,
                "no_policy": no_policy_results,
            }

    return {
        "llm_audit_per_scenario": llm_audit_per_scenario,
        "audit_path_ablation_per_scenario": audit_path_ablation_per_scenario,
        "policy_support_eval_per_scenario": policy_support_eval_per_scenario,
        "policy_support_robustness_raw": raw_payload,
    }


def _rebuild_report(output_dir: Path) -> None:
    source_json = output_dir / "raw" / "source" / "a2a_vs_standalone.json"
    cross_json = output_dir / "raw" / "cross_dataset" / "cross_dataset_results.json"
    robust_json = output_dir / "raw" / "robustness" / "robustness_eval.json"
    source_timing_json = output_dir / "raw" / "source" / "source_timing_summary.json"
    cross_timing_json = output_dir / "raw" / "cross_dataset" / "cross_timing_summary.json"
    full_timing_json = output_dir / "raw" / "timing" / "full_timing.json"
    report_dir = output_dir / "report"
    report_dir.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            sys.executable,
            str(PROJ_ROOT / "scripts" / "build_1000_result_report.py"),
            "--source-json",
            str(source_json),
            "--cross-json",
            str(cross_json),
            "--robust-json",
            str(robust_json),
            "--source-timing-json",
            str(source_timing_json),
            "--cross-timing-json",
            str(cross_timing_json),
            "--full-timing-json",
            str(full_timing_json),
            "--report-root",
            str(output_dir),
            "--summary-dir",
            str(output_dir / "summary"),
            "--report-path",
            str(report_dir / "experiment_report.md"),
            "--appendix-path",
            str(report_dir / "experiment_appendix_tables.md"),
            "--title",
            "ABSER Policy Multi-Jurisdiction Audit Report",
        ],
        check=True,
    )


def main() -> None:
    args = parse_args()
    os.environ["BATTERYCLAW_LLM_MODEL"] = args.llm_model
    os.environ["BATTERYCLAW_N_SAMPLES"] = str(args.n)
    a2a_module.N_SAMPLES = args.n
    base_run = Path(args.base_run).resolve()
    output_dir = Path(args.output_dir).resolve()

    if not base_run.exists():
        raise FileNotFoundError(f"Base run not found: {base_run}")

    print(f"Base run: {base_run}")
    print(f"Output dir: {output_dir}")
    print(f"Dataset size: {args.n}")
    print(f"Policy audit caps: source={args.source_policy_audits}, robustness={args.robust_policy_audits}")
    _copy_base_run(base_run, output_dir)

    print("\n[1/5] Rebuilding dual-jurisdiction policy corpus ...")
    build_corpus()
    policy_corpus = _load_policy_corpus_checked()

    print("\n[2/5] Loading base results and retrieval index ...")
    base_source_path = output_dir / "raw" / "source" / "a2a_vs_standalone.json"
    base_robust_path = output_dir / "raw" / "robustness" / "robustness_eval.json"
    source_payload = _load_json(base_source_path)
    robust_payload = _load_json(base_robust_path)
    source_data = _prepare_source_arrays()
    if args.n and len(source_data["records"]) > args.n:
        raise RuntimeError(
            f"Sample limit not applied: prepared {len(source_data['records'])} records for requested n={args.n}"
        )
    retrieval_index = _build_retrieval_index_for_audit(source_data)

    print("\n[3/5] Rerunning source audit with routed / no-policy / mixed-corpus modes ...")
    source_updates = rerun_source_policy_support(
        source_payload,
        policy_corpus,
        retrieval_index,
        args.source_policy_audits,
    )
    source_payload.update(source_updates)
    _write_json(base_source_path, source_payload)

    print("\n[4/5] Rerunning robustness audit with routed / no-policy modes ...")
    robust_updates = rerun_robustness_policy_support(
        source_payload,
        policy_corpus,
        retrieval_index,
        args.robust_policy_audits,
    )
    robust_payload.update(robust_updates)
    _write_json(base_robust_path, robust_payload)

    print("\n[5/5] Rebuilding markdown report and summary CSVs ...")
    _rebuild_report(output_dir)

    manifest_path = output_dir / "run_manifest.json"
    manifest = _load_json(manifest_path) if manifest_path.exists() else {}
    manifest["policy_multijurisdiction_rerun"] = {
        "base_run": str(base_run),
        "llm_model": args.llm_model,
        "dataset_size": args.n,
        "source_policy_audits": args.source_policy_audits,
        "robust_policy_audits": args.robust_policy_audits,
        "completed_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "policy_index_version": "v3-au-cn-seed",
        "routing_mode_main": "jurisdiction_routed",
        "mixed_corpus_stress_included": True,
    }
    _write_json(manifest_path, manifest)

    print(f"\nDone. Results written to: {output_dir}")


if __name__ == "__main__":
    main()
