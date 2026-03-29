from __future__ import annotations

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


SCRIPT_PATH = Path(__file__).resolve().parent.parent / "scripts" / "build_policy_corpus.py"


def _load_module():
    spec = spec_from_file_location("build_policy_corpus", SCRIPT_PATH)
    module = module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_source_registry_includes_official_china_sources():
    module = _load_module()
    china_sources = [s for s in module.SOURCE_REGISTRY if s.get("jurisdiction") == "China"]

    assert china_sources, "expected at least one China source in SOURCE_REGISTRY"
    for src in china_sources:
        assert any(
            domain in src["source_url"]
            for domain in ("miit.gov.cn", "samr.gov.cn", "www.gov.cn", "gov.cn")
        ), src["source_url"]
