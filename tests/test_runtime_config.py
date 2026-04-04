from __future__ import annotations

from batteryclaw import runtime_config


class _DummyCuda:
    def __init__(self, available: bool, count: int = 0):
        self._available = available
        self._count = count

    def is_available(self) -> bool:
        return self._available

    def device_count(self) -> int:
        return self._count


class _DummyTorch:
    def __init__(self, available: bool, count: int = 0):
        self.cuda = _DummyCuda(available, count)

    @staticmethod
    def device(name: str) -> str:
        return name


def test_platform_parallelism_defaults_are_server_friendly():
    assert runtime_config._platform_default_parallelism("linux") == 16
    assert runtime_config._platform_default_parallelism("darwin") == 1


def test_apply_numeric_thread_env_defaults_preserves_explicit_env_values():
    env = {"OMP_NUM_THREADS": "32"}

    applied = runtime_config.apply_numeric_thread_env_defaults(env, platform="linux")

    assert env["OMP_NUM_THREADS"] == "32"
    assert env["OPENBLAS_NUM_THREADS"] == "16"
    assert env["MKL_NUM_THREADS"] == "16"
    assert applied["OMP_NUM_THREADS"] == "32"


def test_env_overrides_take_priority(monkeypatch):
    monkeypatch.setenv("BATTERYCLAW_RF_N_JOBS", "7")
    monkeypatch.setenv("BATTERYCLAW_XGB_N_JOBS", "9")
    monkeypatch.setenv("BATTERYCLAW_AUDIT_SAMPLE_WORKERS", "5")
    monkeypatch.setenv("BATTERYCLAW_AUDIT_EXPORT_WORKERS", "11")

    assert runtime_config.get_rf_n_jobs("linux") == 7
    assert runtime_config.get_xgb_n_jobs("linux") == 9
    assert runtime_config.get_audit_sample_workers("linux") == 5
    assert runtime_config.get_audit_export_workers("linux") == 11


def test_resolve_torch_device_prefers_cuda_zero_in_auto(monkeypatch):
    monkeypatch.delenv("BATTERYCLAW_TORCH_DEVICE", raising=False)

    device = runtime_config.resolve_torch_device(_DummyTorch(available=True, count=2))

    assert device == "cuda:0"


def test_resolve_torch_device_falls_back_to_cpu_when_requested_cuda_missing(monkeypatch):
    monkeypatch.setenv("BATTERYCLAW_TORCH_DEVICE", "cuda:1")

    device = runtime_config.resolve_torch_device(_DummyTorch(available=False, count=0))

    assert device == "cpu"
