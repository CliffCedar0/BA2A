from __future__ import annotations

import json
import platform
import subprocess
import sys
import urllib.request
from copy import deepcopy
from datetime import datetime, timezone
from importlib import metadata
from pathlib import Path
from typing import Any, Callable, Protocol

from .canonical import canonical_bytes, sha256_bytes, write_json_atomic


class ModelIdentityResolver(Protocol):
    def resolve_hf_model(self, model_id: str) -> dict[str, Any]:
        ...

    def resolve_teacher_model(self, tag: str) -> dict[str, Any]:
        ...

    def runtime_identity(self) -> dict[str, Any]:
        ...


class ServerModelIdentityResolver:
    def __init__(
        self,
        *,
        hf_endpoint: str = "https://huggingface.co",
        ollama_endpoint: str = "http://127.0.0.1:11434",
        http_json: Callable[[str], Any] | None = None,
        http_bytes: Callable[[str], bytes] | None = None,
        run_command: Callable[[list[str]], str] | None = None,
        package_version: Callable[[str], str] | None = None,
    ) -> None:
        self.hf_endpoint = hf_endpoint.rstrip("/")
        self.ollama_endpoint = ollama_endpoint.rstrip("/")
        self._http_json = http_json or _http_json
        self._http_bytes = http_bytes or _http_bytes
        self._run_command = run_command or _run_command
        self._package_version = package_version or _package_version

    def resolve_hf_model(self, model_id: str) -> dict[str, Any]:
        api_url = f"{self.hf_endpoint}/api/models/{model_id}?blobs=true"
        payload = self._http_json(api_url)
        revision = payload.get("sha")
        if not isinstance(revision, str) or not revision:
            raise ValueError("HF model API did not return a concrete revision")
        siblings = payload.get("siblings")
        if not isinstance(siblings, list) or not siblings:
            raise ValueError("HF model API did not return file identities")
        files: dict[str, str] = {}
        for sibling in siblings:
            if not isinstance(sibling, dict):
                continue
            name = sibling.get("rfilename")
            lfs = sibling.get("lfs")
            identity = lfs.get("oid") if isinstance(lfs, dict) else None
            identity = identity or sibling.get("blobId")
            if isinstance(name, str) and isinstance(identity, str) and identity:
                files[name] = identity
        if not files:
            raise ValueError("HF model file identities are empty")

        tokenizer_files = {
            name: identity
            for name, identity in files.items()
            if name.startswith(("tokenizer", "vocab", "merges", "special_tokens"))
        }
        if not tokenizer_files:
            raise ValueError("HF tokenizer file identities are empty")
        tokenizer_sha256 = sha256_bytes(canonical_bytes(tokenizer_files))

        tokenizer_config_url = (
            f"{self.hf_endpoint}/{model_id}/resolve/{revision}/tokenizer_config.json"
        )
        tokenizer_config_bytes = self._http_bytes(tokenizer_config_url)
        tokenizer_config = json.loads(tokenizer_config_bytes)
        chat_template = tokenizer_config.get("chat_template")
        if chat_template is None:
            raise ValueError("HF tokenizer config has no chat_template")
        chat_template_sha256 = sha256_bytes(canonical_bytes(chat_template))
        return {
            "model_id": model_id,
            "revision": revision,
            "files": dict(sorted(files.items())),
            "tokenizer_files": dict(sorted(tokenizer_files.items())),
            "tokenizer_sha256": tokenizer_sha256,
            "tokenizer_config_file_sha256": sha256_bytes(tokenizer_config_bytes),
            "chat_template_sha256": chat_template_sha256,
        }

    def resolve_teacher_model(self, tag: str) -> dict[str, Any]:
        payload = self._http_json(f"{self.ollama_endpoint}/api/tags")
        models = payload.get("models")
        if not isinstance(models, list):
            raise ValueError("Ollama tags response has no models list")
        selected = next(
            (
                item
                for item in models
                if isinstance(item, dict)
                and (item.get("name") == tag or item.get("model") == tag)
            ),
            None,
        )
        if selected is None:
            raise ValueError(f"Ollama teacher model is not installed: {tag}")
        digest = selected.get("digest")
        if not isinstance(digest, str) or not digest:
            raise ValueError("Ollama teacher digest is missing")
        modelfile = self._run_command(["ollama", "show", tag, "--modelfile"])
        server_version = self._run_command(["ollama", "--version"]).strip()
        return {
            "tag": tag,
            "digest": digest if digest.startswith("sha256:") else f"sha256:{digest}",
            "size_bytes": selected.get("size"),
            "details": selected.get("details", {}),
            "modelfile_sha256": sha256_bytes(modelfile.encode("utf-8")),
            "server_version": server_version,
        }

    def runtime_identity(self) -> dict[str, Any]:
        query = [
            "nvidia-smi",
            "--query-gpu=index,name,uuid,memory.total,memory.free,driver_version",
            "--format=csv,noheader,nounits",
        ]
        gpu_rows = []
        for line in self._run_command(query).splitlines():
            values = [value.strip() for value in line.split(",")]
            if len(values) != 6:
                raise ValueError(f"unexpected nvidia-smi row: {line}")
            gpu_rows.append(
                {
                    "index": int(values[0]),
                    "name": values[1],
                    "uuid": values[2],
                    "memory_total_mib": int(values[3]),
                    "memory_free_mib": int(values[4]),
                    "driver_version": values[5],
                }
            )
        package_names = (
            "torch",
            "transformers",
            "peft",
            "accelerate",
            "bitsandbytes",
            "safetensors",
            "numpy",
            "scikit-learn",
            "fastapi",
            "uvicorn",
            "openai",
            "joblib",
        )
        return {
            "python": sys.version.split()[0],
            "platform": platform.platform(),
            "cuda": "nvidia-smi",
            "gpus": gpu_rows,
            "packages": {
                name: self._package_version(name) for name in package_names
            },
        }


