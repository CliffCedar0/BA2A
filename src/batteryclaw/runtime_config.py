"""Runtime performance configuration helpers.

These helpers centralize the server-first defaults used by training scripts
while preserving explicit environment variable overrides.
"""
from __future__ import annotations

import os
import sys
from collections.abc import MutableMapping

THREAD_ENV_VAR_NAMES = (
    "OMP_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "MKL_NUM_THREADS",
    "VECLIB_MAXIMUM_THREADS",
    "NUMEXPR_NUM_THREADS",
)


def _platform_default_parallelism(platform: str | None = None) -> int:
    value = platform if platform is not None else sys.platform
    return 16 if str(value).startswith("linux") else 8  # macOS 也用多核


def _parse_positive_int(raw: str | None, *, name: str, default: int) -> int:
    if raw is None or str(raw).strip() == "":
        return default
    value = int(str(raw).strip())
    if value <= 0:
        raise ValueError(f"{name} must be a positive integer")
    return value


def _read_env_int(name: str, *, default: int) -> int:
    return _parse_positive_int(os.environ.get(name), name=name, default=default)


def get_numeric_threads(platform: str | None = None) -> int:
    return _read_env_int(
        "BATTERYCLAW_NUMERIC_THREADS",
        default=_platform_default_parallelism(platform),
    )


def get_torch_threads(platform: str | None = None) -> int:
    """Torch inter/intra-op thread count.

    Capped at 1 on macOS: Torch 2.x + MKL on Apple Silicon segfaults when
    set_num_threads > 1 is combined with set_num_interop_threads > 1 in the
    same process, especially across multiple model instances.
    Override with BATTERYCLAW_TORCH_THREADS if needed.
    """
    value = platform if platform is not None else sys.platform
    default = 16 if str(value).startswith("linux") else 1
    return _read_env_int("BATTERYCLAW_TORCH_THREADS", default=default)


def get_rf_n_jobs(platform: str | None = None) -> int:
    return _read_env_int(
        "BATTERYCLAW_RF_N_JOBS",
        default=_platform_default_parallelism(platform),
    )


def get_xgb_n_jobs(platform: str | None = None) -> int:
    return _read_env_int(
        "BATTERYCLAW_XGB_N_JOBS",
        default=_platform_default_parallelism(platform),
    )


def get_audit_sample_workers(platform: str | None = None) -> int:
    default = 4 if _platform_default_parallelism(platform) > 1 else 1
    return _read_env_int("BATTERYCLAW_AUDIT_SAMPLE_WORKERS", default=default)


def get_audit_export_workers(platform: str | None = None) -> int:
    default = 8 if _platform_default_parallelism(platform) > 1 else 1
    return _read_env_int("BATTERYCLAW_AUDIT_EXPORT_WORKERS", default=default)


def get_thread_env_vars(platform: str | None = None) -> dict[str, str]:
    value = str(get_numeric_threads(platform))
    return {name: value for name in THREAD_ENV_VAR_NAMES}


def apply_numeric_thread_env_defaults(
    env: MutableMapping[str, str] | None = None,
    *,
    platform: str | None = None,
) -> dict[str, str]:
    target = os.environ if env is None else env
    defaults = get_thread_env_vars(platform)
    for name, value in defaults.items():
        target.setdefault(name, value)
    return {name: str(target[name]) for name in THREAD_ENV_VAR_NAMES}


def configure_torch_cpu_threads(torch_module, *, platform: str | None = None) -> int:
    threads = get_torch_threads(platform)
    try:
        torch_module.set_num_threads(threads)
    except Exception:
        pass
    try:
        torch_module.set_num_interop_threads(threads)
    except Exception:
        pass
    return threads


def resolve_torch_device(torch_module):
    requested = os.environ.get("BATTERYCLAW_TORCH_DEVICE", "auto").strip().lower() or "auto"
    if requested == "auto":
        if torch_module.cuda.is_available():
            return torch_module.device("cuda:0")
        return torch_module.device("cpu")

    if requested == "cuda":
        requested = "cuda:0"

    if requested.startswith("cuda"):
        if not torch_module.cuda.is_available():
            return torch_module.device("cpu")
        if ":" in requested:
            try:
                index = int(requested.split(":", 1)[1])
            except ValueError:
                raise ValueError(f"Unsupported BATTERYCLAW_TORCH_DEVICE value: {requested}") from None
            if index < 0 or index >= torch_module.cuda.device_count():
                return torch_module.device("cpu")
        return torch_module.device(requested)

    if requested == "cpu":
        return torch_module.device("cpu")

    raise ValueError(f"Unsupported BATTERYCLAW_TORCH_DEVICE value: {requested}")
