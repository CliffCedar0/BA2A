from __future__ import annotations

import json
import math
from pathlib import Path
from statistics import mean


CREDIBILITY_PROFILE_FEATURE_KEYS = [
    "mean_probe_temp_c",
    "max_totalcurrent_a",
    "mean_totalcurrent_a",
    "soc_start",
    "soc_end",
    "charge_capacity_ah_proxy",
    "max_cell_imbalance_v",
    "voltage_span_v",
    "temp_span_c",
    "odometer_end_km",
]


def build_credibility_profile_from_feature_rows(
    feature_rows: list[dict[str, float]],
    *,
    profile_version: str = "credibility-profile-v1",
) -> dict[str, object]:
    rows = [_normalize_row(row) for row in feature_rows if row]
    if not rows:
        raise ValueError("At least one feature row is required to build a credibility profile.")

    reference_stats: dict[str, dict[str, float]] = {}
    for key in CREDIBILITY_PROFILE_FEATURE_KEYS:
        values = [float(row[key]) for row in rows]
        reference_stats[key] = {
            "p50": round(_quantile(values, 0.50), 6),
            "p95": round(_quantile(values, 0.95), 6),
            "mean": round(mean(values), 6),
            "std": round(max(_std(values), 1e-6), 6),
        }

    standardized_rows = [_standardize_row(row, reference_stats) for row in rows]
    reference_vectors = _downsample_vectors(standardized_rows, limit=256)
    rbf_sigma = round(max(_median_pairwise_distance(reference_vectors), 1.0), 6)
    baseline_discrepancies = [_ommd_value(vector, reference_vectors, rbf_sigma) for vector in reference_vectors]
    ommd_thresholds = {
        "q80": round(_quantile(baseline_discrepancies, 0.80), 6),
        "q95": round(_quantile(baseline_discrepancies, 0.95), 6),
    }

    return {
        "profile_version": profile_version,
        "feature_keys": list(CREDIBILITY_PROFILE_FEATURE_KEYS),
        "reference_stats": reference_stats,
        "reference_vectors": [[round(float(value), 6) for value in vector] for vector in reference_vectors],
        "ommd_thresholds": ommd_thresholds,
        "rbf_sigma": rbf_sigma,
    }


def build_credibility_profile_from_vehicle_files(
    vehicle_files: list[Path],
    *,
    model_checkpoint: Path | None = None,
    ocv_table_path: Path | None = None,
    strict: bool = True,
    profile_version: str = "credibility-profile-v1",
) -> dict[str, object]:
    from .perception_agent import run_perception_agent

    rows: list[dict[str, float]] = []
    for vehicle_file in vehicle_files:
        perception = run_perception_agent(
            vehicle_file=Path(vehicle_file),
            model_checkpoint=model_checkpoint,
            ocv_table_path=ocv_table_path,
            strict=strict,
        )
        if perception.status == "ok" and perception.features is not None:
            rows.append(_normalize_row(perception.features.point_features))
    return build_credibility_profile_from_feature_rows(rows, profile_version=profile_version)


def load_credibility_profile(path: str | Path | None) -> dict[str, object] | None:
    if path is None:
        return None
    candidate = Path(path)
    if not candidate.exists():
        return None
    return json.loads(candidate.read_text(encoding="utf-8"))


def save_credibility_profile(profile: dict[str, object], path: str | Path) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(profile, indent=2, ensure_ascii=False), encoding="utf-8")
    return target


