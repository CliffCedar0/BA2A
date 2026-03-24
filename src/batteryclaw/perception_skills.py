"""Perception Agent skill decomposition.

Exposes the three sub-skills that compose the Perception Agent's workflow,
aligned with the PPT architecture (Data Inputs & Sensing Skills layer):

1. Timeseries Cleaning Skill — load, validate, detect charging segments
2. Environment Compensation Skill — protocol binding + context attachment
3. Feature Extraction Skill — extract features + estimate SOH + uncertainty
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from .features import FeatureBundle, extract_feature_bundle
from .ingest import load_liu_csv, validate_sequence_consistency
from .model import evaluate_soh
from .segments import Segment, diagnose_segment_failure, find_candidate_segments


# ---------------------------------------------------------------------------
# Skill 1: Timeseries Cleaning
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class CleanedTimeseriesOutput:
    """Output of the timeseries cleaning skill."""
    vehicle_id: str
    source_file: Path
    frame: pd.DataFrame
    segments: list[Segment]
    quality_flags: list[str]
    failure_flags: list[str]


def run_timeseries_cleaning_skill(
    vehicle_file: Path,
    *,
    strict: bool = True,
) -> CleanedTimeseriesOutput:
    """Load Liu CSV, validate sequences, detect charging segments."""
    frame = load_liu_csv(vehicle_file)
    vehicle_id = vehicle_file.stem
    quality_flags = validate_sequence_consistency(frame)
    segments = find_candidate_segments(frame, strict=strict)
    failure_flags = [] if segments else diagnose_segment_failure(frame)

    return CleanedTimeseriesOutput(
        vehicle_id=vehicle_id,
        source_file=vehicle_file,
        frame=frame,
        segments=segments,
        quality_flags=quality_flags,
        failure_flags=failure_flags,
    )


# ---------------------------------------------------------------------------
# Skill 2: Environment Compensation (Protocol Binding)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ProtocolBoundContext:
    """Output of the environment compensation skill."""
    binding_applied: bool
    protocol_id: str
    temperature_band_c: list[float] | None
    soc_window: list[float] | None
    power_band_kw: float | None
    bounded_variability_proxy: float | None
    quality_flags: list[str]


def run_environment_compensation_skill(
    frame: pd.DataFrame,
    segment: Segment | None,
    quality_flags: list[str],
) -> ProtocolBoundContext:
    """Apply protocol binding to record measurement conditions."""
    if segment is None:
        return ProtocolBoundContext(
            binding_applied=False,
            protocol_id="liu-bound-window-v1",
            temperature_band_c=None,
            soc_window=None,
            power_band_kw=None,
            bounded_variability_proxy=None,
            quality_flags=quality_flags,
        )

    window = frame.loc[segment.start_index : segment.end_index]
    mean_power_kw = (window["totalvoltage"] * window["totalcurrent"]).mean() / 1000.0
    return ProtocolBoundContext(
        binding_applied=True,
        protocol_id="liu-bound-window-v1",
        temperature_band_c=[
            round(float(window["mintemperaturevalue"].min()), 2),
            round(float(window["maxtemperaturevalue"].max()), 2),
        ],
        soc_window=[round(segment.soc_start, 2), round(segment.soc_end, 2)],
        power_band_kw=round(float(mean_power_kw), 4),
        bounded_variability_proxy=round(max(segment.voltage_max - segment.voltage_min, 0.0), 4),
        quality_flags=quality_flags,
    )


# ---------------------------------------------------------------------------
# Skill 3: Feature Extraction + SOH Estimation
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class FeatureExtractionOutput:
    """Output of the feature extraction skill."""
    features: FeatureBundle
    model_output: dict[str, object]
    capacity_soh: float
    energy_soh: float


def run_feature_extraction_skill(
    frame: pd.DataFrame,
    segment: Segment,
    *,
    model_checkpoint: Path | None = None,
    ocv_table_path: Path | None = None,
    model_family: str | None = None,
) -> FeatureExtractionOutput:
    """Extract features and estimate SOH with uncertainty."""
    features = extract_feature_bundle(frame, segment)
    model_output = evaluate_soh(
        features,
        model_checkpoint=model_checkpoint,
        ocv_table_path=ocv_table_path,
        model_family=model_family,
    )
    capacity_soh = float(model_output["value"])
    energy_soh = _estimate_energy_soh(frame, segment, features)

    return FeatureExtractionOutput(
        features=features,
        model_output=model_output,
        capacity_soh=capacity_soh,
        energy_soh=energy_soh,
    )


def _estimate_energy_soh(
    frame: pd.DataFrame,
    segment: Segment,
    features: FeatureBundle,
) -> float:
    """Estimate energy SOH independently via V×I integration."""
    window = frame.loc[segment.start_index : segment.end_index]
    if len(window) < 2:
        return round(features.point_features["mean_totalvoltage_v"] / 16.24, 4)

    times = window["terminaltime"].values.astype(float)
    voltages = window["totalvoltage"].values.astype(float)
    currents = window["totalcurrent"].values.astype(float)

    power = voltages * currents
    dt = times[1:] - times[:-1]
    energy_ws = float(((power[:-1] + power[1:]) / 2.0 * dt).sum())

    nominal_voltage = float(window["totalvoltage"].max())
    charge_ah = features.point_features["charge_capacity_ah_proxy"]
    reference_energy_ws = nominal_voltage * charge_ah * 3600.0

    if reference_energy_ws <= 0:
        return round(features.point_features["mean_totalvoltage_v"] / 16.24, 4)

    energy_soh = energy_ws / reference_energy_ws
    return round(max(0.0, min(1.0, energy_soh)), 4)
