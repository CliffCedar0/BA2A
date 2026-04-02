"""Perception Agent — orchestrates three sensing skills for RQ1.

Internally delegates to:
1. Timeseries Cleaning Skill (ingest + segment detection)
2. Environment Compensation Skill (protocol binding)
3. Feature Extraction Skill (features + SOH estimation + energy SOH)
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .features import FeatureBundle
from .perception_skills import (
    run_environment_compensation_skill,
    run_feature_extraction_skill,
    run_timeseries_cleaning_skill,
)
from .segments import Segment


@dataclass(frozen=True)
class PerceptionAgentOutput:
    status: str
    vehicle_id: str
    source_file: Path
    segment: Segment | None
    features: FeatureBundle | None
    model_output: dict[str, object] | None
    quality_flags: list[str]
    insufficiency_reasons: list[str]
    standardized_soh: dict[str, float | str | None]
    experiments: dict[str, object]


def run_perception_agent(
    *,
    vehicle_file: Path,
    model_checkpoint: Path | None,
    ocv_table_path: Path | None,
    model_family: str | None = None,
    strict: bool = True,
) -> PerceptionAgentOutput:
    # --- Skill 1: Timeseries Cleaning ---
    cleaned = run_timeseries_cleaning_skill(vehicle_file, strict=strict)

    if not cleaned.segments:
        failure_flags = _dedupe(cleaned.quality_flags + cleaned.failure_flags)
        context = run_environment_compensation_skill(cleaned.frame, None, failure_flags)
        output = PerceptionAgentOutput(
            status="insufficient_evidence",
            vehicle_id=cleaned.vehicle_id,
            source_file=vehicle_file,
            segment=None,
            features=None,
            model_output=None,
            quality_flags=failure_flags,
            insufficiency_reasons=_reasons_from_flags(failure_flags),
            standardized_soh={
                "capacity_soh": None,
                "energy_soh": None,
                "protocol_id": context.protocol_id,
            },
            experiments={
                "protocol_binding": _context_to_dict(context),
                "multi_dimensional_representation": {
                    "capacity_soh": None,
                    "energy_soh": None,
                    "capacity_energy_gap": None,
                    "hidden_risk_flag": True,
                },
                "uncertainty_quantification": {
                    "predictive_mean": None,
                    "confidence_interval": None,
                },
            },
        )
        return output

    segment = cleaned.segments[0]

    # --- Skill 2: Environment Compensation ---
    context = run_environment_compensation_skill(
        cleaned.frame, segment, cleaned.quality_flags,
    )

    # --- Skill 3: Feature Extraction + SOH Estimation ---
    extraction = run_feature_extraction_skill(
        cleaned.frame,
        segment,
        model_checkpoint=model_checkpoint,
        ocv_table_path=ocv_table_path,
        model_family=model_family,
    )

    capacity_soh = extraction.capacity_soh
    energy_soh = extraction.energy_soh
    uncertainty = float(extraction.model_output["uncertainty_abs"])
    confidence_interval = [
        round(max(0.0, capacity_soh - uncertainty), 4),
        round(min(1.0, capacity_soh + uncertainty), 4),
    ]
    standardized_soh = {
        "capacity_soh": round(capacity_soh, 4),
        "energy_soh": energy_soh,
        "protocol_id": context.protocol_id,
    }

    output = PerceptionAgentOutput(
        status="ok",
        vehicle_id=cleaned.vehicle_id,
        source_file=vehicle_file,
        segment=segment,
        features=extraction.features,
        model_output=extraction.model_output,
        quality_flags=cleaned.quality_flags,
        insufficiency_reasons=[],
        standardized_soh=standardized_soh,
        experiments={
            "protocol_binding": _context_to_dict(context),
            "multi_dimensional_representation": {
                "capacity_soh": standardized_soh["capacity_soh"],
                "energy_soh": standardized_soh["energy_soh"],
                "capacity_energy_gap": round(capacity_soh - energy_soh, 4),
                "hidden_risk_flag": (capacity_soh - energy_soh) >= 0.03,
            },
            "uncertainty_quantification": {
                "predictive_mean": round(capacity_soh, 4),
                "confidence_interval": confidence_interval,
            },
        },
    )
    return output


def _context_to_dict(context) -> dict[str, object]:
    return {
        "binding_applied": context.binding_applied,
        "protocol_id": context.protocol_id,
        "temperature_band_c": context.temperature_band_c,
        "soc_window": context.soc_window,
        "power_band_kw": context.power_band_kw,
        "bounded_variability_proxy": context.bounded_variability_proxy,
        "quality_flags": context.quality_flags,
    }


def _dedupe(values: list[str]) -> list[str]:
    return list(dict.fromkeys(values))


def _reasons_from_flags(flags: list[str]) -> list[str]:
    mapping = {
        "charging_segment_missing": "No charging segment with positive current was found.",
        "voltage_window_missing": "The charging data do not span the Lu voltage window [3.90 V, 4.05 V].",
        "full_charge_missing": "The charging data do not end near a full-charge state.",
        "battery_sequence_length_mismatch": "Cell-voltage sequence lengths are inconsistent across rows.",
        "probe_sequence_length_mismatch": "Probe-temperature sequence lengths are inconsistent across rows.",
        "battery_sequence_missing": "Cell-voltage sequences are missing.",
        "probe_sequence_missing": "Probe-temperature sequences are missing.",
        "segment_quality_insufficient": "The available charging segment is too weak for disclosure-grade evaluation.",
    }
    return [mapping.get(flag, flag) for flag in flags]
