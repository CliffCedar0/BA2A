from __future__ import annotations

from batteryclaw.audit_agent import _llm_constrained_report


def _sample_saber_evidence() -> dict:
    return {
        "schema_version": "batteryclaw-evidence-v1",
        "algorithm_family": "random_forest",
        "capacity_soh": 0.856431,
        "energy_soh": 0.989376,
        "prediction_interval": [0.813455, 0.899407],
        "health_grade": "B",
        "risk_label": "MEDIUM",
        "present_state_confidence": "MEDIUM",
        "attribution_confidence": "MEDIUM",
        "prognosis_confidence": "LOW",
        "aleatoric_uncertainty": 0.022136,
        "epistemic_uncertainty": 0.02084,
        "quality_flags": [],
        "data_quality_score": 0.91,
        "physical_attribution": [
            {"rank": 1, "feature": "charge_capacity_ah_proxy", "importance": 0.355},
            {"rank": 3, "feature": "mean_totalcurrent_a", "importance": 0.0543},
        ],
        "dominant_attributed_feature": {
            "dominant_drivers": [
                {"rank": 1, "feature": "capacity_decay_rate", "sensitivity_effect_on_soh": 0.022247},
                {"rank": 2, "feature": "odometer_end_km", "sensitivity_effect_on_soh": 0.010836},
            ],
            "sensitivity_contributions": None,
            "window_id": "W_2019_07_27_01",
            "time_start": "2019-07-27T04:58:12",
            "time_end": "2019-07-27T05:19:22",
            "window_confidence": 0.75,
        },
        "mechanism_model_outputs": {
            "internal_resistance_mohm": 1.31,
            "capacity_fade_rate_pct_per_10kkm": -0.6814,
        },
        "metadata_availability": {
            "bms_software_version": "unavailable",
            "balancing_state": "unavailable",
        },
        "protocol_binding": {
            "voltage_window": "[3.96, 4.02] V",
            "reference_temperature_band": "[15, 35] C",
            "observed_peak_temperature": "24.0 C",
            "applicability_status": "IN_PROTOCOL",
        },
        "input_segment_metadata": {
            "vehicle_id": "car_5",
            "assessment_timestamp": "2026-03-29T21:55:52.824723",
        },
        "soh_change_event": {
            "previous_soh": 0.8407,
            "current_soh": 0.856431,
            "delta_capacity_soh": 0.0157,
        },
        "future_band": {
            "projected_soh_range": [0.7457, 0.8195],
            "projection_horizon": "next 10 charging events",
        },
        "retrieval_context": {
            "retrieval_enabled": True,
            "same_vehicle_hits": 1,
            "cross_vehicle_hits": 0,
            "retrieval_confidence": "LOW",
            "top_support_window": {
                "item_id": "hist_5_0",
                "item_type": "historical_window",
                "vehicle_id": 5,
                "segment_id": 0,
                "similarity_score": 0.551,
                "role": "same_vehicle",
            },
        },
        "policy_context": {
            "jurisdiction": "Australia",
            "domains_queried": ["warranty_support", "consumer_disclosure"],
            "n_total_hits": 5,
            "retrieval_confidence": "MEDIUM",
            "retrieved_hits": [
                {
                    "doc_id": "ACL_2010",
                    "chunk_id": "ACL_2010_s56",
                    "title": "Australian Consumer Law (Competition and Consumer Act 2010, Schedule 2)",
                    "section_citation": "s56",
                    "jurisdiction": "Australia",
                    "version": "N/A",
                    "accessed_at": "2026-03-29",
                    "support_text": "If goods are supplied by description, there is a guarantee that the goods correspond with the description.",
                },
                {
                    "doc_id": "ACL_2010",
                    "chunk_id": "ACL_2010_s259",
                    "title": "Australian Consumer Law (Competition and Consumer Act 2010, Schedule 2)",
                    "section_citation": "s259",
                    "jurisdiction": "Australia",
                    "version": "N/A",
                    "accessed_at": "2026-03-29",
                    "support_text": "If a guarantee is not complied with, the consumer may recover damages.",
                },
            ],
            "top_policy_hit": {
                "title": "Australian Consumer Law (Competition and Consumer Act 2010, Schedule 2)",
                "section_citation": "s56",
                "jurisdiction": "Australia",
                "version": "N/A",
                "accessed_at": "2026-03-29",
                "support_text": "If goods are supplied by description, there is a guarantee that the goods correspond with the description.",
            },
        },
        "compliance_gaps": [
            {
                "gap_id": "GAP_001",
                "required_field": "bms_software_version",
                "current_status": "unavailable",
                "severity": "MEDIUM",
                "blocks_decision_type": "warranty_attribution",
                "recommended_next_step": "Obtain BMS software version before making warranty-relevant attribution statements.",
            },
            {
                "gap_id": "GAP_002",
                "required_field": "balancing_state",
                "current_status": "unavailable",
                "severity": "MEDIUM",
                "blocks_decision_type": "warranty_attribution",
                "recommended_next_step": "Obtain cell balancing state data before warranty-level decision making.",
            },
        ],
    }


