from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from .canonical import canonical_bytes


LOGICAL_MODEL_ADAPTERS = {
    "qwen3-battery-base": None,
    "qwen3-battery-clean-lora": "clean",
    "qwen3-battery-cfmut-lora": "cfmut",
}


class ServiceError(RuntimeError):
    pass


class HuggingFaceAdapterRuntime:
    def __init__(self, *, model: Any, tokenizer: Any) -> None:
        self.model = model
        self.tokenizer = tokenizer

    def disable_adapter(self) -> None:
        self.model.disable_adapter_layers()

    def set_adapter(self, name: str) -> None:
        self.model.enable_adapter_layers()
        self.model.set_adapter(name)

    def generate_json(
        self,
        prompt: str,
        *,
        do_sample: bool,
        max_new_tokens: int,
        stream: bool,
    ) -> str:
        if stream:
            raise ServiceError("streaming is not supported")
        encoded = self.tokenizer(prompt, return_tensors="pt", add_special_tokens=False)
        device = getattr(self.model, "device", None)
        if device is not None:
            encoded = {
                key: value.to(device) if hasattr(value, "to") else value
                for key, value in encoded.items()
            }
        input_length = len(encoded["input_ids"][0])
        output = self.model.generate(
            **encoded,
            do_sample=do_sample,
            max_new_tokens=max_new_tokens,
            use_cache=True,
            pad_token_id=self.tokenizer.pad_token_id
            if getattr(self.tokenizer, "pad_token_id", None) is not None
            else getattr(self.tokenizer, "eos_token_id", None),
        )
        generated = output[0][input_length:]
        if hasattr(generated, "tolist"):
            generated = generated.tolist()
        return self.tokenizer.decode(
            generated,
            skip_special_tokens=True,
            clean_up_tokenization_spaces=False,
        ).strip()


def load_hf_adapter_runtime(
    *,
    freeze_manifest: dict[str, Any],
    adapter_paths: dict[str, Path],
    model_cache: Path,
    gpu_index: int,
) -> tuple[HuggingFaceAdapterRuntime, Any]:
    if not adapter_paths:
        raise ValueError("at least one adapter is required for shared-base service")
    import torch
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

    torch.cuda.set_device(gpu_index)
    base = freeze_manifest["base_model"]
    model_id = str(base["model_id"])
    revision = str(base["revision"])
    tokenizer = AutoTokenizer.from_pretrained(
        model_id,
        revision=revision,
        cache_dir=str(model_cache),
        trust_remote_code=False,
    )
    if tokenizer.pad_token_id is None:
        tokenizer.pad_token = tokenizer.eos_token
    quantization_config = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_use_double_quant=True,
        bnb_4bit_compute_dtype=torch.bfloat16,
    )
    base_model = AutoModelForCausalLM.from_pretrained(
        model_id,
        revision=revision,
        cache_dir=str(model_cache),
        trust_remote_code=False,
        quantization_config=quantization_config,
        torch_dtype=torch.bfloat16,
        attn_implementation="sdpa",
        device_map={"": gpu_index},
        low_cpu_mem_usage=True,
    )
    first_name, first_path = next(iter(adapter_paths.items()))
    model = PeftModel.from_pretrained(
        base_model,
        str(first_path),
        adapter_name=first_name,
        is_trainable=False,
    )
    for name, path in list(adapter_paths.items())[1:]:
        model.load_adapter(str(path), adapter_name=name, is_trainable=False)
    model.eval()
    return HuggingFaceAdapterRuntime(model=model, tokenizer=tokenizer), tokenizer


class HuggingFaceSelectionBackend:
    def __init__(self, *, runtime_loader=load_hf_adapter_runtime) -> None:
        self.runtime_loader = runtime_loader
        self.runtime: Any | None = None
        self.tokenizer: Any | None = None

    def load(
        self,
        *,
        freeze_manifest: dict[str, Any],
        adapter_paths: dict[str, Path],
        model_cache: Path,
        gpu_index: int,
    ) -> None:
        self.runtime, self.tokenizer = self.runtime_loader(
            freeze_manifest=freeze_manifest,
            adapter_paths=adapter_paths,
            model_cache=model_cache,
            gpu_index=gpu_index,
        )

    def generate(
        self,
        *,
        adapter_name: str,
        row: dict[str, Any],
    ) -> dict[str, Any]:
        if self.runtime is None or self.tokenizer is None:
            raise RuntimeError("selection backend is not loaded")
        self.runtime.set_adapter(adapter_name)
        return self._generate_row(row)

    def _generate_row(self, row: dict[str, Any]) -> dict[str, Any]:
        if self.runtime is None or self.tokenizer is None:
            raise RuntimeError("selection backend is not loaded")
        messages = [
            {
                "role": "system",
                "content": (
                    "You are a battery audit generator. Return only the required "
                    "JSON object."
                ),
            },
            {
                "role": "user",
                "content": canonical_bytes(row["student_input"]).decode("utf-8"),
            },
        ]
        prompt = self.tokenizer.apply_chat_template(
            messages,
            tokenize=False,
            add_generation_prompt=True,
            enable_thinking=False,
        )
        raw = self.runtime.generate_json(
            prompt,
            do_sample=False,
            max_new_tokens=1024,
            stream=False,
        )
        return extract_single_json_object(raw)

    def close(self) -> None:
        self.runtime = None
        self.tokenizer = None
        try:
            import torch

            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except ImportError:
            pass


