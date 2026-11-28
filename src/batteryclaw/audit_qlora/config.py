from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any


@dataclass(frozen=True)
class ModelConfig:
    base_model: str
    teacher_model: str
    logical_models: tuple[str, ...]


@dataclass(frozen=True)
class QLoRAConfig:
    rank: int
    alpha: int
    quantization: str
    compute_dtype: str
    batch_size: int
    gradient_accumulation_steps: int
    updates: int
    checkpoint_steps: tuple[int, ...]


@dataclass(frozen=True)
class BudgetConfig:
    max_adapter_mib: int
    max_train_memory_gib: int
    max_gpu_hours_per_arm: int
    max_wall_hours_per_arm: int


@dataclass(frozen=True)
class ServiceConfig:
    host: str
    port: int
    endpoint: str
    chat_mode: str
    enable_thinking: bool
    max_new_tokens: int


@dataclass(frozen=True)
class AuditQLoRAConfig:
    parent_count: int
    split_counts: Mapping[str, int]
    split_manifest_sha256: str
    seed: int
    slots: tuple[str, ...]
    full_numeric_inventory_sha256: str
    label_sha256: str
    selected_content_sha256: str
    selection_manifest_sha256: str
    total_inventory: int
    vehicle_counts: Mapping[str, int]
    record_counts: Mapping[str, int]
    primary_rows: int
    qlora: QLoRAConfig
    budgets: BudgetConfig
    models: ModelConfig
    service: ServiceConfig


_TOP_LEVEL_KEYS = {
    "budgets",
    "full_numeric_inventory_sha256",
    "label_sha256",
    "models",
    "parent_count",
    "primary_rows",
    "qlora",
    "record_counts",
    "seed",
    "selected_content_sha256",
    "selection_manifest_sha256",
    "service",
    "slots",
    "split_counts",
    "split_manifest_sha256",
    "total_inventory",
    "vehicle_counts",
}


def load_config(path: Path) -> AuditQLoRAConfig:
    with path.open("r", encoding="utf-8") as stream:
        raw = json.load(stream)
    if not isinstance(raw, dict):
        raise TypeError("audit qlora config must be a JSON object")

    _reject_unknown_keys(raw, _TOP_LEVEL_KEYS, "config")
    return AuditQLoRAConfig(
        parent_count=_int(raw["parent_count"], "parent_count"),
        split_counts=_int_mapping(
            raw["split_counts"],
            "split_counts",
            {"test", "train", "validation"},
        ),
        split_manifest_sha256=_str(raw["split_manifest_sha256"], "split_manifest_sha256"),
        seed=_int(raw["seed"], "seed"),
        slots=tuple(_str_list(raw["slots"], "slots")),
        full_numeric_inventory_sha256=_str(
            raw["full_numeric_inventory_sha256"],
            "full_numeric_inventory_sha256",
        ),
        label_sha256=_str(raw["label_sha256"], "label_sha256"),
        selected_content_sha256=_str(
            raw["selected_content_sha256"],
            "selected_content_sha256",
        ),
        selection_manifest_sha256=_str(
            raw["selection_manifest_sha256"],
            "selection_manifest_sha256",
        ),
        total_inventory=_int(raw["total_inventory"], "total_inventory"),
        vehicle_counts=_int_mapping(
            raw["vehicle_counts"],
            "vehicle_counts",
            {"test", "train", "validation"},
        ),
        record_counts=_int_mapping(
            raw["record_counts"],
            "record_counts",
            {"test_per_model", "train", "validation"},
        ),
        primary_rows=_int(raw["primary_rows"], "primary_rows"),
        qlora=_load_qlora(raw["qlora"]),
        budgets=_load_budgets(raw["budgets"]),
        models=_load_models(raw["models"]),
        service=_load_service(raw["service"]),
    )