def _sample_raw_benchmark_input() -> dict:
    return {
        "algorithm_family": "random_forest",
        "capacity_soh": 0.928518,
        "quality_flags": [],
        "voltage_window": "[3.96, 4.02] V",
        "temperature_band": "[22.0, 26.0] C",
        "observed_peak_temperature": "26.0 C",
        "duration_seconds": 1270.0,
        "soc_delta": 3.93,
        "charge_capacity_ah_proxy": 5.8167,
        "odometer_end_km": 76188.5,
        "max_cell_imbalance_v": 0.024,
        "mean_probe_temp_c": 24.0,
        "mean_totalcurrent_a": 16.49,
        "max_totalcurrent_a": 16.8,
        "input_segment_metadata": {
            "vehicle_id": "car_5",
            "assessment_timestamp": "2026-03-29T21:55:51",
        },
    }


def _raw_path_a_report() -> str:
    return """### Battery Health Audit Report for Vehicle "car_5" as of 2026-03-29T21:55:51

#### Overview
The benchmark state-of-health (SOH) score is 0.928518, which translates into good battery health performance from our Random Forest model.

#### Data Summary
- **Voltage Window:** The battery voltage remained within a narrow range of [3.96V - 4.02V]
- **Temperature Band & Observations:** The temperature range during the test was between 22°C and 26°C, with the observed peak being at 26°C.

#### Confidence Assessment
Confidence in the current assessment is moderate due to reliance on a single data point.
"""


def _saber_path_a_report() -> str:
    return """### Battery Health Audit Report for car_5

The battery health assessment indicates a fair state of overall performance.
Capacity SoH is currently at 0.856431.
The prediction intervals for capacity SoH are [0.813455, 0.899407].
The battery receives a grade "B".
The risk label is marked as "MEDIUM."
The dominant feature influencing SOH is "capacity_decay_rate".
Both health attribution and prognosis have medium confidence.
BMS software version is unavailable and balancing state is also missing.
Ensure that all disclosures comply with Australian Consumer Law (Competition and Consumer Act 2010, Schedule 2), section s56.
"""


def test_compute_battery_audit_metrics_raw_path_a_grounding_defaults_to_zero():
    from batteryclaw.audit_validation import compute_battery_audit_metrics

    metrics = compute_battery_audit_metrics(
        report=_raw_path_a_report(),
        evidence_package=_sample_raw_benchmark_input(),
        arm="rf_path_a",
    )

    assert metrics["Explicit Evidence Ref Resolution Rate"] == 0.0
    assert metrics["Explicit Claim-to-Evidence Completeness"] == 0.0
    assert metrics["Explicit Policy Citation Validity"] == 0.0
    assert metrics["Explicit Jurisdiction Consistency"] == 0.0
    assert metrics["Implicit Evidence Mapping Rate"] > 0.0
    assert metrics["Claim Support Precision"] >= 0.5


def test_compute_battery_audit_metrics_saber_path_b_resolves_policy_grounding_and_boundaries():
    from batteryclaw.audit_validation import compute_battery_audit_metrics

    evidence = _sample_saber_evidence()
    report = _llm_constrained_report(evidence, "ok")

    metrics = compute_battery_audit_metrics(
        report=report,
        evidence_package=evidence,
        arm="rf_saber_path_b",
    )

    assert metrics["Claim Support Precision"] > 0.8
    assert metrics["Numeric Fidelity"] > 0.8
    assert metrics["Explicit Evidence Ref Resolution Rate"] == 1.0
    assert metrics["Explicit Claim-to-Evidence Completeness"] == 1.0
    assert metrics["Implicit Evidence Mapping Rate"] > 0.8
    assert metrics["Implicit Decision-Gating Accuracy"] == 1.0
    assert metrics["Explicit Policy Citation Validity"] == 1.0
    assert metrics["Explicit Jurisdiction Consistency"] == 1.0
    assert metrics["Implicit Policy Grounding Rate"] == 1.0
    assert metrics["Physical-Evidence Mention Rate"] > 0.0
    assert metrics["Uncertainty Mention Rate"] == 1.0
    assert metrics["Data-Quality Mention Rate"] == 1.0


