from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


DEFAULT_VOLTAGE_WINDOW = (3.90, 4.05)


@dataclass(frozen=True)
class Segment:
    start_index: int
    end_index: int
    soc_start: float
    soc_end: float
    duration_seconds: float
    voltage_min: float
    voltage_max: float
    quality_flags: list[str]


def find_candidate_segments(
    frame: pd.DataFrame,
    *,
    min_current: float = 1.0,
    max_gap_seconds: float = 600.0,
    voltage_window: tuple[float, float] = DEFAULT_VOLTAGE_WINDOW,
    strict: bool = True,
) -> list[Segment]:
    charging_mask = frame["totalcurrent"] > min_current
    charging_rows = frame[charging_mask]
    if charging_rows.empty:
        return []

    candidates: list[Segment] = []
    current_start = None
    previous_terminal_time = None
    previous_index = None

    for index, row in charging_rows.iterrows():
        terminal_time = float(row["terminaltime"])
        if (
            current_start is None
            or previous_terminal_time is None
            or terminal_time - previous_terminal_time > max_gap_seconds
            or previous_index is None
            or index != previous_index + 1
        ):
            if current_start is not None and previous_index is not None:
                candidate = _build_segment(frame, current_start, previous_index, voltage_window, strict=strict)
                if candidate:
                    candidates.append(candidate)
            current_start = index

        previous_terminal_time = terminal_time
        previous_index = index

    if current_start is not None and previous_index is not None:
        candidate = _build_segment(frame, current_start, previous_index, voltage_window, strict=strict)
        if candidate:
            candidates.append(candidate)

    return candidates


def diagnose_segment_failure(
    frame: pd.DataFrame,
    *,
    min_current: float = 1.0,
    voltage_window: tuple[float, float] = DEFAULT_VOLTAGE_WINDOW,
) -> list[str]:
    charging_rows = frame[frame["totalcurrent"] > min_current]
    if charging_rows.empty:
        return ["charging_segment_missing"]

    all_battery_values = [value for row in charging_rows["batteryvoltage"] for value in row]
    flags: list[str] = []
    if not all_battery_values:
        flags.append("battery_sequence_missing")
        return flags

    if min(all_battery_values) > voltage_window[0] or max(all_battery_values) < voltage_window[1]:
        flags.append("voltage_window_missing")
    if float(charging_rows["soc"].max()) < 95:
        flags.append("full_charge_missing")
    return flags or ["segment_quality_insufficient"]


def _build_segment(
    frame: pd.DataFrame,
    start_index: int,
    end_index: int,
    voltage_window: tuple[float, float],
    *,
    strict: bool = True,
) -> Segment | None:
    window = frame.loc[start_index:end_index]
    if len(window) < 3:
        return None

    battery_values = [value for row in window["batteryvoltage"] for value in row]
    if not battery_values:
        return None

    voltage_min = min(battery_values)
    voltage_max = max(battery_values)
    soc_start = float(window.iloc[0]["soc"])
    soc_end = float(window.iloc[-1]["soc"])
    quality_flags: list[str] = []

    if voltage_min > voltage_window[0] or voltage_max < voltage_window[1]:
        quality_flags.append("voltage_window_missing")
    if soc_end < 95:
        quality_flags.append("full_charge_missing")

    if strict and quality_flags:
        return None

    return Segment(
        start_index=start_index,
        end_index=end_index,
        soc_start=soc_start,
        soc_end=soc_end,
        duration_seconds=float(window.iloc[-1]["terminaltime"] - window.iloc[0]["terminaltime"]),
        voltage_min=voltage_min,
        voltage_max=voltage_max,
        quality_flags=quality_flags,
    )
