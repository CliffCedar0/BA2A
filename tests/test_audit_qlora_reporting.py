from __future__ import annotations

from batteryclaw.audit_qlora.experiment import liu_vin93_windows
from batteryclaw.audit_qlora.reporting import build_final_report, liu_report_blocks


def test_liu_vin93_windows_are_fixed_and_descriptive_only() -> None:
    windows = liu_vin93_windows()

    assert [window["start"] for window in windows] == list(range(0, 320, 10))
    assert len(windows) == 32
    assert windows[-1]["start"] == 310
    assert windows[-1]["end"] == 319


def test_liu_report_blocks_are_1_11_12_21_22_32() -> None:
    blocks = liu_report_blocks()

    assert blocks == [(1, 11), (12, 21), (22, 32)]


def test_final_report_contains_efficiency_and_success_criteria() -> None:
    report = build_final_report(
        {
            "selected_checkpoints": {"clean": 492, "cfmut": 738},
            "adapter_sizes_mib": {"clean": 42.0, "cfmut": 44.0},
            "primary_metrics": {"clean_vs_base_delta": 0.1},
            "liu_descriptive_only": True,
            "success_criteria": {"lightweight_adapter": True, "quality_gate": False},
        }
    )

    assert "Selected checkpoints" in report
    assert "Efficiency audit" in report
    assert "Success criteria" in report
    assert "Liu vin93 is descriptive only" in report
