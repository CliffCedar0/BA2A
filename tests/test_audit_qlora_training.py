from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from batteryclaw.audit_qlora.training import (
    HuggingFaceQLoRABackend,
    LORA_TARGET_MODULES,
    QLoRAHyperparameters,
    assert_adapter_base_identity,
    build_lora_config,
    completion_mean_loss,
    enable_math_sdpa_only,
    mark_only_lora_trainable,
    ordered_records_for_plan,
    pad_fixed_batch,
    save_adapter_checkpoint,
)


class FakeParameter:
    def __init__(self) -> None:
        self.requires_grad = True


class FakeModel:
    def __init__(self) -> None:
        self.params = {
            "model.layers.0.self_attn.q_proj.weight": FakeParameter(),
            "model.layers.0.self_attn.q_proj.lora_A.default.weight": FakeParameter(),
            "model.layers.0.self_attn.q_proj.lora_B.default.weight": FakeParameter(),
            "lm_head.weight": FakeParameter(),
        }

    def named_parameters(self):
        return list(self.params.items())


def test_lora_config_is_fixed_attention_only_rank8() -> None:
    config = build_lora_config()

    assert LORA_TARGET_MODULES == ("q_proj", "k_proj", "v_proj", "o_proj")
    assert config == QLoRAHyperparameters(
        rank=8,
        alpha=16,
        dropout=0.05,
        target_modules=LORA_TARGET_MODULES,
        bias="none",
        task_type="CAUSAL_LM",
    )


def test_only_lora_parameters_are_trainable() -> None:
    model = FakeModel()

    trainable = mark_only_lora_trainable(model)

    assert trainable == [
        "model.layers.0.self_attn.q_proj.lora_A.default.weight",
        "model.layers.0.self_attn.q_proj.lora_B.default.weight",
    ]
    assert model.params["model.layers.0.self_attn.q_proj.weight"].requires_grad is False
    assert model.params["lm_head.weight"].requires_grad is False
    assert (
        model.params[
            "model.layers.0.self_attn.q_proj.lora_A.default.weight"
        ].requires_grad
        is True
    )


def test_completion_mean_loss_averages_per_record_before_batch() -> None:
    losses = [
        [10.0, 2.0, 4.0, 100.0],
        [20.0, 8.0, 100.0, 100.0],
    ]
    labels = [
        [-100, 1, 1, -100],
        [-100, 1, -100, -100],
    ]

    assert completion_mean_loss(losses, labels) == pytest.approx(
        ((2.0 + 4.0) / 2 + 8.0) / 2
    )


def test_enable_math_sdpa_only_disables_other_backends() -> None:
    calls: list[tuple[str, bool]] = []
    fake_torch = SimpleNamespace(
        backends=SimpleNamespace(
            cuda=SimpleNamespace(
                enable_flash_sdp=lambda value: calls.append(("flash", value)),
                enable_mem_efficient_sdp=lambda value: calls.append(
                    ("mem_efficient", value)
                ),
                enable_math_sdp=lambda value: calls.append(("math", value)),
            )
        )
    )

    state = enable_math_sdpa_only(fake_torch)

    assert calls == [("flash", False), ("mem_efficient", False), ("math", True)]
    assert state == {
        "flash_sdp": False,
        "mem_efficient_sdp": False,
        "math_sdp": True,
        "attn_implementation": "sdpa",
    }


def test_save_adapter_checkpoint_writes_adapter_only_files(tmp_path: Path) -> None:
    saved = save_adapter_checkpoint(
        tmp_path,
        adapter_state={
            "base_model.model.layers.0.self_attn.q_proj.lora_A.default.weight": [[1.0]],
            "base_model.model.layers.0.self_attn.q_proj.lora_B.default.weight": [[2.0]],
        },
        manifest={
            "base_identity_hash": "base-sha",
            "step": 246,
        },
    )

    assert saved["adapter_model"].name == "adapter_model.safetensors"
    assert saved["adapter_config"].name == "adapter_config.json"
    assert not (tmp_path / "pytorch_model.bin").exists()
    manifest = json.loads((tmp_path / "adapter_config.json").read_text(encoding="utf-8"))
    assert manifest["base_identity_hash"] == "base-sha"


def test_save_adapter_checkpoint_rejects_base_weights(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="non-adapter"):
        save_adapter_checkpoint(
            tmp_path,
            adapter_state={"model.layers.0.self_attn.q_proj.weight": [[1.0]]},
            manifest={"base_identity_hash": "base-sha"},
        )


def test_mismatched_base_identity_fails_before_training() -> None:
    assert_adapter_base_identity(
        {"base_identity_hash": "base-sha"},
        expected_base_identity_hash="base-sha",
    )
    with pytest.raises(ValueError, match="base identity"):
        assert_adapter_base_identity(
            {"base_identity_hash": "other-sha"},
            expected_base_identity_hash="base-sha",
        )


def test_ordered_records_follow_every_explicit_microbatch_repeat() -> None:
    records = [
        {"record_id": "parent-1:clean", "input_ids": [1], "labels": [1]},
        {"record_id": "parent-1:hard_negative", "input_ids": [2], "labels": [2]},
    ]
    plan = {
        "microbatches": [
            {"record_id": "parent-1:clean"},
            {"record_id": "parent-1:clean"},
            {"record_id": "parent-1:hard_negative"},
        ]
    }

    ordered = ordered_records_for_plan(records, plan)

    assert [row["record_id"] for row in ordered] == [
        "parent-1:clean",
        "parent-1:clean",
        "parent-1:hard_negative",
    ]


def test_pad_fixed_batch_uses_fixed_shape_and_completion_mask() -> None:
    batch = pad_fixed_batch(
        [
            {"input_ids": [10, 11, 12], "labels": [-100, 11, 12]},
            {"input_ids": [20, 21], "labels": [-100, 21]},
        ],
        sequence_length=4,
        pad_token_id=0,
    )

    assert batch == {
        "input_ids": [[10, 11, 12, 0], [20, 21, 0, 0]],
        "labels": [[-100, 11, 12, -100], [-100, 21, -100, -100]],
        "attention_mask": [[1, 1, 1, 0], [1, 1, 0, 0]],
    }


def test_hf_backend_arguments_freeze_equal_compute_training_behavior() -> None:
    kwargs = HuggingFaceQLoRABackend.training_arguments_kwargs(
        output_dir=Path("/tmp/train"),
        max_steps=983,
        gradient_accumulation_steps=6,
        first_save_step=246,
        seed=42,
        learning_rate=1e-4,
    )

    assert kwargs["per_device_train_batch_size"] == 1
    assert kwargs["gradient_accumulation_steps"] == 6
    assert kwargs["max_steps"] == 983
    assert kwargs["save_steps"] == 246
    assert kwargs["bf16"] is True
    assert kwargs["gradient_checkpointing"] is True
    assert kwargs["remove_unused_columns"] is False
    assert kwargs["dataloader_drop_last"] is False
    assert kwargs["report_to"] == []