def evaluate_distribution_support(
    credibility_profile: dict[str, object],
    feature_values: dict[str, float],
) -> dict[str, object]:
    row = _normalize_row(feature_values)
    reference_stats = dict(credibility_profile.get("reference_stats", {}) or {})
    reference_vectors = list(credibility_profile.get("reference_vectors", []) or [])
    rbf_sigma = float(credibility_profile.get("rbf_sigma", 1.0) or 1.0)
    ommd_thresholds = dict(credibility_profile.get("ommd_thresholds", {}) or {})

    raw_doo_values: dict[str, float] = {}
    feature_scores: dict[str, float] = {}
    feature_outliers: list[str] = []
    for key in CREDIBILITY_PROFILE_FEATURE_KEYS:
        stats = dict(reference_stats.get(key, {}) or {})
        p50 = float(stats.get("p50", row[key]))
        p95 = float(stats.get("p95", row[key]))
        denom = max(abs(p95 - p50), 1e-6)
        raw_value = abs((float(row[key]) - p50) / denom)
        raw_doo_values[key] = round(raw_value, 6)
        feature_scores[key] = _doo_score(raw_value)
        if raw_value > 1.0:
            feature_outliers.append(key)

    doo_value = round(mean(raw_doo_values.values()), 6)
    degree_of_outlier_support = round(mean(feature_scores.values()), 4)
    standardized = _standardize_row(row, reference_stats)
    ommd_value = round(_ommd_value(standardized, reference_vectors, rbf_sigma), 6)
    distribution_match_support = _ommd_support(ommd_value, ommd_thresholds)

    return {
        "doo_value": doo_value,
        "degree_of_outlier_support": degree_of_outlier_support,
        "ommd_value": ommd_value,
        "distribution_match_support": distribution_match_support,
        "profile_version": credibility_profile.get("profile_version"),
        "feature_outliers": sorted(feature_outliers),
    }


def _normalize_row(row: dict[str, float]) -> dict[str, float]:
    return {
        key: float(row.get(key, 0.0) or 0.0)
        for key in CREDIBILITY_PROFILE_FEATURE_KEYS
    }


def _standardize_row(
    row: dict[str, float],
    reference_stats: dict[str, dict[str, float]],
) -> list[float]:
    vector: list[float] = []
    for key in CREDIBILITY_PROFILE_FEATURE_KEYS:
        stats = dict(reference_stats.get(key, {}) or {})
        mean_value = float(stats.get("mean", row[key]))
        std_value = max(float(stats.get("std", 1.0) or 1.0), 1e-6)
        vector.append((float(row[key]) - mean_value) / std_value)
    return vector


def _downsample_vectors(vectors: list[list[float]], *, limit: int) -> list[list[float]]:
    if len(vectors) <= limit:
        return vectors
    if limit <= 1:
        return [vectors[0]]
    step = (len(vectors) - 1) / float(limit - 1)
    indices = sorted({round(i * step) for i in range(limit)})
    return [vectors[index] for index in indices]


def _median_pairwise_distance(vectors: list[list[float]]) -> float:
    if len(vectors) < 2:
        return 1.0
    distances: list[float] = []
    for i, left in enumerate(vectors):
        for right in vectors[i + 1 :]:
            distances.append(math.sqrt(sum((a - b) ** 2 for a, b in zip(left, right))))
    return _quantile(distances, 0.50) if distances else 1.0


def _ommd_value(vector: list[float], reference_vectors: list[list[float]], rbf_sigma: float) -> float:
    if not reference_vectors:
        return 1.0
    sigma_sq = max(float(rbf_sigma) ** 2, 1e-6)
    penalties = []
    for reference in reference_vectors:
        sq_dist = sum((a - b) ** 2 for a, b in zip(vector, reference))
        kernel = math.exp(-sq_dist / (2.0 * sigma_sq))
        penalties.append(1.0 - kernel)
    return mean(penalties)


def _doo_score(raw_value: float) -> float:
    if raw_value <= 1.0:
        return 1.0
    if raw_value <= 2.0:
        return 0.6
    return 0.2


def _ommd_support(ommd_value: float, thresholds: dict[str, float]) -> float:
    q80 = float(thresholds.get("q80", 0.1) or 0.1)
    q95 = float(thresholds.get("q95", max(q80, 0.2)) or max(q80, 0.2))
    if ommd_value <= q80:
        return 1.0
    if ommd_value <= q95:
        return 0.6
    return 0.2


def _std(values: list[float]) -> float:
    if len(values) < 2:
        return 1.0
    avg = mean(values)
    return math.sqrt(sum((value - avg) ** 2 for value in values) / len(values))


def _quantile(values: list[float], q: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(float(value) for value in values)
    if len(ordered) == 1:
        return ordered[0]
    q = max(0.0, min(1.0, q))
    position = (len(ordered) - 1) * q
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    weight = position - lower
    return ordered[lower] * (1.0 - weight) + ordered[upper] * weight
