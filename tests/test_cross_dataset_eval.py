from __future__ import annotations

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "cross_dataset_eval.py"


def load_module():
    spec = spec_from_file_location("cross_dataset_eval_for_tests", SCRIPT)
    module = module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_cross_dataset_display_order_matches_source_benchmark_lineup():
    module = load_module()

    assert module.SOURCE_ALIGNED_CROSS_MODEL_ORDER == [
        "SVR",
        "Random Forest",
        "GPR",
        "CNN",
        "RNN",
        "LSTM",
        "3-Modal ResNet (Lu SOTA)",
        "Multi-modal (Liu SOTA)",
        "XGBoost",
        "SVR (SABER)",
        "Random Forest (SABER)",
        "GB (SABER)",
        "GPR (SABER)",
        "LSTM (SABER)",
        "XGB (SABER)",
    ]


def test_cross_dataset_cli_defaults_to_full_target_scope(tmp_path: Path):
    module = load_module()

    args = module.parse_args(
        [
            "--lu-data-dir",
            str(tmp_path / "lu_data"),
            "--lu-label-csv",
            str(tmp_path / "labels.csv"),
            "--liu-csv",
            str(tmp_path / "vin93.csv"),
        ]
    )

    assert args.cross_max_segments is None
    assert args.export_full_cross_audits is False


def test_extract_liu_segments_keeps_all_eligible_segments_when_uncapped(tmp_path: Path):
    module = load_module()

    rows = []
    for base_time in (1_000, 2_000):
        for i in range(25):
            rows.append(
                {
                    "chargestatus": 1,
                    "terminaltime": base_time + i,
                    "soc": 20 + i * 0.2,
                    "totalvoltage": 360 + i * 0.1,
                    "totalcurrent": -25 - i * 0.1,
                    "maxvoltagebattery": 4000 + i,
                    "minvoltagebattery": 3920 + i,
                    "maxtemperaturevalue": 30 + i * 0.02,
                    "mintemperaturevalue": 28 + i * 0.02,
                    "totalodometer": 123456,
                }
            )
    csv_path = tmp_path / "vin93.csv"
    pd.DataFrame(rows).to_csv(csv_path, index=False)

    segments = module.extract_liu_segments(csv_path, max_segments=None, min_rows=20)

    assert len(segments) == 2
