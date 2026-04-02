import json
from pathlib import Path

from batteryclaw.credibility_profile import (
    CREDIBILITY_PROFILE_FEATURE_KEYS,
    build_credibility_profile_from_feature_rows,
    evaluate_distribution_support,
    load_credibility_profile,
    save_credibility_profile,
)


def _base_row(scale: float = 1.0) -> dict[str, float]:
    return {
        "mean_probe_temp_c": 25.0 * scale,
        "max_totalcurrent_a": 22.0 * scale,
        "mean_totalcurrent_a": 18.0 * scale,
        "soc_start": 70.0,
        "soc_end": 100.0,
        "charge_capacity_ah_proxy": 0.62 * scale,
        "max_cell_imbalance_v": 0.015 * scale,
        "voltage_span_v": 0.11 * scale,
        "temp_span_c": 2.2 * scale,
        "odometer_end_km": 52000.0 * scale,
    }


def test_build_credibility_profile_roundtrip_fields(tmp_path: Path):
    rows = [_base_row(1.0), _base_row(1.02), _base_row(0.98)]
    profile = build_credibility_profile_from_feature_rows(rows, profile_version="unit-test-profile")
    path = tmp_path / "credibility_profile.json"
    save_credibility_profile(profile, path)
    loaded = load_credibility_profile(path)

    assert path.exists()
    assert loaded["profile_version"] == "unit-test-profile"
    assert loaded["feature_keys"] == CREDIBILITY_PROFILE_FEATURE_KEYS
    assert set(loaded["reference_stats"]) == set(CREDIBILITY_PROFILE_FEATURE_KEYS)
    assert "q80" in loaded["ommd_thresholds"]
    assert "q95" in loaded["ommd_thresholds"]
    assert len(loaded["reference_vectors"]) <= 256
    assert json.loads(path.read_text(encoding="utf-8"))["profile_version"] == "unit-test-profile"


def test_distribution_support_detects_in_distribution_moderate_and_severe_cases():
    profile = {
        "profile_version": "manual-v1",
        "feature_keys": CREDIBILITY_PROFILE_FEATURE_KEYS,
        "reference_stats": {
            key: {"p50": 10.0, "p95": 20.0, "mean": 10.0, "std": 5.0}
            for key in CREDIBILITY_PROFILE_FEATURE_KEYS
        },
        "reference_vectors": [
            [0.0 for _ in CREDIBILITY_PROFILE_FEATURE_KEYS],
            [0.2 for _ in CREDIBILITY_PROFILE_FEATURE_KEYS],
        ],
        "ommd_thresholds": {"q80": 0.1, "q95": 0.2},
        "rbf_sigma": 1.0,
    }
    in_distribution = {key: 10.0 for key in CREDIBILITY_PROFILE_FEATURE_KEYS}
    moderate_shift = {key: 25.0 for key in CREDIBILITY_PROFILE_FEATURE_KEYS}
    severe_shift = {key: 60.0 for key in CREDIBILITY_PROFILE_FEATURE_KEYS}

    in_diag = evaluate_distribution_support(profile, in_distribution)
    moderate_diag = evaluate_distribution_support(profile, moderate_shift)
    severe_diag = evaluate_distribution_support(profile, severe_shift)

    assert in_diag["degree_of_outlier_support"] >= 0.8
    assert in_diag["distribution_match_support"] >= 0.8
    assert 0.6 in {moderate_diag["degree_of_outlier_support"], moderate_diag["distribution_match_support"]}
    assert 0.2 in {severe_diag["degree_of_outlier_support"], severe_diag["distribution_match_support"]}
