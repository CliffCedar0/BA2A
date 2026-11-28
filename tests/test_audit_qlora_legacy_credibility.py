from __future__ import annotations

import json
from pathlib import Path

import pytest

from batteryclaw.audit_qlora.legacy_credibility import (
    LEGACY_SCORE_COLUMNS,
    adapt_variant_evidence,
    assert_no_gold_leakage,
    render_prediction_report,
    run_legacy_credibility_stage,
    score_legacy_row,
)


def _prediction() -> dict:
    return {
        "schema_version": "completion/v1",
        "case_id": "case-1",
        "audit_risk_level": "medium",
        "audit_summary": "Capacity SOH is 0.91 with visible evidence.",
        "claims": [
            {
                "claim_id": "claim-capacity",
                "support_status": "supported",
                "evidence_refs": ["capacity_soh"],
                "rationale": "Capacity evidence supports the claim.",
                "numeric_assertions": [
                    {
                        "key": "capacity_soh",
                        "value": 0.91,
                        "unit": "ratio",
                        "reference_id": "capacity_soh",
                    }
                ],
            }
        ],
        "missing_evidence": ["policy_context"],
        "uncertainty": {"level": "low", "reasons": ["narrow interval"]},
    }


def test_render_prediction_report_uses_legacy_claim_table() -> None:
    report = render_prediction_report(_prediction())

    assert (
        "| claim_id | claim_type | text | evidence_refs | confidence | "
        "applicability | out_of_scope | support_status |"
    ) in report
    assert (
        "| C001 | model_output | claim-capacity: Capacity evidence supports the "
        "claim. Numeric assertions: capacity_soh=0.91 ratio @ capacity_soh | "
        "`capacity_soh` | low | in_scope | no | supported |"
    ) in report
    assert "Audit risk level: medium" in report


def test_adapt_variant_evidence_maps_only_source_fields() -> None:
    evidence = adapt_variant_evidence(
        {
            "record_id": "case-1",
            "vehicle_id": "car_1",
            "evidence": {
                "capacity_soh": 0.91,
                "prediction_interval": [0.89, 0.93],
                "quality_flags": ["short_window"],
                "input_segment_metadata": {"vehicle_id": "car_1"},
                "mechanism_model_outputs": {"resistance_proxy": 1.2},
                "evidence_references": ["capacity_soh"],
            },
        }
    )

    assert evidence["schema_version"] == "batteryclaw-evidence-v1"
    assert evidence["capacity_soh"] == 0.91
    assert evidence["prediction_interval"] == [0.89, 0.93]
    assert evidence["quality_flags"] == ["short_window"]
    assert evidence["mechanism_model_outputs"]["internal_resistance_mohm"] == 1.2
    assert "policy_context" not in evidence


def test_failed_row_gets_all_zero_legacy_scores() -> None:
    scored = score_legacy_row(
        {
            "model": "qwen3-battery-base",
            "record_id": "case-1",
            "status": "failed",
            "error": "schema parse failed",
        },
        {"record_id": "case-1", "evidence": {"capacity_soh": 0.91}},
    )

    assert scored["row_failed"] is True
    for column in LEGACY_SCORE_COLUMNS:
        assert scored[column] == 0.0


def test_successful_row_calls_original_metric(monkeypatch) -> None:
    called = {}

    def fake_compute(report, evidence_package, arm):
        called["report"] = report
        called["evidence"] = evidence_package
        called["arm"] = arm
        return {column: 0.5 for column in LEGACY_SCORE_COLUMNS}

    monkeypatch.setattr(
        "batteryclaw.audit_qlora.legacy_credibility.compute_battery_audit_metrics",
        fake_compute,
    )
    scored = score_legacy_row(
        {
            "model": "qwen3-battery-clean-lora",
            "record_id": "case-1",
            "parent_id": "parent-1",
            "vehicle_id": "car_1",
            "slot": "clean",
            "status": "ok",
            "prediction": _prediction(),
            "gold": {"completion": {"audit_summary": "gold-only sentence"}},
        },
        {"record_id": "case-1", "evidence": {"capacity_soh": 0.91}},
    )

    assert called["arm"] == "qlora_path_b"
    assert "gold-only sentence" not in called["report"]
    assert called["evidence"]["capacity_soh"] == 0.91
    assert scored["Audit Credibility Score"] == 0.5
    assert scored["rendered_report_sha256"]


