"""MMD-based domain shift detection and OT-based domain alignment.

Paper contribution — Layer 3: Domain-Aware Epistemic Inflation (DAEI) module.

Addresses the core generalization weakness of static source-domain training:
when SABER is deployed on a target dataset with a different feature distribution
(different cell chemistry, vehicle fleet, operating conditions), the epistemic
uncertainty is systematically underestimated and the credibility score does not
reflect the domain gap.

This module provides:
  1. ``analyze_domain_shift``  — compute population-level MMD² between source and
     target feature matrices (requires NumPy; called at dataset level in scripts).
  2. ``inflation_factor_from_mmd`` — pure-Python scalar function used inside
     ``computation_agent.py`` to inflate epistemic uncertainty (DAEI mechanism).
  3. ``mmd_credibility_score``  — pure-Python scalar function used inside
     ``credibility.py`` to penalise the perception stage under domain shift.
  4. ``ot_align`` — Optimal Transport (Wasserstein) domain alignment: maps target
     features to source distribution using the Sinkhorn transport plan
     (Flamary et al. 2021, POT library). Primary alignment method.
  5. ``ot_mmd_improvement`` — report MMD before and after OT alignment.
  6. ``coral_align`` — CORAL (Correlation Alignment, Sun & Saenko 2016)
     domain alignment as comparison baseline against OT.

MMD formula (RBF kernel, unbiased estimator):
    MMD²(S,T) = E[k(x,x')] − 2·E[k(x,y)] + E[k(y,y')]
    k(a,b)    = exp(−‖a−b‖² / 2σ²)

OT alignment (Sinkhorn, entropic regularisation):
    T* = argmin_T  <T, C>_F + ε · H(T)
    C_ij = ‖x_i − y_j‖²  (squared Euclidean cost)
    Aligned target = T* applied as a weighted barycentric map from target → source.

Bandwidth σ is chosen via the median heuristic on the combined dataset
(standard practice, cf. Gretton et al. 2012).
"""
from __future__ import annotations

import math
from dataclasses import dataclass

# ---------------------------------------------------------------------------
# Hyper-parameters (tunable; documented here so they are easy to cite)
# ---------------------------------------------------------------------------

#: Epistemic inflation: epistemic_inflated = epistemic_base × (1 + α × mmd_distance)
_INFLATION_ALPHA: float = 1.5

#: MMD distance at which mmd_credibility_score reaches 0.0
_MMD_CREDIBILITY_CAP: float = 0.80

#: Sub-sample limit for bandwidth/kernel estimation (prevents O(n²) blow-up)
_MMD_SUBSAMPLE: int = 512

#: Alert-level breakpoints (exclusive upper bounds except "severe")
_ALERT_THRESHOLDS: tuple[tuple[float, str], ...] = (
    (0.10, "none"),
    (0.30, "mild"),
    (0.60, "moderate"),
    (math.inf, "severe"),
)


# ---------------------------------------------------------------------------
# Public dataclass
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class DomainShiftResult:
    """Result of a population-level MMD domain shift analysis.

    Attributes
    ----------
    mmd_squared : float
        MMD² value (≥ 0).  Small values indicate similar distributions.
    mmd_distance : float
        sqrt(mmd_squared).  Easier to threshold than the squared value.
    sigma : float
        RBF bandwidth used (median heuristic).
    n_source : int
        Number of source (training) samples used.
    n_target : int
        Number of target samples used.
    per_feature_shift : list[float]
        Mean absolute z-score shift per feature dimension.
    alert_level : str
        One of ``"none"``, ``"mild"``, ``"moderate"``, ``"severe"``.
    uncertainty_inflation : float
        Multiplicative factor for epistemic uncertainty (≥ 1.0).
    """

    mmd_squared: float
    mmd_distance: float
    sigma: float
    n_source: int
    n_target: int
    per_feature_shift: list[float]
    alert_level: str
    uncertainty_inflation: float

    def to_dict(self) -> dict[str, object]:
        return {
            "mmd_squared": self.mmd_squared,
            "mmd_distance": self.mmd_distance,
            "sigma": self.sigma,
            "n_source": self.n_source,
            "n_target": self.n_target,
            "per_feature_shift": self.per_feature_shift,
            "alert_level": self.alert_level,
            "uncertainty_inflation": self.uncertainty_inflation,
        }


