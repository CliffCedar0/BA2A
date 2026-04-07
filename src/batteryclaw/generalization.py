"""MMD-based domain shift detection and uncertainty calibration.

Paper contribution — Layer 3: Population-level domain alignment module.

Addresses the core generalization weakness of static source-domain training:
when SABER is deployed on a target dataset with a different feature distribution
(different cell chemistry, vehicle fleet, operating conditions), the epistemic
uncertainty is systematically underestimated and the credibility score does not
reflect the domain gap.

This module provides:
  1. ``analyze_domain_shift``  — compute population-level MMD² between source and
     target feature matrices (requires NumPy; called at dataset level in scripts).
  2. ``inflation_factor_from_mmd`` — pure-Python scalar function used inside
     ``computation_agent.py`` to inflate epistemic uncertainty.
  3. ``mmd_credibility_score``  — pure-Python scalar function used inside
     ``credibility.py`` to penalise the perception stage under domain shift.

MMD formula (RBF kernel, unbiased estimator):
    MMD²(S,T) = E[k(x,x')] − 2·E[k(x,y)] + E[k(y,y')]
    k(a,b)    = exp(−‖a−b‖² / 2σ²)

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
# CORAL: CORrelation ALignment (paper contribution C2)
# ---------------------------------------------------------------------------

def coral_align(
    source: "np.ndarray",
    target: "np.ndarray",
    reg: float = 1e-4,
) -> "np.ndarray":
    """CORAL domain adaptation: align target feature covariance to source.

    Maps target features so their second-order statistics (covariance) match
    those of the source domain, enabling source-trained models to generalise
    to the target domain without retraining.

    Algorithm (Sun et al. 2016, "Return of Frustratingly Easy Domain Adaptation"):
        1. Centre both domains.
        2. Compute regularised covariance matrices C_S, C_T.
        3. Compute whitening transform  A = C_T^{-½} · C_S^{½}.
        4. Apply: T_aligned = (T − μ_T) · A + μ_S

    Parameters
    ----------
    source : array of shape (n_s, d)  — source (training) features.
    target : array of shape (n_t, d)  — target features to be aligned.
    reg    : float — ridge regularisation added to covariance diagonals
             to prevent singular matrices (default 1e-4).

    Returns
    -------
    T_aligned : array of shape (n_t, d) — CORAL-aligned target features,
                in the source feature space.
    """
    import numpy as np

    S = np.asarray(source, dtype=np.float64)
    T = np.asarray(target, dtype=np.float64)
    d = S.shape[1]

    mu_s = S.mean(axis=0)
    mu_t = T.mean(axis=0)
    Sc = S - mu_s
    Tc = T - mu_t

    # Regularised covariance matrices
    I = np.eye(d)
    C_s = (Sc.T @ Sc) / max(len(S) - 1, 1) + reg * I
    C_t = (Tc.T @ Tc) / max(len(T) - 1, 1) + reg * I

    # Matrix square root / inverse square root via symmetric eigendecomposition
    def _mat_sqrt(C: "np.ndarray") -> "np.ndarray":
        vals, vecs = np.linalg.eigh(C)
        vals = np.maximum(vals, 1e-12)
        return vecs @ np.diag(np.sqrt(vals)) @ vecs.T

    def _mat_inv_sqrt(C: "np.ndarray") -> "np.ndarray":
        vals, vecs = np.linalg.eigh(C)
        vals = np.maximum(vals, 1e-12)
        return vecs @ np.diag(1.0 / np.sqrt(vals)) @ vecs.T

    A = _mat_inv_sqrt(C_t) @ _mat_sqrt(C_s)   # whitening + recolouring
    T_aligned = Tc @ A + mu_s                  # centre, transform, shift to source mean
    return T_aligned


def coral_mmd_improvement(
    source: "np.ndarray",
    target_original: "np.ndarray",
    target_aligned: "np.ndarray",
) -> dict[str, float]:
    """Report MMD before and after CORAL alignment.

    Parameters
    ----------
    source, target_original, target_aligned : standardised feature arrays.

    Returns
    -------
    dict with keys ``mmd_before``, ``mmd_after``, ``reduction_pct``.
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
