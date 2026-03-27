"""Corruption and missingness injection for robustness evaluation."""
from __future__ import annotations

import numpy as np

# ── Feature classification for the 13 A2A-selected features ──
# (Hybrid = 15 raw + 6 mechanistic; feature selection keeps ~13.)
# Deterministic-only: raw sensor readings that an LLM cannot reason about.
# LLM-eligible numeric: engineered features the LLM can estimate from context.
FEATURE_CLASSES = {
    "deterministic_only": [
        "soc_start", "soc_end", "soc_delta", "odometer_end_km",
        "max_totalcurrent_a", "voltage_span_v", "mean_probe_temp_c",
        "max_cell_imbalance_v",
    ],
    "llm_eligible_numeric": [
        "capacity_decay_rate", "resistance_proxy", "charge_curve_slope",
        "voltage_trend_slope", "voltage_rolling_std",
    ],
}


def inject_corruption(X: np.ndarray, fraction: float = 0.2, seed: int = 42):
    """Add Gaussian noise, outliers, and invalid values to *fraction* of feature entries.

    Returns
    -------
    X_corrupt : np.ndarray  – modified copy of X
    metadata  : dict        – which (sample, feature) indices were affected and how
    """
    rng = np.random.RandomState(seed)
    X_out = X.copy().astype(np.float64)
    n_samples, n_features = X_out.shape
    n_cells = int(round(n_samples * n_features * fraction))

    # Draw random (row, col) positions without replacement
    flat_idx = rng.choice(n_samples * n_features, size=n_cells, replace=False)
    rows = flat_idx // n_features
    cols = flat_idx % n_features

    # Decide corruption type per cell: 50% Gaussian noise, 30% outlier, 20% invalid
    types = rng.choice(["noise", "outlier", "invalid"], size=n_cells, p=[0.5, 0.3, 0.2])

    affected = []
    for k in range(n_cells):
        r, c = int(rows[k]), int(cols[k])
        original = float(X_out[r, c])
        ctype = types[k]

        col_std = max(np.std(X[:, c]), 1e-8)
        if ctype == "noise":
            X_out[r, c] += rng.normal(0, col_std * 0.5)
        elif ctype == "outlier":
            X_out[r, c] += rng.choice([-1, 1]) * col_std * 5
        else:  # invalid
            X_out[r, c] = rng.choice([-999.0, np.inf, -np.inf])

        affected.append({
            "row": r, "col": c,
            "original": original,
            "corrupted": float(X_out[r, c]) if np.isfinite(X_out[r, c]) else str(X_out[r, c]),
            "type": ctype,
        })

    # Replace inf/-inf with NaN so downstream models don't crash on inf
    X_out[~np.isfinite(X_out)] = np.nan

    metadata = {
        "fraction": fraction,
        "seed": seed,
        "n_cells_affected": n_cells,
        "n_samples": n_samples,
        "n_features": n_features,
        "affected": affected,
    }
    return X_out, metadata


def inject_missingness(
    X: np.ndarray,
    fraction: float = 0.2,
    seed: int = 42,
    ensure_llm_eligible: bool = False,
    feature_names: list[str] | None = None,
    existing_mask: np.ndarray | None = None,
):
    """Set *fraction* of feature values to NaN (Missing Completely At Random).

    Parameters
    ----------
    X                  : feature matrix
    fraction           : fraction of total cells to mask
    seed               : random seed
    ensure_llm_eligible: when True (Scenario D), ensure at least 30 % of masked
                         cells fall on ``llm_eligible_numeric`` columns so the
                         LLM recovery step has something to work on.
    feature_names      : ordered list of column names (required when
                         *ensure_llm_eligible* is True).
    existing_mask      : if provided, reuse this boolean mask instead of
                         generating a new one.  Allows Scenarios C and D to
                         share the **same** missingness pattern.

    Returns
    -------
    X_missing : np.ndarray  – modified copy with NaN entries
    metadata  : dict        – which (sample, feature) indices were set to NaN
    mask      : np.ndarray  – boolean mask (True = masked/NaN), shape == X.shape
    """
    rng = np.random.RandomState(seed)
    X_out = X.copy().astype(np.float64)
    n_samples, n_features = X_out.shape

    if existing_mask is not None:
        # Reuse a previously-generated mask (same missingness pattern).
        mask = existing_mask.copy()
    else:
        n_cells = int(round(n_samples * n_features * fraction))
        mask = np.zeros((n_samples, n_features), dtype=bool)

        if ensure_llm_eligible and feature_names is not None:
            llm_cols = [i for i, fn in enumerate(feature_names)
                        if fn in FEATURE_CLASSES["llm_eligible_numeric"]]
            if llm_cols:
                # Reserve at least 30 % of masked cells for llm-eligible columns
                n_llm = max(1, int(round(n_cells * 0.30)))
                n_other = n_cells - n_llm

                # Sample llm-eligible positions
                llm_positions = np.array(
                    [(r, c) for r in range(n_samples) for c in llm_cols])
                llm_idx = rng.choice(len(llm_positions), size=min(n_llm, len(llm_positions)),
                                     replace=False)
                for idx in llm_idx:
                    mask[llm_positions[idx][0], llm_positions[idx][1]] = True

                # Sample remaining positions from non-llm columns
                other_positions = np.array(
                    [(r, c) for r in range(n_samples) for c in range(n_features)
                     if c not in llm_cols])
                n_other = min(n_other, len(other_positions))
                other_idx = rng.choice(len(other_positions), size=n_other, replace=False)
                for idx in other_idx:
                    mask[other_positions[idx][0], other_positions[idx][1]] = True
            else:
                # Fallback: no llm columns found, do purely random
                flat_idx = rng.choice(n_samples * n_features, size=n_cells, replace=False)
                mask.flat[flat_idx] = True
        else:
            flat_idx = rng.choice(n_samples * n_features, size=n_cells, replace=False)
            mask.flat[flat_idx] = True

    # Apply mask
    affected = []
    rows, cols = np.where(mask)
    for k in range(len(rows)):
        r, c = int(rows[k]), int(cols[k])
        original = float(X_out[r, c])
        X_out[r, c] = np.nan
        affected.append({"row": r, "col": c, "original": original})

    metadata = {
        "fraction": fraction,
        "seed": seed,
        "n_cells_affected": int(mask.sum()),
        "n_samples": n_samples,
        "n_features": n_features,
        "affected": affected,
    }
    return X_out, metadata, mask