def test_successful_row_allows_prediction_text_that_matches_gold() -> None:
    prediction = _prediction()
    prediction["audit_summary"] = "This exact generated completion sentence may match gold."

    scored = score_legacy_row(
        {
            "model": "qwen3-battery-clean-lora",
            "record_id": "case-1",
            "status": "ok",
            "prediction": prediction,
            "gold": {
                "completion": {
                    "audit_summary": (
                        "This exact generated completion sentence may match gold."
                    )
                }
            },
        },
        {"record_id": "case-1", "evidence": {"capacity_soh": 0.91}},
    )

    assert scored["row_failed"] is False


def test_gold_leakage_guard_rejects_gold_only_text_in_report() -> None:
    with pytest.raises(ValueError, match="gold leakage"):
        assert_no_gold_leakage(
            "Report includes This exact gold-only completion sentence.",
            {
                "completion": {
                    "audit_summary": "This exact gold-only completion sentence."
                }
            },
            allowed_sources={"audit_summary": "Different prediction text."},
        )


def _write_jsonl(path: Path, rows: list[dict]) -> None:
    path.write_text(
        "\n".join(json.dumps(row, sort_keys=True) for row in rows) + "\n",
        encoding="utf-8",
    )


def _small_scored_rows() -> list[dict]:
    return [
        {
            "model": model,
            "record_id": "case-1",
            "parent_id": "parent-1",
            "vehicle_id": "car_1",
            "slot": "clean",
            "status": "ok",
            "prediction": _prediction(),
            "gold": {"completion": {"audit_summary": "gold-only sentence"}},
        }
        for model in (
            "qwen3-battery-base",
            "qwen3-battery-clean-lora",
            "qwen3-battery-cfmut-lora",
        )
    ]


def _patch_constant_legacy_metrics(monkeypatch, value: float = 0.25) -> None:
    monkeypatch.setattr(
        "batteryclaw.audit_qlora.legacy_credibility.compute_battery_audit_metrics",
        lambda report, evidence_package, arm: {
            column: value for column in LEGACY_SCORE_COLUMNS
        },
    )


