from __future__ import annotations

import pickle
from pathlib import Path
from typing import Any

import numpy as np


FEATURE_NAMES_RAW = [
    "duration_seconds",
    "soc_start",
    "soc_end",
    "soc_delta",
    "odometer_end_km",
    "mean_totalcurrent_a",
    "max_totalcurrent_a",
    "mean_totalvoltage_v",
    "max_totalvoltage_v",
    "mean_cell_voltage_v",
    "voltage_span_v",
    "mean_probe_temp_c",
    "temp_span_c",
    "max_cell_imbalance_v",
    "charge_capacity_ah_proxy",
]

MECH_FEATURE_NAMES = [
    "capacity_decay_rate",
    "resistance_proxy",
    "charge_curve_slope",
    "voltage_trend_slope",
    "voltage_rolling_std",
    "ic_peak_height",
]

FEATURE_NAMES_SABER = FEATURE_NAMES_RAW + MECH_FEATURE_NAMES


def load_lu_pkl(path: Path) -> tuple[np.ndarray, dict[str, Any]]:
    objects = []
    with path.open("rb") as stream:
        while True:
            try:
                objects.append(pickle.load(stream))
            except EOFError:
                break
    if len(objects) < 4:
        raise ValueError(f"{path} contains fewer than four pickle objects")
    arr, meta = objects[3]
    return np.asarray(arr, dtype=float), dict(meta)


def extract_raw_features(arr: np.ndarray, meta: dict[str, Any]) -> np.ndarray:
    soc = arr[:, 2]
    v_pack = arr[:, 0]
    v_max = arr[:, 3]
    v_min = arr[:, 4]
    i_charge = np.abs(arr[:, 1])
    t_max = arr[:, 5]
    t_min = arr[:, 6]
    record_time = arr[:, 7]
    dt = np.diff(record_time)
    charge_ah = float(i_charge[:-1].dot(dt) / 3600)

    return np.array(
        [
            float(record_time[-1] - record_time[0]),
            float(soc[0]),
            float(soc[-1]),
            float(soc[-1] - soc[0]),
            float(meta.get("mileage", 0)),
            float(i_charge.mean()),
            float(i_charge.max()),
            float(v_pack.mean() * 22),
            float(v_pack.max() * 22),
            float(v_pack.mean()),
            float(v_max.max() - v_min.min()),
            float((t_max + t_min).mean() / 2),
            float(t_max.max() - t_min.min()),
            float((v_max - v_min).max()),
            charge_ah,
        ],
        dtype=float,
    )


