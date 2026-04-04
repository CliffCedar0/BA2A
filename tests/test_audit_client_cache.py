from __future__ import annotations

import sys
from types import SimpleNamespace

from batteryclaw import audit_agent


def test_get_llm_client_reuses_cached_openai_client(monkeypatch):
    calls = {"count": 0}

    class DummyOpenAIClient:
        def __init__(self):
            calls["count"] += 1

    monkeypatch.setenv("BATTERYCLAW_LLM_BACKEND", "openai")
    monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(OpenAI=DummyOpenAIClient))
    monkeypatch.setattr(audit_agent, "_LLM_CLIENT_CACHE", None, raising=False)

    backend_a, client_a = audit_agent._get_llm_client()
    backend_b, client_b = audit_agent._get_llm_client()

    assert backend_a == "openai"
    assert backend_b == "openai"
    assert calls["count"] == 1
    assert client_a is client_b
