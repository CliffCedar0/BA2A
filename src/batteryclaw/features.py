from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from .segments import Segment


@dataclass(frozen=True)
class FeatureBundle:
    feature_map_2d: list[list[float]]
    sequence_charge_capacity_1d: list[float]
    sequence_temperature_1d: list[float]
    point_features: dict[str, float]
    modalities_present: dict[str, int | bool]


def extract_feature_bundle(frame: pd.DataFrame, segment: Segment) -> FeatureBundle:
    window = frame.loc[segment.start_index : segment.end_index].reset_index(drop=True)
    sampled = _sample_rows(window, 8)
    feature_map_2d = [row for row in sampled["batteryvoltage"]]

    cumulative_charge: list[float] = []
    running_ah = 0.0
    previous_time = None
    for _, row in window.iterrows():
        terminal_time = float(row["terminaltime"])
        if previous_time is not None:
            delta_hours = max(terminal_time - previous_time, 0.0) / 3600.0
            running_ah += max(float(row["totalcurrent"]), 0.0) * delta_hours
        cumulative_charge.append(round(running_ah, 6))
        previous_time = terminal_time

    mean_temperatures = [_average(row) for row in sampled["probetemperatures"]]
    all_cell_voltages = [value for row in window["batteryvoltage"] for value in row]
    all_probe_temperatures = [value for row in window["probetemperatures"] for value in row]

    mean_cell_v = sum(all_cell_voltages) / len(all_cell_voltages) if all_cell_voltages else 0.0
    voltage_span_v = (max(all_cell_voltages) - min(all_cell_voltages)) if all_cell_voltages else 0.0
    mean_probe_temp = sum(all_probe_temperatures) / len(all_probe_temperatures) if all_probe_temperatures else 0.0
    temp_span = (max(all_probe_temperatures) - min(all_probe_temperatures)) if all_probe_temperatures else 0.0
    non_empty_rows = [row for row in window["batteryvoltage"] if row]
    max_imbalance = max((max(row) - min(row) for row in non_empty_rows), default=0.0)

    point_features = {
        "duration_seconds": segment.duration_seconds,
        "soc_start": float(window.iloc[0]["soc"]),
        "soc_end": float(window.iloc[-1]["soc"]),
        "soc_delta": float(window.iloc[-1]["soc"] - window.iloc[0]["soc"]),
        "odometer_end_km": float(window.iloc[-1]["totalodometer"]),
        "mean_totalcurrent_a": float(window["totalcurrent"].mean()),
        "max_totalcurrent_a": float(window["totalcurrent"].max()),
        "mean_totalvoltage_v": float(window["totalvoltage"].mean()),
        "max_totalvoltage_v": float(window["totalvoltage"].max()),
        "mean_cell_voltage_v": mean_cell_v,
        "voltage_span_v": voltage_span_v,
        "mean_probe_temp_c": mean_probe_temp,
        "temp_span_c": temp_span,
        "max_cell_imbalance_v": max_imbalance,
        "charge_capacity_ah_proxy": cumulative_charge[-1],
    }

    return FeatureBundle(
        feature_map_2d=feature_map_2d,
        sequence_charge_capacity_1d=cumulative_charge,
        sequence_temperature_1d=mean_temperatures,
        point_features=point_features,
        modalities_present={
            "feature_map_2d": bool(feature_map_2d),
            "sequence_count": 2,
            "point_feature_count": 15,
        },
    )


def _sample_rows(frame: pd.DataFrame, count: int) -> pd.DataFrame:
    if len(frame) <= count:
        return frame
    indices = sorted({round(i * (len(frame) - 1) / (count - 1)) for i in range(count)})
    return frame.iloc[indices].reset_index(drop=True)


def _average(values: list[float]) -> float:
    return round(sum(values) / len(values), 6) if values else 0.0
