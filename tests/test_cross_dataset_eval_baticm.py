from __future__ import annotations

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "cross_dataset_eval_baticm.py"


def load_module():
    spec = spec_from_file_location("cross_dataset_eval_baticm_for_tests", SCRIPT)
    module = module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _build_segment_rows(
    *,
    start_ts: str,
    n_rows: int,
    soc_step: float = 0.1,
    inject_bad_soc_jump: bool = False,
) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    start = pd.Timestamp(start_ts)
    for i in range(n_rows):
        soc = 20.0 + i * soc_step
        if inject_bad_soc_jump and i == 60:
            soc += 3.0
        rows.append(
            {
                "number": i + 1,
                "record_time": (start + pd.Timedelta(seconds=5 * i)).isoformat(),
                "soc": soc,
                "pack_voltage": 340.0 + i * 0.2,
                "charge_current": -(28.0 + i * 0.02),
                "max_cell_voltage": 3.92 + i * 0.0005,
                "min_cell_voltage": 3.84 + i * 0.0005,
                "max_temperature": 31.0 + i * 0.01,
                "min_temperature": 27.0 + i * 0.01,
                "available_energy": 40.0,
                "available_capacity": 120.0,
            }
        )
    return rows


def test_baticm_segment_extraction_filters_short_and_bad_soc_segments(tmp_path: Path):
    module = load_module()

    rows: list[dict[str, object]] = []
    rows.extend(_build_segment_rows(start_ts="2024-01-01T00:00:00", n_rows=105))
    rows.extend(_build_segment_rows(start_ts="2024-01-01T01:00:00", n_rows=80))
    rows.extend(
        _build_segment_rows(
            start_ts="2024-01-01T02:00:00",
            n_rows=110,
            inject_bad_soc_jump=True,
        )
    )
    csv_path = tmp_path / "car001.csv"
    pd.DataFrame(rows).to_csv(csv_path, index=False)

    frame = module.load_baticm_vehicle_csv(csv_path)
    segments = module.extract_baticm_segments_from_frame(frame, vehicle_id="car001")

    assert len(segments) == 1
    assert len(segments[0]) == 105


def test_baticm_feature_extraction_matches_source_feature_space():
    module = load_module()
    frame = pd.DataFrame(_build_segment_rows(start_ts="2024-01-01T00:00:00", n_rows=120))

    features, metadata = module.extract_baticm_features(
        frame,
        vehicle_id="car001",
        odometer_end_km=123456.0,
    )

    assert len(features) == 21
    assert metadata["vehicle_id"] == "car001"
    assert metadata["mileage_km"] == 123456.0
    assert metadata["mileage_imputed"] is True


def test_baticm_segment_conversion_to_liu_format_has_required_columns():
    module = load_module()
    frame = pd.DataFrame(_build_segment_rows(start_ts="2024-01-01T00:00:00", n_rows=120))

    converted = module.baticm_segment_to_liu_df(
        frame,
        odometer_end_km=123456.0,
    )

    assert list(converted.columns) == [
        "terminaltime",
        "soc",
        "speed",
        "totalodometer",
        "chargestatus",
        "totalvoltage",
        "totalcurrent",
        "minvoltagebattery",
        "maxvoltagebattery",
        "mintemperaturevalue",
        "maxtemperaturevalue",
        "batteryvoltage",
        "probetemperatures",
    ]
    assert converted.loc[0, "totalodometer"] == 123456.0
    assert "~" in converted.loc[0, "batteryvoltage"]
    assert "~" in converted.loc[0, "probetemperatures"]


def test_baticm_sampling_caps_segments_per_vehicle():
    module = load_module()
    records = [
        {"vehicle_id": "car001", "segment_id": f"car001_seg{i:04d}"}
        for i in range(250)
    ] + [
        {"vehicle_id": "car002", "segment_id": f"car002_seg{i:04d}"}
        for i in range(90)
    ]

    sampled = module.sample_target_segments(records, sample_limit=1000, per_vehicle_cap=200, seed=42)

    assert len(sampled) == 290
    assert sum(1 for row in sampled if row["vehicle_id"] == "car001") == 200
    assert sum(1 for row in sampled if row["vehicle_id"] == "car002") == 90


def test_baticm_display_order_matches_source_benchmark_lineup():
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
