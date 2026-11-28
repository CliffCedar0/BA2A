from batteryclaw.computation_agent import (
    _build_dominant_attributed_feature,
    _build_triggered_thresholds,
    _classify_feature_type,
)


def test_classify_feature_type_marks_proxy_features_explicitly():
    assert _classify_feature_type("odometer_end_km") == "fleet_level_statistical_proxy"
    assert _classify_feature_type("capacity_decay_rate") == "fleet_level_statistical_proxy"
    assert _classify_feature_type("charge_capacity_ah_proxy") == "derived_physical_proxy"
    assert _classify_feature_type("mean_probe_temp_c") == "direct_measurement"


def test_build_dominant_attributed_feature_preserves_feature_types():
    dominant = _build_dominant_attributed_feature(
        attributions=[
            {
                "rank": 1,
                "feature": "odometer_end_km",
                "feature_type": "fleet_level_statistical_proxy",
                "proxy_class": "fleet_level_statistical_proxy",
                "importance": -0.0142,
                "description": "Accumulated mileage indicates significant cycling history.",
            },
            {
                "rank": 2,
                "feature": "charge_capacity_ah_proxy",
                "feature_type": "derived_physical_proxy",
                "proxy_class": "derived_physical_proxy",
                "importance": -0.0054,
                "description": "Observed charge capacity is low, which may reflect reduced usable capacity.",
            },
        ],
        segment_id="segment-1-10",
        present_state_confidence="MEDIUM",
        total_uncertainty=0.02,
    )

    assert dominant["top_feature_name"] == "odometer_end_km"
    assert dominant["top_feature_type"] == "fleet_level_statistical_proxy"
    assert dominant["second_feature_name"] == "charge_capacity_ah_proxy"
    assert dominant["second_feature_type"] == "derived_physical_proxy"
    assert dominant["dominant_drivers"][0]["feature_type"] == "fleet_level_statistical_proxy"


def test_triggered_thresholds_include_safety_first_bms_hazards():
    thresholds = _build_triggered_thresholds(
        {
            "mean_probe_temp_c": 47.0,
            "max_totalcurrent_a": 92.0,
            "mean_cell_voltage_v": 4.18,
            "voltage_span_v": 0.09,
            "soc_end": 101.2,
            "max_cell_imbalance_v": 0.02,
        },
        [],
    )

    flags = {item["flag"] for item in thresholds}
    assert {"overheat", "overcurrent", "overvoltage", "overcharge"} <= flags
