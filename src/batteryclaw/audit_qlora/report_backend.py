from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from .renderer import render_completion_markdown
from .service import HuggingFaceExperimentBackend
from .student import build_student_input


_BACKEND: HuggingFaceExperimentBackend | None = None


RAW_FEATURE_KEYS = (
    "capacity_soh",
    "charge_capacity_ah_proxy",
    "duration_seconds",
    "max_cell_imbalance_v",
    "max_totalcurrent_a",
    "mean_cell_voltage_v",
    "mean_probe_temp_c",
    "mean_totalcurrent_a",
    "odometer_end_km",
    "soc_delta",
    "voltage_span_v",
)


def render_lora_report_from_evidence(
    evidence_package: dict[str, object],
    *,
    status: str,
    path_a_input_mode: str,
) -> str:
    """Generate a Markdown audit report with the selected QLoRA adapter.

    The QLoRA audit model is trained to emit the closed ``completion/v1`` JSON
    contract, not unconstrained prose.  This adapter converts the runtime
    evidence package into the same ``student-input/v1`` contract used during
    training, asks the selected LoRA model for a completion, then renders that
    validated completion into Markdown so the legacy report metrics can score it.
    """

    model_name = os.environ.get(
        "BATTERYCLAW_LORA_REPORT_MODEL",
        "qwen3-battery-cfmut-lora",
    )
    student_input = build_student_input(
        _project_runtime_evidence(
            evidence_package,
            status=status,
            path_a_input_mode=path_a_input_mode,
        )
    )
    completion = _backend().generate(
        model_name=model_name,
        row={"student_input": student_input},
    )
    return render_completion_markdown(completion)


def reset_lora_report_backend_for_tests() -> None:
    global _BACKEND
    _BACKEND = None


def _backend() -> HuggingFaceExperimentBackend:
    global _BACKEND
    if _BACKEND is not None:
        return _BACKEND

    freeze_manifest = _required_path("BATTERYCLAW_LORA_FREEZE_MANIFEST")
    adapter_path = _required_path("BATTERYCLAW_LORA_ADAPTER_PATH")
    model_cache = _required_path("BATTERYCLAW_LORA_MODEL_CACHE")
    adapter_name = os.environ.get("BATTERYCLAW_LORA_ADAPTER_NAME", "cfmut")
    gpu_index = int(os.environ.get("BATTERYCLAW_LORA_GPU_INDEX", "0"))

    backend = HuggingFaceExperimentBackend()
    backend.load(
        freeze_manifest=json.loads(freeze_manifest.read_text(encoding="utf-8")),
        adapter_paths={adapter_name: adapter_path},
        model_cache=model_cache,
        gpu_index=gpu_index,
    )
    _BACKEND = backend
    return backend


def _required_path(env_name: str) -> Path:
    value = os.environ.get(env_name)
    if not value:
        raise RuntimeError(f"{env_name} is required for LoRA report generation")
    path = Path(value)
    if not path.exists():
        raise RuntimeError(f"{env_name} does not exist: {path}")
    return path


def _project_runtime_evidence(
    evidence_package: dict[str, object],
    *,
    status: str,
    path_a_input_mode: str,
) -> dict[str, Any]:
    meta = _mapping(evidence_package.get("input_segment_metadata"))
    vehicle_id = str(
        meta.get("vehicle_id")
        or evidence_package.get("vehicle_id")
        or evidence_package.get("case_id")
        or "unknown_vehicle"
    )
    parent_id = str(
        evidence_package.get("parent_id")
        or evidence_package.get("record_id")
        or f"{path_a_input_mode}:{vehicle_id}"
    )
    variant_id = str(evidence_package.get("variant_id") or path_a_input_mode)
    raw_features = _runtime_raw_features(evidence_package)
    mechanism_outputs = _runtime_mechanism_outputs(evidence_package)

    projected = {
        "parent_id": parent_id,
        "variant_id": variant_id,
        "record_id": str(evidence_package.get("record_id") or f"{parent_id}:{variant_id}"),
        "split": str(evidence_package.get("split") or "test"),
        "input_segment_metadata": {"vehicle_id": vehicle_id},
        "raw_features": raw_features,
        "mechanism_model_outputs": mechanism_outputs,
        "visible_claims": _runtime_visible_claims(
            evidence_package,
            raw_features=raw_features,
            status=status,
        ),
        "quality_flags": list(evidence_package.get("quality_flags") or []),
    }
    return projected


def _runtime_raw_features(evidence_package: dict[str, object]) -> dict[str, Any]:
    raw_features = dict(_mapping(evidence_package.get("raw_features")))
    for key in RAW_FEATURE_KEYS:
        if key in evidence_package and _is_scalar(evidence_package[key]):
            raw_features.setdefault(key, evidence_package[key])

    protocol = _mapping(evidence_package.get("protocol_binding"))
    if "observed_peak_temperature" in protocol:
        raw_features.setdefault(
            "observed_peak_temperature",
            protocol["observed_peak_temperature"],
        )
    if "voltage_window" in protocol:
        raw_features.setdefault("voltage_window", str(protocol["voltage_window"]))
    if "prediction_interval" in evidence_package:
        raw_features.setdefault("prediction_interval", str(evidence_package["prediction_interval"]))
    return {key: value for key, value in raw_features.items() if _is_scalar(value)}


def _runtime_mechanism_outputs(evidence_package: dict[str, object]) -> dict[str, Any]:
    mechanism_outputs = dict(_mapping(evidence_package.get("mechanism_model_outputs")))
    return {key: value for key, value in mechanism_outputs.items() if _is_scalar(value)}


def _runtime_visible_claims(
    evidence_package: dict[str, object],
    *,
    raw_features: dict[str, Any],
    status: str,
) -> list[dict[str, str]]:
    claims = []
    if "capacity_soh" in raw_features:
        claims.append(
            {
                "claim_id": "claim-capacity",
                "text": f"observed capacity SOH {raw_features['capacity_soh']} requires audit review",
            }
        )
    if "prediction_interval" in raw_features:
        claims.append(
            {
                "claim_id": "claim-uncertainty",
                "text": f"prediction interval {raw_features['prediction_interval']} remains uncertain",
            }
        )
    quality_flags = list(evidence_package.get("quality_flags") or [])
    if quality_flags:
        claims.append(
            {
                "claim_id": "claim-quality",
                "text": f"quality flags require review: {', '.join(str(flag) for flag in quality_flags)}",
            }
        )
    if not claims:
        claims.append(
            {
                "claim_id": "claim-runtime",
                "text": f"battery audit input was generated for runtime state {status}",
            }
        )
    return claims


def _mapping(value: object) -> dict[str, Any]:
    return dict(value) if isinstance(value, dict) else {}


def _is_scalar(value: object) -> bool:
    return isinstance(value, (str, int, float, bool)) or value is None