GENERATION_SETTINGS = {
    "do_sample": False,
    "enable_thinking": False,
    "max_new_tokens": 1024,
    "temperature": None,
    "top_k": None,
    "top_p": None,
}

SDPA_SETTINGS = {
    "allow_attention_mask_unpadding": False,
    "attn_implementation": "sdpa",
    "enable_flash_sdp": False,
    "enable_math_sdp": True,
    "enable_mem_efficient_sdp": False,
}


def build_model_freeze_manifest(
    resolver: ModelIdentityResolver,
    *,
    base_model_id: str = "Qwen/Qwen3-8B",
    teacher_tag: str = "gpt-oss:20b",
) -> dict[str, Any]:
    base_model = resolver.resolve_hf_model(base_model_id)
    _require_string(base_model, "revision", "HF revision")
    files = base_model.get("files")
    if not isinstance(files, dict) or not files:
        raise ValueError("HF model files must include concrete hashes")
    _require_string(base_model, "tokenizer_sha256", "tokenizer hash")
    _require_string(base_model, "chat_template_sha256", "chat template hash")

    teacher_model = resolver.resolve_teacher_model(teacher_tag)
    digest = _require_string(teacher_model, "digest", "teacher digest")
    if not digest.startswith("sha256:"):
        raise ValueError("teacher digest must be a sha256: value")
    _require_string(teacher_model, "modelfile_sha256", "teacher Modelfile hash")
    _require_string(teacher_model, "server_version", "teacher server version")

    return {
        "schema_version": "audit-qlora-model-freeze/v1",
        "base_model": base_model,
        "teacher_model": teacher_model,
        "generation": dict(GENERATION_SETTINGS),
        "sdpa": dict(SDPA_SETTINGS),
        "runtime": resolver.runtime_identity(),
        "approval": None,
    }


def freeze_models(
    output_dir: Path,
    resolver: ModelIdentityResolver,
    *,
    approve_freeze: bool = False,
    operator: str | None = None,
    approved_at: str | None = None,
) -> dict[str, Any]:
    manifest = build_model_freeze_manifest(resolver)
    output_dir.mkdir(parents=True, exist_ok=True)
    pending_path = output_dir / "model-freeze-manifest.pending.json"
    write_json_atomic(pending_path, manifest)

    if not approve_freeze:
        raise PermissionError(
            "model freeze manifest written; rerun approve-freeze with human approval"
        )

    approved = approve_freeze_manifest(
        manifest,
        operator=operator or "",
        approved_at=approved_at,
    )
    write_json_atomic(output_dir / "model-freeze-manifest.json", approved)
    return approved


def approve_freeze_manifest(
    pending_manifest: dict[str, Any],
    *,
    operator: str,
    approved_at: str | None = None,
) -> dict[str, Any]:
    if not operator.strip():
        raise ValueError("operator is required for model freeze approval")
    approved = deepcopy(pending_manifest)
    approved["approval"] = {
        "operator": operator,
        "approved_at": approved_at or _utc_now(),
    }
    return approved


def _require_string(data: dict[str, Any], key: str, label: str) -> str:
    value = data.get(key)
    if not isinstance(value, str) or not value:
        raise ValueError(f"{label} is required")
    return value


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _http_bytes(url: str) -> bytes:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "batteryclaw-audit-qlora/1"},
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


def _http_json(url: str) -> Any:
    return json.loads(_http_bytes(url))


def _run_command(args: list[str]) -> str:
    return subprocess.run(
        args,
        check=True,
        capture_output=True,
        text=True,
    ).stdout


def _package_version(name: str) -> str:
    try:
        return metadata.version(name)
    except metadata.PackageNotFoundError:
        return "missing"