def extract_saber_features(
    arr: np.ndarray,
    meta: dict[str, Any],
) -> tuple[np.ndarray, dict[str, float | str], dict[str, np.ndarray]]:
    soc = arr[:, 2].copy()
    v_pack = arr[:, 0].copy()
    v_max = arr[:, 3].copy()
    v_min = arr[:, 4].copy()
    i_charge = np.abs(arr[:, 1].copy())
    t_max = arr[:, 5].copy()
    t_min = arr[:, 6].copy()
    record_time = arr[:, 7].copy()

    for signal in [v_pack, v_max, v_min, i_charge, t_max, t_min]:
        mu = signal.mean()
        sigma = signal.std()
        if sigma > 0:
            mask = np.abs(signal - mu) > 3 * sigma
            if mask.any():
                signal[mask] = mu

    for signal in [v_pack, v_max, v_min]:
        zeros = signal < 0.1
        if zeros.any() and not zeros.all():
            good = ~zeros
            signal[zeros] = np.interp(
                np.where(zeros)[0],
                np.where(good)[0],
                signal[good],
            )

    t_ref = 25.0
    t_actual = float((t_max + t_min).mean() / 2)
    temp_compensation = 1.0 + 0.005 * (t_ref - t_actual)

    soc_range = float(soc[-1] - soc[0])
    soc_ref_range = 60.0
    soc_coverage_factor = min(soc_range / soc_ref_range, 1.0) if soc_range > 0 else 0.5

    nominal_capacity = 50.0
    c_rate = float(i_charge.mean()) / nominal_capacity if nominal_capacity > 0 else 0.5
    c_rate_ref = 0.5
    crate_compensation = 1.0 + 0.02 * (c_rate_ref - min(c_rate, 3.0))

    dt = np.diff(record_time)
    raw_charge_ah = float(i_charge[:-1].dot(dt) / 3600)
    compensated_charge_ah = raw_charge_ah * temp_compensation * crate_compensation
    raw_imbalance = float((v_max - v_min).max())
    compensated_imbalance = raw_imbalance * temp_compensation

    base_features = [
        float(record_time[-1] - record_time[0]),
        float(soc[0]),
        float(soc[-1]),
        float(soc[-1] - soc[0]),
        float(meta.get("mileage", 0)),
        float(i_charge.mean()) * crate_compensation,
        float(i_charge.max()) * crate_compensation,
        float(v_pack.mean() * 22),
        float(v_pack.max() * 22),
        float(v_pack.mean()),
        float(v_max.max() - v_min.min()) * temp_compensation,
        t_actual,
        float(t_max.max() - t_min.min()),
        compensated_imbalance,
        compensated_charge_ah,
    ]

    mileage = float(meta.get("mileage", 1))
    capacity_decay_rate = compensated_charge_ah / max(mileage / 10000, 0.1)
    mean_i = float(i_charge.mean()) if i_charge.mean() > 0.1 else 0.1
    resistance_proxy = compensated_imbalance / mean_i
    v_range = float(v_pack[-1] - v_pack[0])
    charge_curve_slope = v_range / max(abs(soc_range), 0.1)

    n_windows = 4
    wsize = max(len(v_pack) // n_windows, 1)
    window_means = [
        float(v_pack[i * wsize : min((i + 1) * wsize, len(v_pack))].mean())
        for i in range(n_windows)
        if len(v_pack[i * wsize : min((i + 1) * wsize, len(v_pack))]) > 0
    ]
    if len(window_means) >= 2:
        voltage_trend_slope = float(np.polyfit(range(len(window_means)), window_means, 1)[0])
    else:
        voltage_trend_slope = 0.0
    voltage_rolling_std = float(np.std(window_means))

    dv = np.diff(v_pack)
    dq = np.abs(np.diff(i_charge[:-1] * dt / 3600)) if len(dt) > 1 else np.array([0.0])
    safe_dv = np.where(np.abs(dv[: len(dq)]) > 1e-6, dv[: len(dq)], 1e-6)
    ic_curve = dq / np.abs(safe_dv)
    ic_peak_height = float(np.percentile(ic_curve, 95)) if len(ic_curve) > 0 else 0.0
    ic_peak_height = min(ic_peak_height, 100.0)

    protocol_meta = {
        "temp_compensation": round(temp_compensation, 4),
        "crate_compensation": round(crate_compensation, 4),
        "soc_coverage_factor": round(soc_coverage_factor, 4),
        "protocol_id": "CC-CV_25C_20-80SOC",
        "raw_charge_ah": round(raw_charge_ah, 4),
        "compensated_charge_ah": round(compensated_charge_ah, 4),
        "c_rate_actual": round(c_rate, 4),
    }
    raw_arrays = {
        "v_pack": v_pack,
        "i_charge": i_charge,
        "soc": soc,
        "v_max": v_max,
        "v_min": v_min,
        "t_max": t_max,
        "t_min": t_min,
        "record_time": record_time,
        "dt": dt,
    }
    return (
        np.array(base_features + [
            capacity_decay_rate,
            resistance_proxy,
            charge_curve_slope,
            voltage_trend_slope,
            voltage_rolling_std,
            ic_peak_height,
        ], dtype=float),
        protocol_meta,
        raw_arrays,
    )
