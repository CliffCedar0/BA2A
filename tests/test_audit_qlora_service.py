from __future__ import annotations

import pytest

from batteryclaw.audit_qlora.service import (
    AuditQLoRAService,
    HuggingFaceAdapterRuntime,
    HuggingFaceExperimentBackend,
    HuggingFaceSelectionBackend,
    LOGICAL_MODEL_ADAPTERS,
    ServiceError,
    extract_single_json_object,
)


class FakeTokenizer:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []

    def apply_chat_template(self, messages, **kwargs):
        self.calls.append({"messages": messages, **kwargs})
        return "rendered-chat"


class FakeModel:
    def __init__(self, output: str = '{"ok":true}') -> None:
        self.output = output
        self.calls: list[tuple[str, object]] = []

    def disable_adapter(self) -> None:
        self.calls.append(("disable_adapter", None))

    def set_adapter(self, name: str) -> None:
        self.calls.append(("set_adapter", name))

    def generate_json(self, prompt: str, **kwargs):
        self.calls.append(("generate_json", {"prompt": prompt, **kwargs}))
        return self.output


def test_logical_model_mapping_is_fixed() -> None:
    assert LOGICAL_MODEL_ADAPTERS == {
        "qwen3-battery-base": None,
        "qwen3-battery-clean-lora": "clean",
        "qwen3-battery-cfmut-lora": "cfmut",
    }


def test_base_disables_adapter_and_adapter_arms_are_contiguous() -> None:
    model = FakeModel()
    tokenizer = FakeTokenizer()
    service = AuditQLoRAService(
        model=model,
        tokenizer=tokenizer,
        identity={
            "base_identity_hash": "base-sha",
            "adapters": {"clean": "clean-sha", "cfmut": "cfmut-sha"},
        },
    )

    service.chat_completion(
        {
            "model": "qwen3-battery-base",
            "messages": [{"role": "user", "content": "hi"}],
        }
    )
    service.chat_completion(
        {
            "model": "qwen3-battery-clean-lora",
            "messages": [{"role": "user", "content": "hi"}],
        }
    )
    service.chat_completion(
        {
            "model": "qwen3-battery-clean-lora",
            "messages": [{"role": "user", "content": "again"}],
        }
    )

    assert model.calls[0] == ("disable_adapter", None)
    assert ("set_adapter", "clean") in model.calls
    assert [event for event in service.adapter_events if event["adapter"] == "clean"] == [
        {"adapter": "clean", "action": "activate"}
    ]


def test_chat_formatting_and_generation_are_frozen() -> None:
    model = FakeModel()
    tokenizer = FakeTokenizer()
    service = AuditQLoRAService(
        model=model,
        tokenizer=tokenizer,
        identity={"base_identity_hash": "base-sha", "adapters": {}},
    )

    response = service.chat_completion(
        {
            "model": "qwen3-battery-base",
            "messages": [{"role": "user", "content": "hi"}],
        }
    )

    assert response["choices"][0]["message"]["content"] == '{"ok":true}'
    assert tokenizer.calls[0]["enable_thinking"] is False
    generate_call = [call for call in model.calls if call[0] == "generate_json"][0][1]
    assert generate_call["do_sample"] is False
    assert generate_call["max_new_tokens"] == 1024
    assert generate_call["stream"] is False


def test_service_rejects_streaming_unknown_model_and_bad_json() -> None:
    service = AuditQLoRAService(
        model=FakeModel(),
        tokenizer=FakeTokenizer(),
        identity={"base_identity_hash": "base-sha", "adapters": {}},
    )

    with pytest.raises(ServiceError, match="streaming"):
        service.chat_completion(
            {"model": "qwen3-battery-base", "stream": True, "messages": []}
        )

    with pytest.raises(ServiceError, match="unknown model"):
        service.chat_completion({"model": "unknown", "messages": []})

    bad_service = AuditQLoRAService(
        model=FakeModel("prefix {\"ok\":true}"),
        tokenizer=FakeTokenizer(),
        identity={"base_identity_hash": "base-sha", "adapters": {}},
    )
    with pytest.raises(ServiceError, match="single JSON"):
        bad_service.chat_completion({"model": "qwen3-battery-base", "messages": []})


