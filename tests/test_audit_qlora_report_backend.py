from __future__ import annotations

import os

from batteryclaw.audit_qlora import report_backend


class FakeBackend:
    def generate(self, *, model_name, row):  # noqa: ANN001
        assert model_name == "qwen3-battery-cfmut-lora"
        student = row["student_input"]
        assert student["schema_version"] == "student-input/v1"
        assert student["case_metadata"]["variant_id"] == "raw_benchmark"
        assert any(
            item["evidence_id"] == "raw.capacity_soh"
            for item in student["visible_evidence"]
        )
        return {
            "schema_version": "completion/v1",
            "case_id": student["case_id"],
            "claims": [
                {
                    "claim_id": "claim-capacity",
                    "support_status": "supported",
                    "evidence_refs": ["raw.capacity_soh"],
                    "numeric_assertions": [
                        {
                            "key": "capacity_soh",
                            "value": 0.91,
                            "unit": "ratio",
                            "reference_id": "raw.capacity_soh",
                        }
                    ],
                    "rationale": "Evidence raw.capacity_soh supports claim claim-capacity.",
                }
            ],
            "missing_evidence": [],
            "uncertainty": {"level": "low", "reasons": ["visible evidence present"]},
            "audit_risk_level": "low",
            "audit_summary": "Audit risk: low. Supported: claim-capacity. Missing evidence: none.",
        }


def test_lora_report_backend_projects_runtime_evidence_to_markdown(monkeypatch) -> None:
    report_backend.reset_lora_report_backend_for_tests()
    monkeypatch.setattr(report_backend, "_backend", lambda: FakeBackend())
    monkeypatch.setitem(os.environ, "BATTERYCLAW_LORA_REPORT_MODEL", "qwen3-battery-cfmut-lora")

    markdown = report_backend.render_lora_report_from_evidence(
        {
            "capacity_soh": 0.91,
            "quality_flags": ["short_charge_segment"],
            "input_segment_metadata": {"vehicle_id": "car_001"},
        },
        status="ok",
        path_a_input_mode="raw_benchmark",
    )

    assert "# Case raw\\_benchmark:car\\_001:raw\\_benchmark" in markdown
    assert "## Claims" in markdown
    assert "raw\\.capacity\\_soh" in markdown
