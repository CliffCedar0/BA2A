from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from .canonical import canonical_bytes, sha256_bytes, write_json_atomic


LORA_TARGET_MODULES = ("q_proj", "k_proj", "v_proj", "o_proj")


@dataclass(frozen=True)
class QLoRAHyperparameters:
    rank: int
    alpha: int
    dropout: float
    target_modules: tuple[str, ...]
    bias: str
    task_type: str


class HuggingFaceQLoRABackend:
    @staticmethod
    def training_arguments_kwargs(
        *,
        output_dir: Path,
        max_steps: int,
        gradient_accumulation_steps: int,
        first_save_step: int,
        seed: int,
        learning_rate: float,
    ) -> dict[str, Any]:
        return {
            "output_dir": str(output_dir),
            "per_device_train_batch_size": 1,
            "gradient_accumulation_steps": gradient_accumulation_steps,
            "max_steps": max_steps,
            "learning_rate": learning_rate,
            "lr_scheduler_type": "cosine",
            "warmup_ratio": 0.03,
            "bf16": True,
            "gradient_checkpointing": True,
            "logging_strategy": "steps",
            "logging_steps": 10,
            "save_strategy": "steps",
            "save_steps": first_save_step,
            "save_total_limit": None,
            "save_safetensors": True,
            "remove_unused_columns": False,
            "dataloader_drop_last": False,
            "dataloader_num_workers": 0,
            "report_to": [],
            "seed": seed,
            "data_seed": seed,
            "optim": "adamw_torch",
            "weight_decay": 0.0,
            "max_grad_norm": 1.0,
            "disable_tqdm": False,
        }

    def train(
        self,
        *,
        records: list[dict[str, Any]],
        plan: dict[str, Any],
        freeze_manifest: dict[str, Any],
        output_dir: Path,
        model_cache: Path,
        gpu_index: int,
        arm: str,
        seed: int,
        learning_rate: float,
        gradient_accumulation_steps: int,
        checkpoint_steps: list[int],
    ) -> dict[str, Any]:
        import torch
        from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
        from torch.utils.data import Dataset, SequentialSampler
        from transformers import (
            AutoModelForCausalLM,
            AutoTokenizer,
            BitsAndBytesConfig,
            Trainer,
            TrainingArguments,
        )
        from transformers.trainer_utils import get_last_checkpoint

        if not torch.cuda.is_available():
            raise RuntimeError("CUDA is required for QLoRA training")
        torch.cuda.set_device(gpu_index)
        torch.manual_seed(seed)
        torch.cuda.manual_seed_all(seed)
        enable_math_sdpa_only(torch)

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
        pad_token_id = int(tokenizer.pad_token_id)

        quantization_config = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_use_double_quant=True,
            bnb_4bit_compute_dtype=torch.bfloat16,
        )
        model = AutoModelForCausalLM.from_pretrained(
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
        model.config.use_cache = False
        model = prepare_model_for_kbit_training(
            model,
            use_gradient_checkpointing=True,
        )
        fixed = build_lora_config()
        model = get_peft_model(
            model,
            LoraConfig(
                r=fixed.rank,
                lora_alpha=fixed.alpha,
                lora_dropout=fixed.dropout,
                target_modules=list(fixed.target_modules),
                bias=fixed.bias,
                task_type=fixed.task_type,
            ),
        )
        trainable_parameters = sum(
            parameter.numel()
            for parameter in model.parameters()
            if parameter.requires_grad
        )
        total_parameters = sum(parameter.numel() for parameter in model.parameters())
        if not trainable_parameters:
            raise ValueError("QLoRA model has no trainable adapter parameters")

        ordered = ordered_records_for_plan(records, plan)
        sequence_length = int(plan["padded_sequence_length"])

        class PlanDataset(Dataset):
            def __len__(self) -> int:
                return len(ordered)

            def __getitem__(self, index: int) -> dict[str, Any]:
                return ordered[index]

        class FixedCollator:
            def __call__(self, examples: list[dict[str, Any]]) -> dict[str, Any]:
                padded = pad_fixed_batch(
                    examples,
                    sequence_length=sequence_length,
                    pad_token_id=pad_token_id,
                )
                return {
                    key: torch.tensor(value, dtype=torch.long)
                    for key, value in padded.items()
                }

        class SequentialTrainer(Trainer):
            def _get_train_sampler(self, train_dataset=None):
                dataset = train_dataset if train_dataset is not None else self.train_dataset
                return SequentialSampler(dataset)

        output_dir.mkdir(parents=True, exist_ok=True)
        arguments = TrainingArguments(
            **self.training_arguments_kwargs(
                output_dir=output_dir,
                max_steps=int(plan["optimizer_updates"]),
                gradient_accumulation_steps=gradient_accumulation_steps,
                first_save_step=int(checkpoint_steps[0]),
                seed=seed,
                learning_rate=learning_rate,
            )
        )
        trainer = SequentialTrainer(
            model=model,
            args=arguments,
            train_dataset=PlanDataset(),
            data_collator=FixedCollator(),
        )
        last_checkpoint = get_last_checkpoint(str(output_dir))
        if last_checkpoint and not (Path(last_checkpoint) / "trainer_state.json").is_file():
            last_checkpoint = None

        torch.cuda.reset_peak_memory_stats(gpu_index)
        start = time.monotonic()
        trainer.train(resume_from_checkpoint=last_checkpoint)
        torch.cuda.synchronize(gpu_index)
        wall_seconds = time.monotonic() - start

        final_step = int(plan["optimizer_updates"])
        final_checkpoint = output_dir / f"checkpoint-{final_step}"
        if not (final_checkpoint / "adapter_model.safetensors").is_file():
            final_checkpoint.mkdir(parents=True, exist_ok=True)
            model.save_pretrained(final_checkpoint, safe_serialization=True)
        base_identity = {
            "model_id": model_id,
            "revision": revision,
            "tokenizer_sha256": base["tokenizer_sha256"],
            "chat_template_sha256": base["chat_template_sha256"],
        }
        base_identity_hash = sha256_bytes(canonical_bytes(base_identity))
        for step in checkpoint_steps:
            checkpoint = output_dir / f"checkpoint-{step}"
            if not (checkpoint / "adapter_model.safetensors").is_file():
                raise ValueError(f"trainer did not save adapter checkpoint {step}")
            write_json_atomic(
                checkpoint / "base_identity.json",
                {
                    **base_identity,
                    "base_identity_hash": base_identity_hash,
                    "arm": arm,
                    "step": step,
                },
            )

        peak_memory_gib = torch.cuda.max_memory_allocated(gpu_index) / (1024**3)
        telemetry = {
            "schema_version": "audit-qlora-training-telemetry/v1",
            "arm": arm,
            "gpu_index": gpu_index,
            "wall_seconds": wall_seconds,
            "wall_hours": wall_seconds / 3600,
            "gpu_hours": wall_seconds / 3600,
            "peak_memory_gib": peak_memory_gib,
            "peak_reserved_memory_gib": torch.cuda.max_memory_reserved(gpu_index)
            / (1024**3),
            "trainable_parameters": trainable_parameters,
            "total_parameters": total_parameters,
            "trainable_fraction": trainable_parameters / total_parameters,
            "microbatches": len(ordered),
            "optimizer_updates": final_step,
            "sequence_length": sequence_length,
            "resumed_from_checkpoint": last_checkpoint,
            "base_identity_hash": base_identity_hash,
        }
        write_json_atomic(output_dir / "training-telemetry.json", telemetry)
        del trainer
        del model
        torch.cuda.empty_cache()
        return telemetry


def build_lora_config() -> QLoRAHyperparameters:
    return QLoRAHyperparameters(
        rank=8,
        alpha=16,
        dropout=0.05,
        target_modules=LORA_TARGET_MODULES,
        bias="none",
        task_type="CAUSAL_LM",
    )


def mark_only_lora_trainable(model: Any) -> list[str]:
    trainable: list[str] = []
    for name, parameter in model.named_parameters():
        is_lora = _is_lora_parameter(name)
        parameter.requires_grad = is_lora
        if is_lora:
            trainable.append(name)
    if not trainable:
        raise ValueError("no LoRA parameters found")
    return trainable


def completion_mean_loss(
    token_losses: list[list[float]],
    labels: list[list[int]],
    *,
    ignore_index: int = -100,
) -> float:
    if len(token_losses) != len(labels):
        raise ValueError("token_losses and labels must have the same batch size")
    row_means: list[float] = []
    for row_losses, row_labels in zip(token_losses, labels):
        if len(row_losses) != len(row_labels):
            raise ValueError("loss and label rows must have the same length")
        active = [
            float(loss)
            for loss, label in zip(row_losses, row_labels)
            if int(label) != ignore_index
        ]
        if not active:
            raise ValueError("each record must contain at least one completion token")
        row_means.append(sum(active) / len(active))
    return sum(row_means) / len(row_means)


def enable_math_sdpa_only(torch_module: Any | None = None) -> dict[str, Any]:
    if torch_module is None:
        import torch as torch_module  # type: ignore[no-redef]

    cuda_backends = torch_module.backends.cuda
    cuda_backends.enable_flash_sdp(False)
    cuda_backends.enable_mem_efficient_sdp(False)
    cuda_backends.enable_math_sdp(True)
    return {
        "flash_sdp": False,
        "mem_efficient_sdp": False,
        "math_sdp": True,
        "attn_implementation": "sdpa",
    }


def save_adapter_checkpoint(
    output_dir: Path | str,
    *,
    adapter_state: dict[str, Any],
    manifest: dict[str, Any],
) -> dict[str, Path]:
    if not adapter_state:
        raise ValueError("adapter_state must not be empty")
    non_adapter = [name for name in adapter_state if not _is_lora_parameter(name)]
    if non_adapter:
        raise ValueError(f"non-adapter weights cannot be saved: {sorted(non_adapter)}")

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    adapter_model = output_dir / "adapter_model.safetensors"
    adapter_payload = {
        "format": "adapter-only-json-standin",
        "state": adapter_state,
    }
    adapter_model.write_bytes(canonical_bytes(adapter_payload))
    adapter_config = dict(manifest)
    adapter_config.update(
        {
            "peft_type": "LORA",
            "task_type": "CAUSAL_LM",
            "adapter_model_sha256": sha256_bytes(adapter_model.read_bytes()),
            "qlora_hyperparameters": asdict(build_lora_config()),
        }
    )
    write_json_atomic(output_dir / "adapter_config.json", adapter_config)
    return {
        "adapter_model": adapter_model,
        "adapter_config": output_dir / "adapter_config.json",
    }


def assert_adapter_base_identity(
    adapter_manifest: dict[str, Any],
    *,
    expected_base_identity_hash: str,
) -> None:
    actual = adapter_manifest.get("base_identity_hash")
    if actual != expected_base_identity_hash:
        raise ValueError(
            "adapter base identity mismatch: "
            f"expected {expected_base_identity_hash}, got {actual}"
        )


def build_bitsandbytes_config_kwargs() -> dict[str, Any]:
    return {
        "load_in_4bit": True,
        "bnb_4bit_quant_type": "nf4",
        "bnb_4bit_use_double_quant": True,
        "bnb_4bit_compute_dtype": "bfloat16",
    }


def ordered_records_for_plan(
    records: list[dict[str, Any]],
    plan: dict[str, Any],
) -> list[dict[str, Any]]:
    index: dict[str, dict[str, Any]] = {}
    for record in records:
        record_id = str(record["record_id"])
        if record_id in index:
            raise ValueError(f"duplicate SFT record_id: {record_id}")
        index[record_id] = record
    ordered = []
    for microbatch in plan["microbatches"]:
        record_id = str(microbatch["record_id"])
        try:
            ordered.append(index[record_id])
        except KeyError as exc:
            raise ValueError(f"training plan references missing record: {record_id}") from exc
    return ordered


def pad_fixed_batch(
    records: list[dict[str, Any]],
    *,
    sequence_length: int,
    pad_token_id: int,
) -> dict[str, list[list[int]]]:
    if sequence_length <= 0:
        raise ValueError("sequence_length must be positive")
    batch = {"input_ids": [], "labels": [], "attention_mask": []}
    for record in records:
        input_ids = [int(value) for value in record["input_ids"]]
        labels = [int(value) for value in record["labels"]]
        if len(input_ids) != len(labels):
            raise ValueError("input_ids and labels must have equal length")
        if len(input_ids) > sequence_length:
            raise ValueError(
                f"record exceeds fixed sequence length {sequence_length}"
            )
        padding = sequence_length - len(input_ids)
        batch["input_ids"].append(input_ids + [int(pad_token_id)] * padding)
        batch["labels"].append(labels + [-100] * padding)
        batch["attention_mask"].append([1] * len(input_ids) + [0] * padding)
    return batch


def _is_lora_parameter(name: str) -> bool:
    lowered = name.lower()
    return ".lora_" in lowered or lowered.startswith("lora_") or "lora_" in lowered