def test_json_extractor_rejects_thinking_tags_prefix_and_suffix() -> None:
    assert extract_single_json_object('  {"ok": true}  ') == {"ok": True}
    for text in [
        '<think>x</think>{"ok":true}',
        'prefix {"ok":true}',
        '{"ok":true} suffix',
    ]:
        with pytest.raises(ServiceError, match="single JSON"):
            extract_single_json_object(text)


def test_health_metadata_reports_single_worker_identity() -> None:
    service = AuditQLoRAService(
        model=FakeModel(),
        tokenizer=FakeTokenizer(),
        identity={"base_identity_hash": "base-sha", "adapters": {"clean": "clean-sha"}},
    )

    assert service.health() == {
        "status": "ok",
        "worker_count": 1,
        "queue_count": 1,
        "base_identity_hash": "base-sha",
        "adapters": {"clean": "clean-sha"},
        "active_adapter": None,
    }


def test_hf_runtime_switches_adapters_and_decodes_only_generated_tokens() -> None:
    class RuntimeModel:
        device = "cuda:0"

        def __init__(self):
            self.calls = []

        def disable_adapter_layers(self):
            self.calls.append(("disable", None))

        def enable_adapter_layers(self):
            self.calls.append(("enable", None))

        def set_adapter(self, name):
            self.calls.append(("set", name))

        def generate(self, **kwargs):
            self.calls.append(("generate", kwargs))
            return [[10, 11, 12, 99, 100]]

    class RuntimeTokenizer:
        def __call__(self, prompt, **kwargs):
            return {"input_ids": [[10, 11, 12]], "attention_mask": [[1, 1, 1]]}

        def decode(self, tokens, **kwargs):
            assert tokens == [99, 100]
            return '{"ok":true}'

    model = RuntimeModel()
    runtime = HuggingFaceAdapterRuntime(model=model, tokenizer=RuntimeTokenizer())

    runtime.disable_adapter()
    runtime.set_adapter("clean")
    output = runtime.generate_json(
        "prompt",
        do_sample=False,
        max_new_tokens=128,
        stream=False,
    )

    assert output == '{"ok":true}'
    assert model.calls[:3] == [("disable", None), ("enable", None), ("set", "clean")]


def test_selection_backend_activates_named_checkpoint_and_returns_json(tmp_path) -> None:
    runtime = FakeModel('{"schema_version":"completion/v1"}')
    tokenizer = FakeTokenizer()

    def loader(**kwargs):
        return runtime, tokenizer

    backend = HuggingFaceSelectionBackend(runtime_loader=loader)
    backend.load(
        freeze_manifest={"base_model": {}},
        adapter_paths={"clean-246": tmp_path / "adapter"},
        model_cache=tmp_path / "models",
        gpu_index=0,
    )
    prediction = backend.generate(
        adapter_name="clean-246",
        row={
            "student_input": {
                "schema_version": "student-input/v1",
                "case_id": "parent:clean",
            }
        },
    )

    assert prediction == {"schema_version": "completion/v1"}
    assert ("set_adapter", "clean-246") in runtime.calls


def test_experiment_backend_can_disable_adapter_for_base(tmp_path) -> None:
    runtime = FakeModel('{"schema_version":"completion/v1"}')
    tokenizer = FakeTokenizer()
    backend = HuggingFaceExperimentBackend(
        runtime_loader=lambda **kwargs: (runtime, tokenizer)
    )
    backend.load(
        freeze_manifest={"base_model": {}},
        adapter_paths={"clean": tmp_path / "clean", "cfmut": tmp_path / "cfmut"},
        model_cache=tmp_path / "models",
        gpu_index=0,
    )

    backend.generate(
        model_name="qwen3-battery-base",
        row={"student_input": {"case_id": "parent:clean"}},
    )
    backend.generate(
        model_name="qwen3-battery-cfmut-lora",
        row={"student_input": {"case_id": "parent:clean"}},
    )

    assert ("disable_adapter", None) in runtime.calls
    assert ("set_adapter", "cfmut") in runtime.calls
