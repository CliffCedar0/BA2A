from __future__ import annotations

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent


def _load(name: str, path: Path):
    spec = spec_from_file_location(name, path)
    module = module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_baticm_sampling_helpers_support_full_target_scope():
    module = _load(
        "cross_dataset_eval_baticm_for_server_tests",
        ROOT / "scripts" / "cross_dataset_eval_baticm.py",
    )
    records = [{"vehicle_id": "car001", "segment_id": f"s{i}"} for i in range(12)]

    sampled = module.sample_target_segments(records, sample_limit=None, per_vehicle_cap=200, seed=42)

    assert len(sampled) == 12