# ---------------------------------------------------------------------------
# Pure-Python scalar utilities (no NumPy dependency)
# ---------------------------------------------------------------------------

def inflation_factor_from_mmd(
    mmd_distance: float,
    alpha: float = _INFLATION_ALPHA,
) -> float:
    """Multiplicative inflation factor for epistemic uncertainty under domain shift.

    Usage in computation_agent::

        epistemic_inflated = epistemic_base * inflation_factor_from_mmd(mmd_distance)

    Returns 1.0 (no inflation) when mmd_distance ≤ 0.
    """
    return round(1.0 + alpha * max(0.0, float(mmd_distance)), 4)


def mmd_credibility_score(
    mmd_distance: float,
    cap: float = _MMD_CREDIBILITY_CAP,
) -> float:
    """Convert MMD distance to a [0, 1] credibility subscore.

    Linear decay from 1.0 (identical distributions) to 0.0 at *cap*.
    Used as the ``mmd_domain_alignment`` subscore in ``_perception_credibility``.
    """
    return round(max(0.0, 1.0 - float(mmd_distance) / float(cap)), 4)


def _alert_level(mmd_distance: float) -> str:
    for threshold, label in _ALERT_THRESHOLDS:
        if mmd_distance < threshold:
            return label
    return "severe"  # unreachable, but satisfies type checker


# ---------------------------------------------------------------------------
# NumPy-based population-level MMD (called from scripts, not the core package)
# ---------------------------------------------------------------------------

def analyze_domain_shift(
    source_features: "np.ndarray",
    target_features: "np.ndarray",
    sigma: float | None = None,
) -> DomainShiftResult:
    """Compute population-level MMD between source and target feature matrices.

    Both matrices must already be **standardized** (zero mean, unit variance)
    using source statistics so that feature scales are comparable.

    Parameters
    ----------
    source_features : array-like of shape ``(n_source, d)``
        Standardized training-domain features.
    target_features : array-like of shape ``(n_target, d)``
        Standardized test/target-domain features.
    sigma : float, optional
        RBF bandwidth.  If ``None``, the median heuristic is used on the
        combined sub-sampled data.

    Returns
    -------
    DomainShiftResult
    """
    import numpy as np  # deferred so the module is importable without NumPy

    S = np.asarray(source_features, dtype=np.float64)
    T = np.asarray(target_features, dtype=np.float64)
    n_s, n_t = len(S), len(T)

    # Sub-sample for bandwidth estimation and kernel evaluation
    rng = np.random.RandomState(42)
    S_sub = S[rng.choice(n_s, min(n_s, _MMD_SUBSAMPLE), replace=False)]
    T_sub = T[rng.choice(n_t, min(n_t, _MMD_SUBSAMPLE), replace=False)]

    # --- Median-heuristic bandwidth ---
    if sigma is None:
        combined = np.vstack([S_sub, T_sub])
        c_sq = (combined ** 2).sum(axis=1)
        sq_dists = c_sq[:, None] + c_sq[None, :] - 2.0 * (combined @ combined.T)
        sq_dists = np.maximum(sq_dists, 0.0)
        positive = sq_dists[sq_dists > 1e-12]
        median_sq = float(np.median(positive)) if len(positive) > 0 else 1.0
        sigma = max(math.sqrt(median_sq), 1e-3)

    sigma_sq = sigma ** 2

    # --- Vectorised RBF kernel mean E[k(X, Y)] ---
    def _rbf_mean(X: "np.ndarray", Y: "np.ndarray") -> float:
        xsq = (X ** 2).sum(axis=1)
        ysq = (Y ** 2).sum(axis=1)
        sq_d = xsq[:, None] + ysq[None, :] - 2.0 * (X @ Y.T)
        sq_d = np.maximum(sq_d, 0.0)
        return float(np.exp(-sq_d / (2.0 * sigma_sq)).mean())

    k_ss = _rbf_mean(S_sub, S_sub)
    k_tt = _rbf_mean(T_sub, T_sub)
    k_st = _rbf_mean(S_sub, T_sub)

    mmd_sq = max(0.0, k_ss - 2.0 * k_st + k_tt)
    mmd_dist = math.sqrt(mmd_sq)

    # --- Per-feature mean absolute shift (in input units) ---
    # S and T are already standardized by source stats, so their means are already
    # in z-score units.  Report |tgt_mean - src_mean| directly; re-dividing by
    # S.std() would double-standardize and produce inflated values when source
    # std is near 1e-6 (near-constant features).
    src_mean = S.mean(axis=0)
    tgt_mean = T.mean(axis=0)
    per_feat = np.abs(tgt_mean - src_mean).tolist()

    return DomainShiftResult(
        mmd_squared=round(mmd_sq, 6),
        mmd_distance=round(mmd_dist, 6),
        sigma=round(sigma, 6),
        n_source=n_s,
        n_target=n_t,
        per_feature_shift=[round(float(v), 4) for v in per_feat],
        alert_level=_alert_level(mmd_dist),
        uncertainty_inflation=inflation_factor_from_mmd(mmd_dist),
    )


