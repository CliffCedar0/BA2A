from __future__ import annotations

import json

import pytest

from batteryclaw.audit_qlora.preflight import (
    ServerModelIdentityResolver,
    approve_freeze_manifest,
    build_model_freeze_manifest,
    freeze_models,
)


class FakeResolver:
    def __init__(
        self,
        *,
        hf_revision: str | None = "abc123",
        teacher_digest: str | None = "sha256:teacher",
    ) -> None:
        self.hf_revision = hf_revision
        self.teacher_digest = teacher_digest

    def resolve_hf_model(self, model_id: str) -> dict[str, object]:
        return {
            "model_id": model_id,
            "revision": self.hf_revision,
            "files": {
                "config.json": "sha256:config",
                "tokenizer.json": "sha256:tokenizer",
            },
            "tokenizer_sha256": "sha256:tokenizer",
            "chat_template_sha256": "sha256:chat-template",
        }

    def resolve_teacher_model(self, tag: str) -> dict[str, object]:
        return {
            "tag": tag,
            "digest": self.teacher_digest,
            "modelfile_sha256": "sha256:modelfile",
            "server_version": "ollama-0.9.0",
        }

    def runtime_identity(self) -> dict[str, object]:
        return {
            "cuda": "not-available-in-unit-test",
            "gpus": [],
            "packages": {
                "torch": "not-imported",
            },
        }


def test_freeze_manifest_requires_pinned_hf_revision() -> None:
    with pytest.raises(ValueError, match="HF revision"):
        build_model_freeze_manifest(FakeResolver(hf_revision=None))


def test_freeze_manifest_rejects_teacher_tag_without_digest() -> None:
    with pytest.raises(ValueError, match="teacher digest"):
        build_model_freeze_manifest(FakeResolver(teacher_digest=None))


def test_freeze_manifest_records_generation_and_runtime_identity() -> None:
    manifest = build_model_freeze_manifest(FakeResolver())

    assert manifest["base_model"]["model_id"] == "Qwen/Qwen3-8B"
    assert manifest["base_model"]["revision"] == "abc123"
    assert manifest["teacher_model"]["tag"] == "gpt-oss:20b"
    assert manifest["teacher_model"]["digest"] == "sha256:teacher"
    assert manifest["generation"] == {
        "do_sample": False,
        "enable_thinking": False,
        "max_new_tokens": 1024,
        "temperature": None,
        "top_k": None,
        "top_p": None,
    }
    assert manifest["sdpa"] == {
        "allow_attention_mask_unpadding": False,
        "attn_implementation": "sdpa",
        "enable_flash_sdp": False,
        "enable_math_sdp": True,
        "enable_mem_efficient_sdp": False,
    }
    assert manifest["runtime"]["cuda"] == "not-available-in-unit-test"
    assert manifest["approval"] is None


def test_freeze_models_writes_pending_and_requires_explicit_approval(tmp_path) -> None:
    with pytest.raises(PermissionError, match="approve-freeze"):
        freeze_models(tmp_path, FakeResolver(), approve_freeze=False)

    pending_path = tmp_path / "model-freeze-manifest.pending.json"
    assert pending_path.exists()
    pending = json.loads(pending_path.read_text(encoding="utf-8"))
    assert pending["approval"] is None

    with pytest.raises(ValueError, match="operator"):
        approve_freeze_manifest(pending, operator="")

    approved = approve_freeze_manifest(
        pending,
        operator="unit-test",
        approved_at="2026-07-12T00:00:00Z",
    )
    assert approved["approval"] == {
        "operator": "unit-test",
        "approved_at": "2026-07-12T00:00:00Z",
    }


def test_server_resolver_freezes_hf_ollama_and_gpu_identities() -> None:
    def http_json(url: str):
        if url.endswith("/api/models/Qwen/Qwen3-8B?blobs=true"):
            return {
                "sha": "hf-commit-123",
                "siblings": [
                    {"rfilename": "config.json", "blobId": "blob-config"},
                    {
                        "rfilename": "model-00001-of-00004.safetensors",
                        "lfs": {"oid": "sha256:weight-1"},
                    },
                    {"rfilename": "tokenizer.json", "blobId": "blob-tokenizer"},
                    {
                        "rfilename": "tokenizer_config.json",
                        "blobId": "blob-tokenizer-config",
                    },
                ],
            }
        if url == "http://127.0.0.1:11434/api/tags":
            return {
                "models": [
                    {
                        "name": "gpt-oss:20b",
                        "digest": "teacher-digest",
                        "size": 123,
                        "details": {"parameter_size": "20.9B"},
                    }
                ]
            }
        raise AssertionError(url)

    def http_bytes(url: str) -> bytes:
        assert "tokenizer_config.json" in url
        return json.dumps({"chat_template": "{{ messages }}"}).encode()

    command_outputs = {
        ("ollama", "show", "gpt-oss:20b", "--modelfile"): "FROM sha256-teacher\n",
        ("ollama", "--version"): "ollama version is 0.20.2\n",
        (
            "nvidia-smi",
            "--query-gpu=index,name,uuid,memory.total,memory.free,driver_version",
            "--format=csv,noheader,nounits",
        ): "0, RTX 6000 Ada, GPU-0, 49140, 27513, 570.0\n",
    }

    resolver = ServerModelIdentityResolver(
        http_json=http_json,
        http_bytes=http_bytes,
        run_command=lambda args: command_outputs[tuple(args)],
        package_version=lambda name: {"torch": "2.7.0"}.get(name, "missing"),
    )

    hf = resolver.resolve_hf_model("Qwen/Qwen3-8B")
    teacher = resolver.resolve_teacher_model("gpt-oss:20b")
    runtime = resolver.runtime_identity()

    assert hf["revision"] == "hf-commit-123"
    assert hf["files"]["model-00001-of-00004.safetensors"] == (
        "sha256:weight-1"
    )
    assert len(hf["tokenizer_sha256"]) == 64
    assert len(hf["chat_template_sha256"]) == 64
    assert teacher["digest"] == "sha256:teacher-digest"
    assert teacher["server_version"] == "ollama version is 0.20.2"
    assert runtime["gpus"][0]["uuid"] == "GPU-0"
    assert runtime["packages"]["torch"] == "2.7.0"
