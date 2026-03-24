"""Convert BatICM pkl dataset to Liu-format CSV files for BatteryClaw.

Usage:
    python scripts/convert_pkl_to_liu.py <pkl_data_dir> <label_csv> <output_dir> [--max-segments N]

Each pkl → one Liu-format CSV with columns matching the BatteryClaw input contract.
"""
from __future__ import annotations

import argparse
import glob
import os
import pickle
from pathlib import Path

import numpy as np
import pandas as pd

BMS_COLUMNS = [
    "V_pack",       # per-cell average voltage (V)
    "I_charge",     # charging current (A, negative = charging)
    "SOC",          # state of charge (%)
    "V_cell_max",   # max cell voltage (V)
    "V_cell_min",   # min cell voltage (V)
    "T_max",        # max temperature (°C)
    "T_min",        # min temperature (°C)
    "record_time",  # sampling time from segment start (s)
]

# Assume 22-cell pack (common for the dataset's ~3.8V per-cell × 22 ≈ 83.6V pack)
ASSUMED_CELL_COUNT = 22
ASSUMED_PROBE_COUNT = 4


def load_one_pkl(filepath: str) -> tuple[np.ndarray, dict]:
    with open(filepath, "rb") as fp:
        objs = []
        try:
            while True:
                objs.append(pickle.load(fp))
        except EOFError:
            pass
    arr = objs[3][0]       # shape (128, 8)
    meta = dict(objs[3][1])
    return arr, meta


def pkl_to_liu_df(arr: np.ndarray, meta: dict) -> pd.DataFrame:
    """Convert a single pkl segment to Liu-format DataFrame."""
    n_rows = arr.shape[0]

    # Map columns
    v_pack_per_cell = arr[:, 0]  # per-cell average voltage
    i_charge = arr[:, 1]         # negative = charging in
    soc = arr[:, 2]
    v_cell_max = arr[:, 3]
    v_cell_min = arr[:, 4]
    t_max = arr[:, 5]
    t_min = arr[:, 6]
    record_time = arr[:, 7]

    # Reconstruct pack voltage from per-cell average
    total_voltage = v_pack_per_cell * ASSUMED_CELL_COUNT

    # Current: dataset uses negative for charging; Liu uses positive for charging
    total_current = np.abs(i_charge)

    # chargestatus: 1 if charging (current > 0.5A after abs)
    charge_status = (total_current > 0.5).astype(int)

    # Synthesize per-cell voltage sequence (spread around V_pack using max/min)
    # Create 4 synthetic cells: min, mid-low, mid-high, max
    battery_voltage_seqs = []
    for i in range(n_rows):
        v_min = v_cell_min[i]
        v_max = v_cell_max[i]
        v_mid = v_pack_per_cell[i]
        cells = [
            round(v_min, 4),
            round(v_mid - (v_max - v_min) * 0.15, 4),
            round(v_mid + (v_max - v_min) * 0.15, 4),
            round(v_max, 4),
        ]
        battery_voltage_seqs.append("~".join(str(c) for c in cells))

    # Synthesize probe temperatures (spread between T_min and T_max)
    probe_temp_seqs = []
    for i in range(n_rows):
        t_lo = t_min[i]
        t_hi = t_max[i]
        probes = [
            round(t_lo, 1),
            round(t_lo + (t_hi - t_lo) * 0.33, 1),
            round(t_lo + (t_hi - t_lo) * 0.67, 1),
            round(t_hi, 1),
        ]
        probe_temp_seqs.append("~".join(str(p) for p in probes))

    df = pd.DataFrame({
        "terminaltime": record_time,
        "soc": np.round(soc, 2),
        "speed": np.zeros(n_rows),  # not available in dataset
        "totalodometer": np.full(n_rows, meta.get("mileage", 0)),
        "chargestatus": charge_status,
        "totalvoltage": np.round(total_voltage, 4),
        "totalcurrent": np.round(total_current, 4),
        "minvoltagebattery": np.round(v_cell_min, 4),
        "maxvoltagebattery": np.round(v_cell_max, 4),
        "mintemperaturevalue": np.round(t_min, 2),
        "maxtemperaturevalue": np.round(t_max, 2),
        "batteryvoltage": battery_voltage_seqs,
        "probetemperatures": probe_temp_seqs,
    })
    return df


def main():
    parser = argparse.ArgumentParser(description="Convert BatICM pkl to Liu CSV")
    parser.add_argument("pkl_data_dir", type=Path)
    parser.add_argument("label_csv", type=Path)
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("--max-segments", type=int, default=1000)
    args = parser.parse_args()

    args.output_dir.mkdir(parents=True, exist_ok=True)

    # Load labels
    labels = pd.read_csv(args.label_csv, usecols=["car", "label"])
    label_map = dict(zip(labels["car"], labels["label"]))

    # Find pkl files
    pkl_files = sorted(
        glob.glob(str(args.pkl_data_dir / "*.pkl")),
        key=lambda x: int(Path(x).stem),
    )
    pkl_files = pkl_files[: args.max_segments]
    print(f"Converting {len(pkl_files)} segments...")

    converted = 0
    vehicles_seen = set()
    for fpath in pkl_files:
        arr, meta = load_one_pkl(fpath)
        car_id = meta["car"]
        seg_id = meta["charge_segment"]
        vehicles_seen.add(car_id)

        df = pkl_to_liu_df(arr, meta)

        # Write per-segment CSV
        filename = f"car{int(car_id):03d}_seg{int(seg_id):04d}.csv"
        df.to_csv(args.output_dir / filename, index=True, index_label="index")
        converted += 1

    # Write label mapping
    label_out = args.output_dir / "labels.csv"
    pd.DataFrame([
        {"vehicle_file": f"car{int(car):03d}", "label": label_map.get(car, -1)}
        for car in sorted(vehicles_seen)
    ]).to_csv(label_out, index=False)

    print(f"Done: {converted} segments from {len(vehicles_seen)} vehicles → {args.output_dir}")


if __name__ == "__main__":
    main()
