from __future__ import annotations

from copy import deepcopy
from typing import Any

from .canonical import canonical_bytes, sha256_bytes
from .contracts import validate_contract


ALLOWED_SEQUENCE_LENGTHS = (2048, 3072, 4096)
CHAIN_OF_THOUGHT_MARKERS = ("<think>", "</think>", "chain_of_thought")


class DatasetLengthError(ValueError):
    pass


def build_sft_record(
    *,
    record_id: str,
    parent_id: str,
    variant_id: str,
    split: str,
    student_input: dict[str, Any],
    completion: dict[str, Any],
    tokenizer: Any,
    schema_hashes: dict[str, str],
    model_freeze_hash: str,
    teacher_request_hash: str,
    oracle_hash: str,
    renderer_hash: str,
    sequence_length: int | None = None,
) -> dict[str, Any]:
    validate_contract("student_input", student_input)
    validate_contract("completion", completion)

    messages = _messages(student_input)
    completion_text = canonical_bytes(completion).decode("utf-8")
    _reject_chain_of_thought(messages, completion_text)

    prompt_text = tokenizer.apply_chat_template(
        messages,
        tokenize=False,
        add_generation_prompt=True,
        enable_thinking=False,
    )
    prompt_ids = tokenizer.encode(prompt_text, add_special_tokens=False)
    completion_ids = tokenizer.encode(completion_text, add_special_tokens=False)
    input_ids = list(prompt_ids) + list(completion_ids)
    labels = [-100] * len(prompt_ids) + list(completion_ids)
    if sequence_length is not None and len(input_ids) > sequence_length:
        raise DatasetLengthError(
            f"record {record_id} has {len(input_ids)} tokens over limit {sequence_length}"
        )

    token_counts = {
        "prompt": len(prompt_ids),
        "completion": len(completion_ids),
        "total": len(input_ids),
        "non_padding": len(input_ids),
    }
    return {
        "schema_version": "audit-qlora-sft-record/v1",
        "record_id": record_id,
        "parent_id": parent_id,
        "variant_id": variant_id,
        "split": split,
        "student_input": deepcopy(student_input),
        "student_input_hash": sha256_bytes(canonical_bytes(student_input)),
        "messages": messages,
        "completion": deepcopy(completion),
        "completion_text": completion_text,
        "completion_hash": sha256_bytes(canonical_bytes(completion)),
        "assistant_span": [len(prompt_ids), len(input_ids)],
        "input_ids": input_ids,
        "labels": labels,
        "token_counts": token_counts,
        "truncation_status": "not_truncated",
        "schema_hashes": dict(schema_hashes),
        "model_freeze_hash": model_freeze_hash,
        "teacher_request_hash": teacher_request_hash,
        "oracle_hash": oracle_hash,
        "renderer_hash": renderer_hash,
    }


def compact_student_input(
    student_input: dict[str, Any],
    *,
    max_visible_evidence: int,
) -> dict[str, Any]:
    if max_visible_evidence < 1:
        raise ValueError("max_visible_evidence must be at least one")
    validate_contract("student_input", student_input)

    compacted = deepcopy(student_input)
    evidence = sorted(
        compacted["visible_evidence"],
        key=lambda item: str(item["evidence_id"]),
    )
    kept = evidence[:max_visible_evidence]
    compacted["visible_evidence"] = kept
    compacted["raw_presence_bitmap"] = {
        item["field_path"]: {
            "present": True,
            "is_null": item["value"] is None,
        }
        for item in kept
    }
    compacted["derived_flags"] = [
        {
            "flag_id": "compacted_visible_evidence_count",
            "name": "compacted_visible_evidence_count",
            "value": len(kept),
            "provenance": ["/visible_evidence"],
        }
    ]
    validate_contract("student_input", compacted)
    return compacted


def select_sequence_length(
    records: list[dict[str, Any]],
    *,
    allowed_lengths: tuple[int, ...] = ALLOWED_SEQUENCE_LENGTHS,
) -> int:
    if not records:
        raise ValueError("at least one record is required")
    max_total = max(int(record["token_counts"]["total"]) for record in records)
    for limit in allowed_lengths:
        if max_total <= limit:
            return limit
    raise DatasetLengthError(
        f"largest record has {max_total} tokens, exceeding max supported {allowed_lengths[-1]}"
    )


def compact_sft_record_to_limit(
    record: dict[str, Any],
    *,
    tokenizer: Any,
    target_length: int,
    evidence_limits: tuple[int, ...] = (20, 18, 16, 14, 12, 10, 8, 6, 4, 2, 1),
) -> dict[str, Any]:
    if int(record["token_counts"]["total"]) <= target_length:
        return deepcopy(record)
    required_refs = {
        str(reference)
        for claim in record["completion"]["claims"]
        for reference in claim.get("evidence_refs", [])
    }
    original_student_hash = str(record["student_input_hash"])
    for evidence_limit in evidence_limits:
        if evidence_limit >= len(record["student_input"]["visible_evidence"]):
            continue
        student = compact_student_input(
            record["student_input"],
            max_visible_evidence=evidence_limit,
        )
        visible_refs = {
            str(item["evidence_id"]) for item in student["visible_evidence"]
        }
        if not required_refs.issubset(visible_refs):
            continue
        try:
            compacted = build_sft_record(
                record_id=str(record["record_id"]),
                parent_id=str(record["parent_id"]),
                variant_id=str(record["variant_id"]),
                split=str(record["split"]),
                student_input=student,
                completion=record["completion"],
                tokenizer=tokenizer,
                schema_hashes=record["schema_hashes"],
                model_freeze_hash=str(record["model_freeze_hash"]),
                teacher_request_hash=str(record["teacher_request_hash"]),
                oracle_hash=str(record["oracle_hash"]),
                renderer_hash=str(record["renderer_hash"]),
                sequence_length=target_length,
            )
        except DatasetLengthError:
            continue
        compacted["compaction_status"] = "visible-evidence-compacted"
        compacted["compaction_max_visible_evidence"] = evidence_limit
        compacted["original_student_input_hash"] = original_student_hash
        return compacted
    raise DatasetLengthError(
        f"record {record['record_id']} cannot be compacted to {target_length} tokens"
    )


def _messages(student_input: dict[str, Any]) -> list[dict[str, str]]:
    return [
        {
            "role": "system",
            "content": "You are a battery audit generator. Return only the required JSON object.",
        },
        {
            "role": "user",
            "content": canonical_bytes(student_input).decode("utf-8"),
        },
    ]


def _reject_chain_of_thought(
    messages: list[dict[str, str]],
    completion_text: str,
) -> None:
    haystack = completion_text + "\n" + "\n".join(message["content"] for message in messages)
    lowered = haystack.lower()
    if any(marker in lowered for marker in CHAIN_OF_THOUGHT_MARKERS):
        raise ValueError("chain-of-thought markers are forbidden in SFT records")