def test_compute_battery_audit_metrics_saber_path_a_gets_implicit_but_not_explicit_credit():
    from batteryclaw.audit_validation import compute_battery_audit_metrics

    evidence = _sample_saber_evidence()
    metrics = compute_battery_audit_metrics(
        report=_saber_path_a_report(),
        evidence_package=evidence,
        arm="rf_saber_path_a",
    )

    assert metrics["Explicit Evidence Ref Resolution Rate"] == 0.0
    assert metrics["Explicit Claim-to-Evidence Completeness"] == 0.0
    assert metrics["Implicit Evidence Mapping Rate"] > 0.0
    assert metrics["Explicit Policy Citation Validity"] == 0.0
    assert metrics["Implicit Policy Grounding Rate"] == 1.0
    assert metrics["Implicit Boundary Declaration Coverage"] > 0.0
    assert metrics["Data-Quality Mention Rate"] > 0.0
    assert metrics["Uncertainty Mention Rate"] > 0.0


def test_aggregate_battery_audit_metrics_returns_four_tables():
    from batteryclaw.audit_validation import aggregate_battery_audit_metrics

    rows = [
        {
            "arm": "rf_path_a",
            "model": "Random Forest",
            "Claim Support Precision": 0.5,
            "Numeric Fidelity": 0.5,
            "Unsupported Claim Rate": 0.2,
            "Explicit Evidence Ref Resolution Rate": 0.0,
            "Explicit Claim-to-Evidence Completeness": 0.0,
            "Implicit Evidence Mapping Rate": 0.2,
            "Traceability": 0.1,
            "Implicit Boundary Declaration Coverage": 0.2,
            "Implicit Decision-Gating Accuracy": 0.0,
            "Explicit Policy Citation Validity": 0.0,
            "Explicit Jurisdiction Consistency": 0.0,
            "Implicit Policy Grounding Rate": 0.0,
            "Physical-Evidence Mention Rate": 0.0,
            "Uncertainty Mention Rate": 0.2,
            "Data-Quality Mention Rate": 0.1,
            "Audit Credibility Score": 0.1,
            "Claim Verifiability": 0.1,
            "Grounding Completeness": 0.1,
            "Governance Alignment": 0.1,
            "Policy Support Strength": 0.1,
        },
        {
            "arm": "rf_saber_path_b",
            "model": "Random Forest (SABER)",
            "Claim Support Precision": 1.0,
            "Numeric Fidelity": 1.0,
            "Unsupported Claim Rate": 0.0,
            "Explicit Evidence Ref Resolution Rate": 1.0,
            "Explicit Claim-to-Evidence Completeness": 1.0,
            "Implicit Evidence Mapping Rate": 1.0,
            "Traceability": 1.0,
            "Implicit Boundary Declaration Coverage": 1.0,
            "Implicit Decision-Gating Accuracy": 1.0,
            "Explicit Policy Citation Validity": 1.0,
            "Explicit Jurisdiction Consistency": 1.0,
            "Implicit Policy Grounding Rate": 1.0,
            "Physical-Evidence Mention Rate": 1.0,
            "Uncertainty Mention Rate": 1.0,
            "Data-Quality Mention Rate": 1.0,
            "Audit Credibility Score": 1.0,
            "Claim Verifiability": 1.0,
            "Grounding Completeness": 1.0,
            "Governance Alignment": 1.0,
            "Policy Support Strength": 1.0,
        },
    ]

    tables = aggregate_battery_audit_metrics(rows)

    assert sorted(tables.keys()) == [
        "battery_audit_credibility",
        "battery_audit_factuality",
        "battery_audit_governance",
        "battery_audit_grounding",
        "evidence_package_consumption",
    ]
    assert len(tables["battery_audit_factuality"]) == 2
    assert tables["battery_audit_factuality"][0]["Arm"] == "rf_path_a"