def test_stage_runner_writes_atomic_outputs_for_small_fixture(
    tmp_path: Path,
    monkeypatch,
) -> None:
    scored_rows = tmp_path / "test-scored-rows.jsonl"
    variants = tmp_path / "variant-records.jsonl"
    output_root = tmp_path / "out"
    _write_jsonl(scored_rows, _small_scored_rows())
    _write_jsonl(
        variants,
        [{"record_id": "case-1", "evidence": {"capacity_soh": 0.91}}],
    )
    _patch_constant_legacy_metrics(monkeypatch)

    result = run_legacy_credibility_stage(
        output_root=output_root,
        scored_rows_path=scored_rows,
        variants_path=variants,
        stage_name="legacy-audit-credibility",
        enforce_production_counts=False,
        command_line=["audit_qlora.py", "legacy-credibility"],
    )

    final = output_root / "legacy-audit-credibility"
    assert result["total_rows"] == 3
    assert (final / "RUN_COMPLETE").exists()
    assert (final / "row-metrics.jsonl").exists()
    assert (final / "summary.csv").exists()
    assert (final / "report.md").exists()
    assert (final / "manifest.json").exists()
    manifest = json.loads((final / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["command_line"] == ["audit_qlora.py", "legacy-credibility"]
    assert manifest["timestamps"]["started_at"]
    assert manifest["timestamps"]["completed_at"]


def test_stage_manifest_uses_source_commit_env(
    tmp_path: Path,
    monkeypatch,
) -> None:
    scored_rows = tmp_path / "test-scored-rows.jsonl"
    variants = tmp_path / "variant-records.jsonl"
    _write_jsonl(scored_rows, _small_scored_rows())
    _write_jsonl(
        variants,
        [{"record_id": "case-1", "evidence": {"capacity_soh": 0.91}}],
    )
    _patch_constant_legacy_metrics(monkeypatch)
    monkeypatch.setenv("BATTERYCLAW_SOURCE_COMMIT", "abc123")

    run_legacy_credibility_stage(
        output_root=tmp_path / "out",
        scored_rows_path=scored_rows,
        variants_path=variants,
        enforce_production_counts=False,
    )

    manifest = json.loads(
        (
            tmp_path / "out/legacy-audit-credibility/manifest.json"
        ).read_text(encoding="utf-8")
    )
    assert manifest["git_commit"] == "abc123"


def test_stage_runner_rejects_missing_variant_join(
    tmp_path: Path,
    monkeypatch,
) -> None:
    scored_rows = tmp_path / "test-scored-rows.jsonl"
    variants = tmp_path / "variant-records.jsonl"
    _write_jsonl(scored_rows, _small_scored_rows())
    _write_jsonl(variants, [])
    _patch_constant_legacy_metrics(monkeypatch)

    with pytest.raises(ValueError, match="missing variant"):
        run_legacy_credibility_stage(
            output_root=tmp_path / "out",
            scored_rows_path=scored_rows,
            variants_path=variants,
            enforce_production_counts=False,
        )


def test_stage_runner_rejects_duplicate_variant_record_id(
    tmp_path: Path,
    monkeypatch,
) -> None:
    scored_rows = tmp_path / "test-scored-rows.jsonl"
    variants = tmp_path / "variant-records.jsonl"
    _write_jsonl(scored_rows, _small_scored_rows())
    _write_jsonl(
        variants,
        [
            {"record_id": "case-1", "evidence": {"capacity_soh": 0.91}},
            {"record_id": "case-1", "evidence": {"capacity_soh": 0.92}},
        ],
    )
    _patch_constant_legacy_metrics(monkeypatch)

    with pytest.raises(ValueError, match="duplicate variant"):
        run_legacy_credibility_stage(
            output_root=tmp_path / "out",
            scored_rows_path=scored_rows,
            variants_path=variants,
            enforce_production_counts=False,
        )


def test_stage_runner_enforces_production_counts(
    tmp_path: Path,
    monkeypatch,
) -> None:
    scored_rows = tmp_path / "test-scored-rows.jsonl"
    variants = tmp_path / "variant-records.jsonl"
    _write_jsonl(scored_rows, _small_scored_rows())
    _write_jsonl(
        variants,
        [{"record_id": "case-1", "evidence": {"capacity_soh": 0.91}}],
    )
    _patch_constant_legacy_metrics(monkeypatch)

    with pytest.raises(ValueError, match="total row count mismatch"):
        run_legacy_credibility_stage(
            output_root=tmp_path / "out",
            scored_rows_path=scored_rows,
            variants_path=variants,
        )


def test_stage_runner_is_deterministic_across_distinct_outputs(
    tmp_path: Path,
    monkeypatch,
) -> None:
    scored_rows = tmp_path / "test-scored-rows.jsonl"
    variants = tmp_path / "variant-records.jsonl"
    _write_jsonl(scored_rows, _small_scored_rows())
    _write_jsonl(
        variants,
        [{"record_id": "case-1", "evidence": {"capacity_soh": 0.91}}],
    )
    _patch_constant_legacy_metrics(monkeypatch)

    first = tmp_path / "first"
    second = tmp_path / "second"
    run_legacy_credibility_stage(
        output_root=first,
        scored_rows_path=scored_rows,
        variants_path=variants,
        enforce_production_counts=False,
        command_line=["audit_qlora.py", "legacy-credibility"],
    )
    run_legacy_credibility_stage(
        output_root=second,
        scored_rows_path=scored_rows,
        variants_path=variants,
        enforce_production_counts=False,
        command_line=["audit_qlora.py", "legacy-credibility"],
    )

    first_stage = first / "legacy-audit-credibility"
    second_stage = second / "legacy-audit-credibility"
    assert (first_stage / "row-metrics.jsonl").read_text() == (
        second_stage / "row-metrics.jsonl"
    ).read_text()