# ---------------------------------------------------------------------------
# Optimal Transport alignment (paper contribution C2 — replaces CORAL)
# ---------------------------------------------------------------------------

def ot_align(
    source: "np.ndarray",
    target: "np.ndarray",
    reg: float = 0.1,
    subsample: int = 512,
    random_state: int = 42,
) -> "np.ndarray":
    """Optimal Transport domain alignment via Sinkhorn barycentric mapping.

    Maps target features into the source distribution using the entropic
    regularised Wasserstein transport plan (Sinkhorn algorithm).  Unlike CORAL
    which only matches second-order statistics, OT minimises the full Wasserstein-2
    distance between the distributions, providing a tighter alignment guarantee.

    Algorithm (Flamary et al. 2021, POT library):
        1. Sub-sample source and target for tractable transport plan estimation.
        2. Build squared-Euclidean cost matrix C ∈ R^{n_s × n_t}.
        3. Solve regularised OT: T* = Sinkhorn(a, b, C, reg).
        4. Apply barycentric mapping: each target point is mapped to a weighted
           combination of source points according to the transport plan row.

    Parameters
    ----------
    source       : array (n_s, d) — standardised source features.
    target       : array (n_t, d) — standardised target features to align.
    reg          : float — Sinkhorn entropic regularisation (default 0.1).
                   Larger values = smoother/faster; smaller = sharper alignment.
    subsample    : int — max points per domain for transport plan (O(n²) cost).
    random_state : int — RNG seed for sub-sampling.

    Returns
    -------
    T_aligned : array (n_t, d) — OT-aligned target features in source space.
    """
    import numpy as np
    import ot as pot  # Python Optimal Transport (POT) library

    S = np.asarray(source, dtype=np.float64)
    T = np.asarray(target, dtype=np.float64)
    rng = np.random.RandomState(random_state)

    # Sub-sample for tractable transport plan estimation
    s_idx = rng.choice(len(S), min(len(S), subsample), replace=False)
    t_idx = rng.choice(len(T), min(len(T), subsample), replace=False)
    S_sub = S[s_idx]
    T_sub = T[t_idx]

    # Uniform marginals
    a = np.ones(len(S_sub)) / len(S_sub)
    b = np.ones(len(T_sub)) / len(T_sub)

    # Squared Euclidean cost matrix
    C = pot.dist(T_sub, S_sub, metric="sqeuclidean")
    C = C / (C.max() + 1e-12)  # normalise for numerical stability

    # Sinkhorn transport plan: shape (n_t_sub, n_s_sub)
    G = pot.sinkhorn(b, a, C, reg=reg, numItermax=1000, stopThr=1e-9, warn=False)

    # Barycentric mapping: each target point → weighted sum of source points
    # G[i, :] gives the transport weights from target point i to source points
    row_sums = G.sum(axis=1, keepdims=True)
    row_sums = np.where(row_sums < 1e-12, 1.0, row_sums)
    T_sub_aligned = (G / row_sums) @ S_sub

    # Extrapolate to full target set via nearest-neighbour in original target space
    # (find closest sub-sampled target point for each full target point, apply same shift)
    dists = np.sum((T[:, None, :] - T_sub[None, :, :]) ** 2, axis=2)  # (n_t, n_t_sub)
    nn_idx = np.argmin(dists, axis=1)  # (n_t,)
    shifts = T_sub_aligned - T_sub     # shift learned at sub-sampled points
    T_aligned = T + shifts[nn_idx]     # apply nearest-neighbour shift to all target points

    return T_aligned