def _load_qlora(value: Any) -> QLoRAConfig:
    data = _object(value, "qlora")
    _reject_unknown_keys(
        data,
        {
            "alpha",
            "batch_size",
            "checkpoint_steps",
            "compute_dtype",
            "gradient_accumulation_steps",
            "quantization",
            "rank",
            "updates",
        },
        "qlora",
    )
    return QLoRAConfig(
        rank=_int(data["rank"], "qlora.rank"),
        alpha=_int(data["alpha"], "qlora.alpha"),
        quantization=_str(data["quantization"], "qlora.quantization"),
        compute_dtype=_str(data["compute_dtype"], "qlora.compute_dtype"),
        batch_size=_int(data["batch_size"], "qlora.batch_size"),
        gradient_accumulation_steps=_int(
            data["gradient_accumulation_steps"],
            "qlora.gradient_accumulation_steps",
        ),
        updates=_int(data["updates"], "qlora.updates"),
        checkpoint_steps=tuple(_int_list(data["checkpoint_steps"], "qlora.checkpoint_steps")),
    )


def _load_budgets(value: Any) -> BudgetConfig:
    data = _object(value, "budgets")
    _reject_unknown_keys(
        data,
        {
            "max_adapter_mib",
            "max_gpu_hours_per_arm",
            "max_train_memory_gib",
            "max_wall_hours_per_arm",
        },
        "budgets",
    )
    return BudgetConfig(
        max_adapter_mib=_int(data["max_adapter_mib"], "budgets.max_adapter_mib"),
        max_train_memory_gib=_int(
            data["max_train_memory_gib"],
            "budgets.max_train_memory_gib",
        ),
        max_gpu_hours_per_arm=_int(
            data["max_gpu_hours_per_arm"],
            "budgets.max_gpu_hours_per_arm",
        ),
        max_wall_hours_per_arm=_int(
            data["max_wall_hours_per_arm"],
            "budgets.max_wall_hours_per_arm",
        ),
    )


def _load_models(value: Any) -> ModelConfig:
    data = _object(value, "models")
    _reject_unknown_keys(data, {"base_model", "logical_models", "teacher_model"}, "models")
    return ModelConfig(
        base_model=_str(data["base_model"], "models.base_model"),
        teacher_model=_str(data["teacher_model"], "models.teacher_model"),
        logical_models=tuple(_str_list(data["logical_models"], "models.logical_models")),
    )


def _load_service(value: Any) -> ServiceConfig:
    data = _object(value, "service")
    _reject_unknown_keys(
        data,
        {"chat_mode", "enable_thinking", "endpoint", "host", "max_new_tokens", "port"},
        "service",
    )
    enable_thinking = data["enable_thinking"]
    if not isinstance(enable_thinking, bool):
        raise TypeError("service.enable_thinking must be a boolean")
    return ServiceConfig(
        host=_str(data["host"], "service.host"),
        port=_int(data["port"], "service.port"),
        endpoint=_str(data["endpoint"], "service.endpoint"),
        chat_mode=_str(data["chat_mode"], "service.chat_mode"),
        enable_thinking=enable_thinking,
        max_new_tokens=_int(data["max_new_tokens"], "service.max_new_tokens"),
    )


def _object(value: Any, field: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise TypeError(f"{field} must be an object")
    return value


def _reject_unknown_keys(data: dict[str, Any], allowed: set[str], field: str) -> None:
    unknown = set(data) - allowed
    if unknown:
        joined = ", ".join(sorted(unknown))
        raise ValueError(f"unknown {field} key(s): {joined}")
    missing = allowed - set(data)
    if missing:
        joined = ", ".join(sorted(missing))
        raise ValueError(f"missing {field} key(s): {joined}")


def _int(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{field} must be an integer")
    return value


def _str(value: Any, field: str) -> str:
    if not isinstance(value, str):
        raise TypeError(f"{field} must be a string")
    return value


def _int_list(value: Any, field: str) -> list[int]:
    if not isinstance(value, list):
        raise TypeError(f"{field} must be a list")
    return [_int(item, f"{field}[{index}]") for index, item in enumerate(value)]


def _str_list(value: Any, field: str) -> list[str]:
    if not isinstance(value, list):
        raise TypeError(f"{field} must be a list")
    return [_str(item, f"{field}[{index}]") for index, item in enumerate(value)]


def _int_mapping(
    value: Any,
    field: str,
    allowed_keys: set[str] | None = None,
) -> Mapping[str, int]:
    data = _object(value, field)
    if allowed_keys is not None:
        _reject_unknown_keys(data, allowed_keys, field)
    result: dict[str, int] = {}
    for key, item in data.items():
        if not isinstance(key, str):
            raise TypeError(f"{field} keys must be strings")
        result[key] = _int(item, f"{field}.{key}")
    return MappingProxyType(result)