class HuggingFaceExperimentBackend(HuggingFaceSelectionBackend):
    def generate(
        self,
        *,
        model_name: str,
        row: dict[str, Any],
    ) -> dict[str, Any]:
        if self.runtime is None:
            raise RuntimeError("experiment backend is not loaded")
        adapter = LOGICAL_MODEL_ADAPTERS.get(model_name)
        if model_name not in LOGICAL_MODEL_ADAPTERS:
            raise ValueError(f"unknown logical model: {model_name}")
        if adapter is None:
            self.runtime.disable_adapter()
        else:
            self.runtime.set_adapter(adapter)
        return self._generate_row(row)


class AuditQLoRAService:
    def __init__(
        self,
        *,
        model: Any,
        tokenizer: Any,
        identity: dict[str, Any],
        max_new_tokens: int = 1024,
    ) -> None:
        self.model = model
        self.tokenizer = tokenizer
        self.identity = dict(identity)
        self.max_new_tokens = max_new_tokens
        self.active_adapter: str | None = None
        self.adapter_events: list[dict[str, str]] = []
        self.worker_count = 1
        self.queue_count = 1

    def chat_completion(self, request: dict[str, Any]) -> dict[str, Any]:
        if request.get("stream") is True:
            raise ServiceError("streaming is not supported")
        model_name = str(request.get("model", ""))
        if model_name not in LOGICAL_MODEL_ADAPTERS:
            raise ServiceError(f"unknown model: {model_name}")

        adapter = LOGICAL_MODEL_ADAPTERS[model_name]
        self._activate_adapter(adapter)
        prompt = self.tokenizer.apply_chat_template(
            request.get("messages", []),
            tokenize=False,
            add_generation_prompt=True,
            enable_thinking=False,
        )
        raw = self.model.generate_json(
            prompt,
            do_sample=False,
            max_new_tokens=self.max_new_tokens,
            stream=False,
        )
        parsed = extract_single_json_object(raw)
        content = json.dumps(
            parsed,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        return {
            "object": "chat.completion",
            "model": model_name,
            "identity": self._active_identity(adapter),
            "choices": [
                {
                    "index": 0,
                    "message": {
                        "role": "assistant",
                        "content": content,
                    },
                    "finish_reason": "stop",
                }
            ],
        }

    def health(self) -> dict[str, Any]:
        return {
            "status": "ok",
            "worker_count": self.worker_count,
            "queue_count": self.queue_count,
            "base_identity_hash": self.identity.get("base_identity_hash"),
            "adapters": self.identity.get("adapters", {}),
            "active_adapter": self.active_adapter,
        }

    def _activate_adapter(self, adapter: str | None) -> None:
        if adapter is None:
            self.model.disable_adapter()
            self.active_adapter = None
            return
        if self.active_adapter == adapter:
            return
        self.model.set_adapter(adapter)
        self.active_adapter = adapter
        self.adapter_events.append({"adapter": adapter, "action": "activate"})

    def _active_identity(self, adapter: str | None) -> dict[str, Any]:
        return {
            "base_identity_hash": self.identity.get("base_identity_hash"),
            "adapter": adapter,
            "adapter_hash": (
                self.identity.get("adapters", {}).get(adapter) if adapter else None
            ),
            "max_new_tokens": self.max_new_tokens,
            "enable_thinking": False,
        }


def extract_single_json_object(text: str) -> dict[str, Any]:
    stripped = text.strip()
    lowered = stripped.lower()
    if "<think" in lowered or "</think>" in lowered:
        raise ServiceError("response must be a single JSON object without thinking text")
    if not stripped.startswith("{") or not stripped.endswith("}"):
        raise ServiceError("response must be a single JSON object")
    try:
        parsed = json.loads(stripped)
    except json.JSONDecodeError as exc:
        raise ServiceError(f"response must be a single JSON object: {exc}") from exc
    if not isinstance(parsed, dict):
        raise ServiceError("response must be a single JSON object")
    return parsed


class LifecycleLock:
    def __init__(self, path: Path | str, *, owner: str):
        self.path = Path(path)
        self.owner = owner
        self._fd: int | None = None

    def __enter__(self) -> "LifecycleLock":
        self.path.parent.mkdir(parents=True, exist_ok=True)
        flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY
        try:
            self._fd = os.open(self.path, flags, 0o600)
        except FileExistsError as exc:
            raise ServiceError(f"lifecycle lock already held: {self.path}") from exc
        os.write(self._fd, self.owner.encode("utf-8"))
        return self

    def __exit__(self, exc_type, exc, traceback) -> None:  # noqa: ANN001
        if self._fd is not None:
            os.close(self._fd)
            self._fd = None
        try:
            self.path.unlink()
        except FileNotFoundError:
            pass

    @staticmethod
    def validate_worker_config(*, workers: int, reload: bool) -> None:
        if workers != 1:
            raise ServiceError("audit qlora service must run with exactly one worker")
        if reload:
            raise ServiceError("uvicorn reload is forbidden for the single-owner service")