def ot_mmd_improvement(
    source: "np.ndarray",
    target_original: "np.ndarray",
    target_aligned: "np.ndarray",
) -> dict[str, float]:
    """Report MMD before and after OT alignment.

    Parameters
    ----------
    source, target_original, target_aligned : standardised feature arrays.

    Returns
    -------
    dict with keys ``mmd_before``, ``mmd_after``, ``alert_before``,
    ``alert_after``, ``reduction_pct``.
    """
    before = analyze_domain_shift(source, target_original)
    after  = analyze_domain_shift(source, target_aligned)
    reduction = 100.0 * (before.mmd_distance - after.mmd_distance) / max(before.mmd_distance, 1e-9)
    return {
        "mmd_before":    round(before.mmd_distance, 6),
        "mmd_after":     round(after.mmd_distance,  6),
        "alert_before":  before.alert_level,
        "alert_after":   after.alert_level,
        "reduction_pct": round(reduction, 2),
    }


# ---------------------------------------------------------------------------
# CORAL: Correlation Alignment (Sun & Saenko 2016)
# ---------------------------------------------------------------------------

def coral_align(
    source: "np.ndarray",
    target: "np.ndarray",
    reg: float = 1e-4,
) -> "np.ndarray":
    """CORAL: Correlation Alignment domain adaptation.

    Aligns second-order statistics (covariance) of target to match source.
    Simpler and faster than OT: only matches first and second moments.
    Used here as SOTA comparison baseline against OT (Contribution C2).

    Algorithm (Sun & Saenko 2016, adapted for tabular features):
        1. Compute source covariance C_S and target covariance C_T.
        2. Whiten target via C_T^{-1/2}, then recolor via C_S^{1/2}.
        3. Shift aligned features to source mean.

    Parameters
    ----------
    source : array (n_s, d) — standardised source features.
    target : array (n_t, d) — standardised target features to align.
    reg    : float — regularisation on diagonal of covariance (numerical stability).

    Returns
    -------
    T_aligned : array (n_t, d) — CORAL-aligned target features in source space.
    """
    import numpy as np

    S = np.asarray(source, dtype=np.float64)
    T = np.asarray(target, dtype=np.float64)
    d = S.shape[1]

    C_s = np.cov(S, rowvar=False) + reg * np.eye(d)
    C_t = np.cov(T, rowvar=False) + reg * np.eye(d)

    # C_T^{-1/2} via eigendecomposition
    e_t, v_t = np.linalg.eigh(C_t)
    e_t = np.maximum(e_t, 1e-12)
    C_t_inv_sqrt = v_t @ np.diag(1.0 / np.sqrt(e_t)) @ v_t.T

    # C_S^{1/2} via eigendecomposition
    e_s, v_s = np.linalg.eigh(C_s)
    e_s = np.maximum(e_s, 0.0)
    C_s_sqrt = v_s @ np.diag(np.sqrt(e_s)) @ v_s.T

    A = C_t_inv_sqrt @ C_s_sqrt
    T_aligned = (T - T.mean(axis=0)) @ A.T + S.mean(axis=0)
    return T_aligned


def coral_mmd_improvement(
    source: "np.ndarray",
    target_original: "np.ndarray",
    target_aligned: "np.ndarray",
) -> dict[str, float]:
    """Report MMD before and after CORAL alignment (same interface as ot_mmd_improvement)."""
    return ot_mmd_improvement(source, target_original, target_aligned)
