from __future__ import annotations

from pathlib import Path
from typing import Iterable

import pandas as pd


REQUIRED_COLUMNS = [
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

_ALIASES = {
    "terminal_time": "terminaltime",
    "total_odometer": "totalodometer",
    "charge_status": "chargestatus",
    "total_voltage": "totalvoltage",
    "total_current": "totalcurrent",
    "min_voltage_battery": "minvoltagebattery",
    "max_voltage_battery": "maxvoltagebattery",
    "min_temperature_value": "mintemperaturevalue",
    "max_temperature_value": "maxtemperaturevalue",
    "battery_voltage": "batteryvoltage",
    "probe_temperatures": "probetemperatures",
}


def load_liu_csv(path: str | Path) -> pd.DataFrame:
    source = Path(path)
    frame = pd.read_csv(source, encoding="utf-8-sig")
    frame.columns = [_normalize_column_name(column) for column in frame.columns]
    frame = _drop_index_columns(frame)
    missing = [column for column in REQUIRED_COLUMNS if column not in frame.columns]
    if missing:
        raise ValueError(f"Missing required columns: {', '.join(missing)}")

    for column in REQUIRED_COLUMNS:
        if column in {"batteryvoltage", "probetemperatures"}:
            frame[column] = frame[column].apply(_parse_sequence)
        else:
            frame[column] = pd.to_numeric(frame[column], errors="coerce")

    frame.attrs["source_file"] = str(source.resolve())
    return frame


def validate_sequence_consistency(frame: pd.DataFrame) -> list[str]:
    quality_flags: list[str] = []
    battery_lengths = _non_zero_lengths(frame["batteryvoltage"])
    probe_lengths = _non_zero_lengths(frame["probetemperatures"])

    if len(battery_lengths) > 1:
        quality_flags.append("battery_sequence_length_mismatch")
    if len(probe_lengths) > 1:
        quality_flags.append("probe_sequence_length_mismatch")
    if not battery_lengths:
        quality_flags.append("battery_sequence_missing")
    if not probe_lengths:
        quality_flags.append("probe_sequence_missing")
    return quality_flags


def _normalize_column_name(name: object) -> str:
    normalized = str(name).strip().lower().replace(" ", "_")
    return _ALIASES.get(normalized, normalized)


def _drop_index_columns(frame: pd.DataFrame) -> pd.DataFrame:
    candidates = [
        column
        for column in frame.columns
        if column in {"", "unnamed:_0", "unnamed:0", "index"} or column.startswith("unnamed:")
    ]
    if candidates:
        return frame.drop(columns=candidates)
    return frame


def _parse_sequence(value: object) -> list[float]:
    if pd.isna(value):
        return []
    items = [item.strip() for item in str(value).split("~") if item.strip()]
    return [float(item) for item in items]


def _non_zero_lengths(values: Iterable[list[float]]) -> set[int]:
    return {len(value) for value in values if value}
