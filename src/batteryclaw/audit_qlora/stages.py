from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

import joblib
import numpy as np

from .canonical import (
    atomic_stage,
    canonical_bytes,
    sha256_bytes,
    sha256_file,
    write_json_atomic,
)
from .config import AuditQLoRAConfig
from .contracts import schema_hashes
from .dataset import (
    build_sft_record,
    compact_sft_record_to_limit,
    select_sequence_length,
)
from .evidence_factory import EvidenceFactory
from .lu_source_adapter import (
    extract_raw_features,
    extract_saber_features,
    load_lu_pkl,
)
from .metrics import score_completion_families
from .experiment import LOGICAL_MODEL_ORDER
from .oracle import build_oracle
from .preflight import approve_freeze_manifest, build_model_freeze_manifest
from . import renderer as renderer_module
from .selection import select_checkpoint
from .selection import SELECTION_WEIGHTS
from .reporting import build_final_report
from .student import assert_no_leakage, build_student_input
from .teacher import (
    TeacherStatusStore,
    build_teacher_request,
    generate_teacher_target,
    validate_teacher_completion,
    write_teacher_targets_jsonl,
)
from .training_plan import TrainingPlanConfig, build_equal_compute_training_plans
from .variants import CANONICAL_SLOTS, build_variants_with_evidence


def run_preflight_stage(
    *,
    output_root: Path,
    config: AuditQLoRAConfig,
    resolver: Any,
    stage_name: str = "preflight",
) -> dict[str, Any]:
    with atomic_stage(output_root, stage_name) as stage:
        pending_manifest = build_model_freeze_manifest(
            resolver,
            base_model_id=config.models.base_model,
            teacher_tag=config.models.teacher_model,
        )
        pending_path = stage / "model-freeze-manifest.pending.json"
        write_json_atomic(pending_path, pending_manifest)
        pending_sha256 = sha256_file(pending_path)
        stage_manifest = {
            "schema_version": "audit-qlora-stage/v1",
            "stage": "preflight",
            "approval_state": "pending",
            "inputs": {
                "base_model": config.models.base_model,
                "teacher_model": config.models.teacher_model,
                "selection_manifest_sha256": config.selection_manifest_sha256,
                "split_manifest_sha256": config.split_manifest_sha256,
            },
            "outputs": {
                "pending_model_freeze_manifest": {
                    "path": "model-freeze-manifest.pending.json",
                    "sha256": pending_sha256,
                }
            },
        }
        write_json_atomic(stage / "stage-manifest.json", stage_manifest)
        (stage / "AWAITING_APPROVAL").write_text("", encoding="utf-8")

    final = output_root / stage_name
    return {
        "stage": "preflight",
        "path": str(final),
        "stage_sha256": sha256_file(final / "stage-manifest.json"),
        "pending_freeze_sha256": pending_sha256,
        "next_action": "approve-freeze",
    }


def run_approve_freeze_stage(
    *,
    output_root: Path,
    preflight_stage_path: Path,
    expected_pending_sha256: str,
    operator: str,
    approved_at: str | None = None,
    stage_name: str = "freeze",
) -> dict[str, Any]:
    with atomic_stage(output_root, stage_name) as stage:
        if not (preflight_stage_path / "RUN_COMPLETE").is_file():
            raise ValueError("preflight stage is not complete")
        pending_path = preflight_stage_path / "model-freeze-manifest.pending.json"
        pending_sha256 = sha256_file(pending_path)
        if pending_sha256 != expected_pending_sha256:
            raise ValueError(
                "pending freeze sha256 mismatch: "
                f"expected {expected_pending_sha256}, got {pending_sha256}"
            )
        pending = _load_json_object(pending_path)
        if pending.get("approval") is not None:
            raise ValueError("pending freeze manifest already contains approval")
        approved = approve_freeze_manifest(
            pending,
            operator=operator,
            approved_at=approved_at,
        )
        approved_path = stage / "model-freeze-manifest.json"
        write_json_atomic(approved_path, approved)
        approved_sha256 = sha256_file(approved_path)
        stage_manifest = {
            "schema_version": "audit-qlora-stage/v1",
            "stage": "approve-freeze",
            "approval_state": "approved",
            "inputs": {
                "pending_model_freeze_manifest": {
                    "path": str(pending_path),
                    "sha256": pending_sha256,
                }
            },
            "outputs": {
                "approved_model_freeze_manifest": {
                    "path": "model-freeze-manifest.json",
                    "sha256": approved_sha256,
                }
            },
        }
        write_json_atomic(stage / "stage-manifest.json", stage_manifest)

    final = output_root / stage_name
    return {
        "stage": "approve-freeze",
        "path": str(final),
        "stage_sha256": sha256_file(final / "stage-manifest.json"),
        "approved_freeze_sha256": approved_sha256,
    }
from .source import (
    build_split_manifest,
    split_manifest_bytes,
    split_manifest_sha256,
    validate_split_manifest,
)


def run_build_source_stage(
    *,
    output_root: Path,
    selection_manifest_path: Path,
    config: AuditQLoRAConfig,
    stage_name: str = "source",
) -> dict[str, Any]:
    with atomic_stage(output_root, stage_name) as stage:
        selection_file_sha256 = sha256_file(selection_manifest_path)
        if selection_file_sha256 != config.selection_manifest_sha256:
            raise ValueError(
                "selection manifest sha256 mismatch: "
                f"expected {config.selection_manifest_sha256}, "
                f"got {selection_file_sha256}"
            )

        selection = _load_json_object(selection_manifest_path)
        _validate_selection(selection, config)
        split = build_split_manifest(
            selection,
            seed=config.seed,
            selection_manifest_sha256=selection_file_sha256,
        )
        validate_split_manifest(split)
        _validate_split_against_config(split, config)

        split_path = stage / "source-split-manifest.json"
        split_path.write_bytes(split_manifest_bytes(split))
        split_sha256 = sha256_file(split_path)
        if split_sha256 != config.split_manifest_sha256:
            raise ValueError(
                "split manifest sha256 mismatch: "
                f"expected {config.split_manifest_sha256}, got {split_sha256}"
            )

        parent_counts = _counts(split["parents"])
        vehicle_counts = _counts(split["vehicle_assignments"])
        stage_manifest = {
            "schema_version": "audit-qlora-stage/v1",
            "stage": "build-source",
            "inputs": {
                "selection_manifest": {
                    "path": str(selection_manifest_path),
                    "sha256": selection_file_sha256,
                },
                "selected_content_sha256": config.selected_content_sha256,
                "seed": config.seed,
            },
            "outputs": {
                "source_split_manifest": {
                    "path": "source-split-manifest.json",
                    "sha256": split_sha256,
                }
            },
            "counts": {
                "parents": parent_counts,
                "vehicles": vehicle_counts,
            },
        }
        write_json_atomic(stage / "stage-manifest.json", stage_manifest)

    final = output_root / stage_name
    return {
        "stage": "build-source",
        "path": str(final),
        "stage_sha256": sha256_file(final / "stage-manifest.json"),
        "split_manifest_sha256": split_sha256,
    }


def run_fit_evidence_stage(
    *,
    output_root: Path,
    source_stage_path: Path,
    data_dir: Path,
    config: AuditQLoRAConfig,
    frozen_run_timestamp: str,
    stage_name: str = "evidence",
) -> dict[str, Any]:
    with atomic_stage(output_root, stage_name) as stage:
        if not (source_stage_path / "RUN_COMPLETE").is_file():
            raise ValueError("source stage is not complete")
        split_path = source_stage_path / "source-split-manifest.json"
        split_sha256 = sha256_file(split_path)
        if split_sha256 != config.split_manifest_sha256:
            raise ValueError(
                "source split manifest sha256 mismatch: "
                f"expected {config.split_manifest_sha256}, got {split_sha256}"
            )
        split = _load_json_object(split_path)
        validate_split_manifest(split)
        _validate_split_against_config(split, config)

        records = _load_source_records(split, data_dir)
        factory = EvidenceFactory(frozen_run_timestamp=frozen_run_timestamp)
        factory.fit(records)

        records_path = stage / "source-records.joblib"
        joblib.dump(records, records_path)
        factory_manifest = factory.save(stage / "factory")

        evidence_rows = [factory.create_evidence(record) for record in records]
        evidence_path = stage / "clean-evidence.jsonl"
        _write_jsonl(evidence_path, evidence_rows)

        quantiles = _train_quantiles(records)
        quantiles_path = stage / "train-quantiles.json"
        write_json_atomic(quantiles_path, quantiles)

        stage_manifest = {
            "schema_version": "audit-qlora-stage/v1",
            "stage": "fit-evidence",
            "inputs": {
                "source_split_manifest": {
                    "path": str(split_path),
                    "sha256": split_sha256,
                },
                "data_dir": str(data_dir),
                "frozen_run_timestamp": frozen_run_timestamp,
            },
            "outputs": {
                "source_records": {
                    "path": "source-records.joblib",
                    "sha256": sha256_file(records_path),
                },
                "clean_evidence": {
                    "path": "clean-evidence.jsonl",
                    "sha256": sha256_file(evidence_path),
                },
                "evidence_factory_manifest": {
                    "path": "factory/evidence_factory_manifest.json",
                    "sha256": sha256_file(
                        stage / "factory/evidence_factory_manifest.json"
                    ),
                    "model_identity_hash": factory.model_identity_hash,
                    "model_joblib_sha256": factory_manifest[
                        "model_joblib_sha256"
                    ],
                },
                "train_quantiles": {
                    "path": "train-quantiles.json",
                    "sha256": sha256_file(quantiles_path),
                },
            },
            "counts": {
                "records": len(records),
                "clean_evidence": len(evidence_rows),
                "split_parents": _counts(split["parents"]),
            },
        }
        write_json_atomic(stage / "stage-manifest.json", stage_manifest)

    final = output_root / stage_name
    return {
        "stage": "fit-evidence",
        "path": str(final),
        "stage_sha256": sha256_file(final / "stage-manifest.json"),
        "record_count": len(records),
        "model_identity_hash": factory.model_identity_hash,
    }


def run_build_variants_stage(
    *,
    output_root: Path,
    evidence_stage_path: Path,
    config: AuditQLoRAConfig,
    stage_name: str = "variants",
) -> dict[str, Any]:
    with atomic_stage(output_root, stage_name) as stage:
        if not (evidence_stage_path / "RUN_COMPLETE").is_file():
            raise ValueError("evidence stage is not complete")
        evidence_stage_manifest_path = evidence_stage_path / "stage-manifest.json"
        evidence_stage_manifest = _load_json_object(evidence_stage_manifest_path)
        frozen_timestamp = str(
            evidence_stage_manifest["inputs"]["frozen_run_timestamp"]
        )
        records_path = evidence_stage_path / "source-records.joblib"
        records = joblib.load(records_path)
        if not isinstance(records, list) or len(records) != config.parent_count:
            raise ValueError(
                "evidence source record count mismatch: "
                f"expected {config.parent_count}"
            )
        factory = EvidenceFactory.load(
            evidence_stage_path / "factory",
            frozen_run_timestamp=frozen_timestamp,
        )
        quantile_document = _load_json_object(
            evidence_stage_path / "train-quantiles.json"
        )
        quantiles = quantile_document["fields"]

        variant_rows: list[dict[str, Any]] = []
        student_rows: list[dict[str, Any]] = []
        for parent in records:
            family = build_variants_with_evidence(
                parent,
                quantiles,
                evidence_factory=factory,
                seed=config.seed,
            )
            if tuple(family) != CANONICAL_SLOTS:
                raise ValueError("variant family does not contain canonical slot order")
            for slot in CANONICAL_SLOTS:
                variant = family[slot]
                completion, eval_gold = build_oracle(variant)
                student = build_student_input(
                    _student_visible_evidence(variant["evidence"])
                )
                assert_no_leakage([student])
                record_id = f"{parent['parent_id']}:{slot}"
                row = {
                    "schema_version": "audit-qlora-variant-record/v1",
                    "record_id": record_id,
                    "parent_id": parent["parent_id"],
                    "vehicle_id": parent["vehicle_id"],
                    "split": parent["split"],
                    "slot": slot,
                    "lineage": variant["lineage"],
                    "evidence": variant["evidence"],
                    "student_input": student,
                    "oracle_completion": completion,
                    "eval_gold": eval_gold,
                }
                variant_rows.append(row)
                student_rows.append(
                    {
                        "record_id": record_id,
                        "parent_id": parent["parent_id"],
                        "split": parent["split"],
                        "slot": slot,
                        "student_input": student,
                    }
                )

        split_counts = _counts(variant_rows)
        expected_counts = {
            "train": config.record_counts["train"],
            "validation": config.record_counts["validation"],
            "test": config.record_counts["test_per_model"],
        }
        if split_counts != expected_counts:
            raise ValueError(
                f"variant split counts mismatch: expected {expected_counts}, "
                f"got {split_counts}"
            )

        variants_path = stage / "variant-records.jsonl"
        students_path = stage / "student-inputs.jsonl"
        _write_jsonl(variants_path, variant_rows)
        _write_jsonl(students_path, student_rows)
        stage_manifest = {
            "schema_version": "audit-qlora-stage/v1",
            "stage": "build-variants",
            "inputs": {
                "evidence_stage_manifest": {
                    "path": str(evidence_stage_manifest_path),
                    "sha256": sha256_file(evidence_stage_manifest_path),
                },
                "evidence_factory_model_identity_hash": factory.model_identity_hash,
                "train_quantiles_sha256": sha256_file(
                    evidence_stage_path / "train-quantiles.json"
                ),
                "seed": config.seed,
            },
            "outputs": {
                "variant_records": {
                    "path": "variant-records.jsonl",
                    "sha256": sha256_file(variants_path),
                },
                "student_inputs": {
                    "path": "student-inputs.jsonl",
                    "sha256": sha256_file(students_path),
                },
            },
            "counts": {
                "records": len(variant_rows),
                "split_records": split_counts,
                "slots": {
                    slot: sum(row["slot"] == slot for row in variant_rows)
                    for slot in CANONICAL_SLOTS
                },
            },
        }
        write_json_atomic(stage / "stage-manifest.json", stage_manifest)

    final = output_root / stage_name
    return {
        "stage": "build-variants",
        "path": str(final),
        "stage_sha256": sha256_file(final / "stage-manifest.json"),
        "record_count": len(variant_rows),
        "split_counts": split_counts,
    }


def run_generate_targets_stage(
    *,
    output_root: Path,
    variants_stage_path: Path,
    freeze_stage_path: Path,
    config: AuditQLoRAConfig,
    client: Any,
    stage_name: str = "targets",
) -> dict[str, Any]:
    if not (variants_stage_path / "RUN_COMPLETE").is_file():
        raise ValueError("variants stage is not complete")
    if not (freeze_stage_path / "RUN_COMPLETE").is_file():
        raise ValueError("freeze stage is not complete")
    freeze_path = freeze_stage_path / "model-freeze-manifest.json"
    freeze = _load_json_object(freeze_path)
    approval = freeze.get("approval")
    if not isinstance(approval, dict) or not approval.get("operator"):
        raise ValueError("model freeze manifest is not approved")
    teacher = freeze.get("teacher_model")
    if not isinstance(teacher, dict):
        raise ValueError("approved freeze has no teacher model")
    teacher_model_identity = f"{teacher['tag']}@{teacher['digest']}"

    variant_rows = _read_jsonl(variants_stage_path / "variant-records.jsonl")
    eligible = [
        row for row in variant_rows if row["split"] in {"train", "validation"}
    ]
    split_counts = Counter(str(row["split"]) for row in eligible)
    expected_counts = {
        "train": config.record_counts["train"],
        "validation": config.record_counts["validation"],
    }
    actual_counts = {key: split_counts[key] for key in ("train", "validation")}
    if actual_counts != expected_counts:
        raise ValueError(
            f"teacher target counts mismatch: expected {expected_counts}, "
            f"got {actual_counts}"
        )

    status_root = output_root / f"{stage_name}-status"
    store = TeacherStatusStore(status_root)
    target_keys: list[str] = []
    target_index: list[dict[str, Any]] = []
    generated = 0
    resumed = 0
    template_instantiated = 0
    attempts = 0
    templates: dict[str, str] = {}
    schemas = schema_hashes()
    for row in eligible:
        target_key = str(row["record_id"])
        signature = _teacher_template_signature(row)
        request = build_teacher_request(
            row["student_input"],
            row["oracle_completion"],
        )
        request_hash = sha256_bytes(canonical_bytes(request))
        existing = store.load_valid(
            target_key,
            request_hash=request_hash,
            model=teacher_model_identity,
            schemas=schemas,
        )
        if existing:
            status = existing
            resumed += 1
            if status.get("template_source_key") == target_key:
                templates[signature] = target_key
            elif status.get("template_source_key"):
                templates.setdefault(
                    signature,
                    str(status["template_source_key"]),
                )
        elif signature not in templates:
            result = generate_teacher_target(
                target_key=target_key,
                student_input=row["student_input"],
                locked_oracle=row["oracle_completion"],
                client=client,
                model=teacher_model_identity,
                request_model=str(teacher["tag"]),
                status_store=store,
                max_attempts=3,
            )
            status = dict(result.status)
            status["teacher_mode"] = "template_source"
            status["template_signature"] = signature
            status["template_source_key"] = target_key
            store.write(status)
            templates[signature] = target_key
            generated += 1
            attempts += int(status["attempts"])
        else:
            validate_teacher_completion(request, row["oracle_completion"])
            status = {
                "schema_version": "teacher-status/v1",
                "target_key": target_key,
                "valid": True,
                "request_hash": request_hash,
                "model": teacher_model_identity,
                "model_identity_hash": sha256_bytes(
                    teacher_model_identity.encode("utf-8")
                ),
                "schema_hashes": schemas,
                "attempts": 0,
                "completion": row["oracle_completion"],
                "responses": [],
                "resume_status": "template_instantiated",
                "teacher_mode": "template_instantiated",
                "template_signature": signature,
                "template_source_key": templates[signature],
            }
            store.write(status)
            template_instantiated += 1
        target_keys.append(target_key)
        target_index.append(
            {
                "record_id": row["record_id"],
                "parent_id": row["parent_id"],
                "vehicle_id": row["vehicle_id"],
                "split": row["split"],
                "slot": row["slot"],
                "status_file": store.path_for(str(row["record_id"])).name,
                "request_hash": status["request_hash"],
                "teacher_mode": status.get("teacher_mode", "direct"),
                "template_signature": signature,
                "template_source_key": status.get("template_source_key"),
            }
        )

    with atomic_stage(output_root, stage_name) as stage:
        targets_path = write_teacher_targets_jsonl(
            store,
            target_keys,
            stage / "teacher-targets.jsonl",
        )
        index_path = stage / "target-index.jsonl"
        _write_jsonl(index_path, target_index)
        stage_manifest = {
            "schema_version": "audit-qlora-stage/v1",
            "stage": "generate-targets",
            "inputs": {
                "variants_stage_manifest": {
                    "path": str(variants_stage_path / "stage-manifest.json"),
                    "sha256": sha256_file(
                        variants_stage_path / "stage-manifest.json"
                    ),
                },
                "approved_freeze_manifest": {
                    "path": str(freeze_path),
                    "sha256": sha256_file(freeze_path),
                },
                "teacher_model_identity": teacher_model_identity,
            },
            "outputs": {
                "teacher_targets": {
                    "path": "teacher-targets.jsonl",
                    "sha256": sha256_file(targets_path),
                },
                "target_index": {
                    "path": "target-index.jsonl",
                    "sha256": sha256_file(index_path),
                },
                "status_root": str(status_root),
            },
            "counts": {
                "targets": len(target_keys),
                "split_targets": actual_counts,
                "generated": generated,
                "resumed": resumed,
                "template_instantiated": template_instantiated,
                "template_count": len(templates),
                "attempts": attempts,
            },
        }
        write_json_atomic(stage / "stage-manifest.json", stage_manifest)

    final = output_root / stage_name
    return {
        "stage": "generate-targets",
        "path": str(final),
        "stage_sha256": sha256_file(final / "stage-manifest.json"),
        "target_count": len(target_keys),
        "split_counts": actual_counts,
        "generated": generated,
        "resumed": resumed,
        "template_instantiated": template_instantiated,
        "template_count": len(templates),
        "attempts": attempts,
    }


def run_build_dataset_stage(
    *,
    output_root: Path,
    variants_stage_path: Path,
    targets_stage_path: Path,
    freeze_stage_path: Path,
    config: AuditQLoRAConfig,
    tokenizer: Any,
    model_layers: int,
    hidden_size: int,
    stage_name: str = "dataset",
) -> dict[str, Any]:
    for label, path in (
        ("variants", variants_stage_path),
        ("targets", targets_stage_path),
        ("freeze", freeze_stage_path),
    ):
        if not (path / "RUN_COMPLETE").is_file():
            raise ValueError(f"{label} stage is not complete")

    variant_rows = _read_jsonl(variants_stage_path / "variant-records.jsonl")
    target_rows = _read_jsonl(targets_stage_path / "teacher-targets.jsonl")
    target_index = {
        row["record_id"]: row
        for row in _read_jsonl(targets_stage_path / "target-index.jsonl")
    }
    targets = {row["target_key"]: row for row in target_rows}
    freeze_path = freeze_stage_path / "model-freeze-manifest.json"
    model_freeze_hash = sha256_file(freeze_path)
    schemas = schema_hashes()
    renderer_hash = sha256_file(Path(renderer_module.__file__))

    sft_records: list[dict[str, Any]] = []
    for row in variant_rows:
        if row["split"] not in {"train", "validation"}:
            continue
        record_id = str(row["record_id"])
        try:
            target = targets[record_id]
            index = target_index[record_id]
        except KeyError as exc:
            raise ValueError(f"missing teacher target for {record_id}") from exc
        completion = target["completion"]
        if completion != row["oracle_completion"]:
            raise ValueError(f"teacher target drift for {record_id}")
        sft_records.append(
            build_sft_record(
                record_id=record_id,
                parent_id=str(row["parent_id"]),
                variant_id=str(row["slot"]),
                split=str(row["split"]),
                student_input=row["student_input"],
                completion=completion,
                tokenizer=tokenizer,
                schema_hashes=schemas,
                model_freeze_hash=model_freeze_hash,
                teacher_request_hash=str(index["request_hash"]),
                oracle_hash=sha256_bytes(canonical_bytes(row["oracle_completion"])),
                renderer_hash=renderer_hash,
            )
        )

    expected_count = (
        config.record_counts["train"] + config.record_counts["validation"]
    )
    if len(sft_records) != expected_count:
        raise ValueError(
            f"SFT record count mismatch: expected {expected_count}, "
            f"got {len(sft_records)}"
        )
    sequence_length = select_sequence_length(sft_records)
    compacted_count = 0
    if sequence_length > 2048:
        compacted_records = []
        for record in sft_records:
            if int(record["token_counts"]["total"]) > 2048:
                record = compact_sft_record_to_limit(
                    record,
                    tokenizer=tokenizer,
                    target_length=2048,
                )
                compacted_count += 1
            compacted_records.append(record)
        sft_records = compacted_records
        sequence_length = select_sequence_length(sft_records)
        if sequence_length != 2048:
            raise ValueError(
                "deterministic compaction did not achieve the 2048-token gate"
            )
    parent_order = [
        str(row["parent_id"])
        for row in variant_rows
        if row["split"] == "train" and row["slot"] == "clean"
    ]
    clean_plan, cfmut_plan = build_equal_compute_training_plans(
        sft_records,
        parent_order=parent_order,
        sequence_length=sequence_length,
        config=TrainingPlanConfig(
            gradient_accumulation_steps=config.qlora.gradient_accumulation_steps,
            checkpoint_steps=config.qlora.checkpoint_steps,
            layers=model_layers,
            hidden_size=hidden_size,
        ),
    )

    with atomic_stage(output_root, stage_name) as stage:
        records_joblib_path = stage / "sft-records.joblib"
        records_jsonl_path = stage / "sft-records.jsonl"
        joblib.dump(sft_records, records_joblib_path)
        _write_jsonl(records_jsonl_path, sft_records)
        clean_plan_path = stage / "training-plan-clean.json"
        cfmut_plan_path = stage / "training-plan-cfmut.json"
        write_json_atomic(clean_plan_path, clean_plan)
        write_json_atomic(cfmut_plan_path, cfmut_plan)
        stage_manifest = {
            "schema_version": "audit-qlora-stage/v1",
            "stage": "build-dataset",
            "inputs": {
                "variants_stage_manifest_sha256": sha256_file(
                    variants_stage_path / "stage-manifest.json"
                ),
                "targets_stage_manifest_sha256": sha256_file(
                    targets_stage_path / "stage-manifest.json"
                ),
                "approved_freeze_sha256": model_freeze_hash,
                "schema_hashes": schemas,
                "renderer_hash": renderer_hash,
                "model_layers": model_layers,
                "hidden_size": hidden_size,
            },
            "outputs": {
                "sft_records_joblib": {
                    "path": "sft-records.joblib",
                    "sha256": sha256_file(records_joblib_path),
                },
                "sft_records_jsonl": {
                    "path": "sft-records.jsonl",
                    "sha256": sha256_file(records_jsonl_path),
                },
                "training_plan_clean": {
                    "path": "training-plan-clean.json",
                    "sha256": sha256_file(clean_plan_path),
                },
                "training_plan_cfmut": {
                    "path": "training-plan-cfmut.json",
                    "sha256": sha256_file(cfmut_plan_path),
                },
            },
            "counts": {
                "records": len(sft_records),
                "train": sum(row["split"] == "train" for row in sft_records),
                "validation": sum(
                    row["split"] == "validation" for row in sft_records
                ),
            },
            "sequence_length": sequence_length,
            "compaction": {
                "strategy": "visible-evidence-compaction/v1",
                "compacted_records": compacted_count,
            },
        }
        write_json_atomic(stage / "stage-manifest.json", stage_manifest)

    final = output_root / stage_name
    return {
        "stage": "build-dataset",
        "path": str(final),
        "stage_sha256": sha256_file(final / "stage-manifest.json"),
        "record_count": len(sft_records),
        "sequence_length": sequence_length,
        "compacted_record_count": compacted_count,
    }


def run_train_stage(
    *,
    output_root: Path,
    dataset_stage_path: Path,
    freeze_stage_path: Path,
    config: AuditQLoRAConfig,
    backend: Any,
    arm: str,
    gpu_index: int,
    model_cache: Path,
    stage_name: str,
) -> dict[str, Any]:
    if arm not in {"clean", "cfmut"}:
        raise ValueError("training arm must be clean or cfmut")
    if not (dataset_stage_path / "RUN_COMPLETE").is_file():
        raise ValueError("dataset stage is not complete")
    if not (freeze_stage_path / "RUN_COMPLETE").is_file():
        raise ValueError("freeze stage is not complete")
    freeze_path = freeze_stage_path / "model-freeze-manifest.json"
    freeze = _load_json_object(freeze_path)
    if not isinstance(freeze.get("approval"), dict):
        raise ValueError("model freeze manifest is not approved")

    records = joblib.load(dataset_stage_path / "sft-records.joblib")
    plan_path = dataset_stage_path / f"training-plan-{arm}.json"
    plan = _load_json_object(plan_path)
    checkpoint_steps = [int(value) for value in plan["checkpoint_steps"]]
    if checkpoint_steps != list(config.qlora.checkpoint_steps):
        raise ValueError("training plan checkpoint steps drifted from config")
    if int(plan["optimizer_updates"]) != config.qlora.updates:
        raise ValueError("training plan optimizer updates drifted from config")

    work_dir = output_root / f"{stage_name}-work"
    work_dir.mkdir(parents=True, exist_ok=True)
    telemetry = backend.train(
        records=records,
        plan=plan,
        freeze_manifest=freeze,
        output_dir=work_dir,
        model_cache=model_cache,
        gpu_index=gpu_index,
        arm=arm,
        seed=config.seed,
        learning_rate=1e-4,
        gradient_accumulation_steps=config.qlora.gradient_accumulation_steps,
        checkpoint_steps=checkpoint_steps,
    )
    inventory = _checkpoint_inventory(work_dir, checkpoint_steps)
    max_adapter_bytes = config.budgets.max_adapter_mib * 1024 * 1024
    oversized = [
        item for item in inventory if item["adapter_size_bytes"] > max_adapter_bytes
    ]
    if oversized:
        raise ValueError(f"adapter size budget exceeded: {oversized}")
    if float(telemetry["peak_memory_gib"]) > config.budgets.max_train_memory_gib:
        raise ValueError("training peak memory budget exceeded")
    if float(telemetry["gpu_hours"]) > config.budgets.max_gpu_hours_per_arm:
        raise ValueError("training GPU-hour budget exceeded")
    if float(telemetry["wall_hours"]) > config.budgets.max_wall_hours_per_arm:
        raise ValueError("training wall-hour budget exceeded")
    trainable_fraction = float(telemetry["trainable_parameters"]) / float(
        telemetry["total_parameters"]
    )
    if trainable_fraction > 0.003:
        raise ValueError("trainable parameter fraction exceeds 0.3%")

    with atomic_stage(output_root, stage_name) as stage:
        telemetry_path = stage / "training-telemetry.json"
        write_json_atomic(telemetry_path, telemetry)
        stage_manifest = {
            "schema_version": "audit-qlora-stage/v1",
            "stage": "train",
            "arm": arm,
            "inputs": {
                "dataset_stage_manifest_sha256": sha256_file(
                    dataset_stage_path / "stage-manifest.json"
                ),
                "training_plan_sha256": sha256_file(plan_path),
                "approved_freeze_sha256": sha256_file(freeze_path),
                "gpu_index": gpu_index,
            },
            "outputs": {
                "checkpoint_root": str(work_dir),
                "checkpoints": inventory,
                "training_telemetry": {
                    "path": "training-telemetry.json",
                    "sha256": sha256_file(telemetry_path),
                },
            },
            "budgets": {
                "max_adapter_mib": config.budgets.max_adapter_mib,
                "max_train_memory_gib": config.budgets.max_train_memory_gib,
                "max_gpu_hours_per_arm": config.budgets.max_gpu_hours_per_arm,
                "max_wall_hours_per_arm": config.budgets.max_wall_hours_per_arm,
                "trainable_fraction": trainable_fraction,
            },
        }
        write_json_atomic(stage / "stage-manifest.json", stage_manifest)

    final = output_root / stage_name
    return {
        "stage": "train",
        "arm": arm,
        "path": str(final),
        "stage_sha256": sha256_file(final / "stage-manifest.json"),
        "checkpoint_steps": checkpoint_steps,
        "peak_memory_gib": float(telemetry["peak_memory_gib"]),
        "wall_hours": float(telemetry["wall_hours"]),
        "gpu_hours": float(telemetry["gpu_hours"]),
    }


def run_select_stage(
    *,
    output_root: Path,
    variants_stage_path: Path,
    freeze_stage_path: Path,
    train_clean_stage_path: Path,
    train_cfmut_stage_path: Path,
    config: AuditQLoRAConfig,
    backend: Any,
    model_cache: Path,
    gpu_index: int,
    selection_mode: str = "full-generation",
    stage_name: str = "selection",
) -> dict[str, Any]:
    if selection_mode not in {"full-generation", "fixed-final"}:
        raise ValueError(f"unknown selection mode: {selection_mode}")
    for label, path in (
        ("variants", variants_stage_path),
        ("freeze", freeze_stage_path),
        ("train-clean", train_clean_stage_path),
        ("train-cfmut", train_cfmut_stage_path),
    ):
        if not (path / "RUN_COMPLETE").is_file():
            raise ValueError(f"{label} stage is not complete")
    freeze_path = freeze_stage_path / "model-freeze-manifest.json"
    freeze = _load_json_object(freeze_path)
    validation_rows = [
        row
        for row in _read_jsonl(variants_stage_path / "variant-records.jsonl")
        if row["split"] == "validation"
    ]
    expected_validation = config.record_counts["validation"]
    if len(validation_rows) != expected_validation:
        raise ValueError(
            f"validation row count mismatch: {len(validation_rows)} "
            f"!= {expected_validation}"
        )

    adapter_paths: dict[str, Path] = {}
    arm_stage_manifests = {}
    for arm, train_stage in (
        ("clean", train_clean_stage_path),
        ("cfmut", train_cfmut_stage_path),
    ):
        train_manifest = _load_json_object(train_stage / "stage-manifest.json")
        arm_stage_manifests[arm] = train_manifest
        by_step = {
            int(item["step"]): Path(item["path"])
            for item in train_manifest["outputs"]["checkpoints"]
        }
        for step in config.qlora.checkpoint_steps:
            try:
                adapter_paths[f"{arm}-{step}"] = by_step[step]
            except KeyError as exc:
                raise ValueError(f"missing {arm} checkpoint {step}") from exc

    if selection_mode == "fixed-final":
        final_step = config.qlora.updates
        selections = {
            arm: {
                "schema_version": "audit-qlora-checkpoint-selection/v1",
                "selection_mode": "fixed-final",
                "candidate_steps": list(config.qlora.checkpoint_steps),
                "scores": [],
                "selected_step": final_step,
                "selected_score": None,
                "rationale": (
                    "Lightweight equal-compute endpoint; Validation generation "
                    "was not used for checkpoint tuning."
                ),
            }
            for arm in ("clean", "cfmut")
        }
        with atomic_stage(output_root, stage_name) as stage:
            selections_path = stage / "checkpoint-selections.json"
            write_json_atomic(selections_path, selections)
            write_json_atomic(
                stage / "stage-manifest.json",
                {
                    "schema_version": "audit-qlora-stage/v1",
                    "stage": "select",
                    "selection_mode": "fixed-final",
                    "inputs": {
                        "approved_freeze_sha256": sha256_file(freeze_path),
                        "train_stage_manifest_sha256": {
                            "clean": sha256_file(
                                train_clean_stage_path / "stage-manifest.json"
                            ),
                            "cfmut": sha256_file(
                                train_cfmut_stage_path / "stage-manifest.json"
                            ),
                        },
                    },
                    "outputs": {
                        "checkpoint_selections": {
                            "path": selections_path.name,
                            "sha256": sha256_file(selections_path),
                        }
                    },
                    "counts": {
                        "validation_rows_per_candidate": 0,
                        "candidates_per_arm": len(config.qlora.checkpoint_steps),
                    },
                },
            )
        final = output_root / stage_name
        return {
            "stage": "select",
            "path": str(final),
            "stage_sha256": sha256_file(final / "stage-manifest.json"),
            "selected_steps": {"clean": final_step, "cfmut": final_step},
            "validation_rows_per_candidate": 0,
            "selection_mode": "fixed-final",
        }

    backend.load(
        freeze_manifest=freeze,
        adapter_paths=adapter_paths,
        model_cache=model_cache,
        gpu_index=gpu_index,
    )
    all_candidate_rows: dict[str, dict[int, list[dict[str, Any]]]] = {
        "clean": {},
        "cfmut": {},
    }
    try:
        for arm in ("clean", "cfmut"):
            for step in config.qlora.checkpoint_steps:
                adapter_name = f"{arm}-{step}"
                raw_rows = []
                for row in validation_rows:
                    try:
                        prediction = backend.generate(
                            adapter_name=adapter_name,
                            row=row,
                        )
                    except Exception as exc:  # noqa: BLE001 - failures are scored worst.
                        raw_rows.append(
                            {
                                "status": "failed",
                                "parent_id": row["parent_id"],
                                "slot": row["slot"],
                                "record_id": row["record_id"],
                                "error": str(exc),
                                "gold": row["eval_gold"],
                            }
                        )
                        continue
                    raw_rows.append(
                        {
                            "status": "ok",
                            "parent_id": row["parent_id"],
                            "slot": row["slot"],
                            "record_id": row["record_id"],
                            "prediction": prediction,
                            "gold": row["eval_gold"],
                        }
                    )
                all_candidate_rows[arm][step] = score_completion_families(raw_rows)
    finally:
        backend.close()

    selections = {
        arm: select_checkpoint(
            rows,
            required_validation_rows=expected_validation,
        )
        for arm, rows in all_candidate_rows.items()
    }
    with atomic_stage(output_root, stage_name) as stage:
        output_rows = {}
        for arm, by_step in all_candidate_rows.items():
            for step, rows in by_step.items():
                path = stage / f"validation-{arm}-{step}.jsonl"
                _write_jsonl(path, rows)
                output_rows[f"{arm}-{step}"] = {
                    "path": path.name,
                    "sha256": sha256_file(path),
                    "failed_rows": sum(row["row_failed"] for row in rows),
                }
        selections_path = stage / "checkpoint-selections.json"
        write_json_atomic(selections_path, selections)
        stage_manifest = {
            "schema_version": "audit-qlora-stage/v1",
            "stage": "select",
            "inputs": {
                "approved_freeze_sha256": sha256_file(freeze_path),
                "variants_stage_manifest_sha256": sha256_file(
                    variants_stage_path / "stage-manifest.json"
                ),
                "train_stage_manifest_sha256": {
                    "clean": sha256_file(
                        train_clean_stage_path / "stage-manifest.json"
                    ),
                    "cfmut": sha256_file(
                        train_cfmut_stage_path / "stage-manifest.json"
                    ),
                },
            },
            "outputs": {
                "validation_rows": output_rows,
                "checkpoint_selections": {
                    "path": selections_path.name,
                    "sha256": sha256_file(selections_path),
                },
            },
            "counts": {
                "validation_rows_per_candidate": expected_validation,
                "candidates_per_arm": len(config.qlora.checkpoint_steps),
            },
        }
        write_json_atomic(stage / "stage-manifest.json", stage_manifest)

    final = output_root / stage_name
    return {
        "stage": "select",
        "path": str(final),
        "stage_sha256": sha256_file(final / "stage-manifest.json"),
        "selected_steps": {
            arm: int(selection["selected_step"])
            for arm, selection in selections.items()
        },
        "validation_rows_per_candidate": expected_validation,
    }


def run_experiment_stage(
    *,
    output_root: Path,
    variants_stage_path: Path,
    freeze_stage_path: Path,
    selection_stage_path: Path,
    train_clean_stage_path: Path,
    train_cfmut_stage_path: Path,
    config: AuditQLoRAConfig,
    backend: Any,
    model_cache: Path,
    gpu_index: int,
    stage_name: str = "experiment",
) -> dict[str, Any]:
    for label, path in (
        ("variants", variants_stage_path),
        ("freeze", freeze_stage_path),
        ("selection", selection_stage_path),
        ("train-clean", train_clean_stage_path),
        ("train-cfmut", train_cfmut_stage_path),
    ):
        if not (path / "RUN_COMPLETE").is_file():
            raise ValueError(f"{label} stage is not complete")
    freeze_path = freeze_stage_path / "model-freeze-manifest.json"
    freeze = _load_json_object(freeze_path)
    selections = _load_json_object(
        selection_stage_path / "checkpoint-selections.json"
    )
    selected_steps = {
        arm: int(selections[arm]["selected_step"])
        for arm in ("clean", "cfmut")
    }
    adapter_paths = {}
    adapter_sizes_mib = {}
    for arm, train_stage in (
        ("clean", train_clean_stage_path),
        ("cfmut", train_cfmut_stage_path),
    ):
        manifest = _load_json_object(train_stage / "stage-manifest.json")
        selected = next(
            (
                item
                for item in manifest["outputs"]["checkpoints"]
                if int(item["step"]) == selected_steps[arm]
            ),
            None,
        )
        if selected is None:
            raise ValueError(f"selected {arm} checkpoint is missing")
        adapter_paths[arm] = Path(selected["path"])
        size = selected.get("adapter_size_bytes")
        if size is not None:
            adapter_sizes_mib[arm] = float(size) / (1024**2)

    test_rows = [
        row
        for row in _read_jsonl(variants_stage_path / "variant-records.jsonl")
        if row["split"] == "test"
    ]
    expected_per_arm = config.record_counts["test_per_model"]
    if len(test_rows) != expected_per_arm:
        raise ValueError(
            f"test row count mismatch: {len(test_rows)} != {expected_per_arm}"
        )
    backend.load(
        freeze_manifest=freeze,
        adapter_paths=adapter_paths,
        model_cache=model_cache,
        gpu_index=gpu_index,
    )
    all_rows = []
    try:
        for model_name in LOGICAL_MODEL_ORDER:
            raw_rows = []
            for row in test_rows:
                base = {
                    "model": model_name,
                    "record_id": row["record_id"],
                    "row_key": row["record_id"],
                    "parent_id": row["parent_id"],
                    "vehicle_id": row["vehicle_id"],
                    "slot": row["slot"],
                    "gold": row["eval_gold"],
                }
                try:
                    prediction = backend.generate(model_name=model_name, row=row)
                except Exception as exc:  # noqa: BLE001 - retained as worst row.
                    raw_rows.append({**base, "status": "failed", "error": str(exc)})
                    continue
                raw_rows.append({**base, "status": "ok", "prediction": prediction})
            all_rows.extend(score_completion_families(raw_rows))
    finally:
        backend.close()

    if len(all_rows) != config.primary_rows:
        raise ValueError(
            f"primary row count mismatch: {len(all_rows)} != {config.primary_rows}"
        )
    rows_per_arm = {
        model: sum(row["model"] == model for row in all_rows)
        for model in LOGICAL_MODEL_ORDER
    }
    if any(value != expected_per_arm for value in rows_per_arm.values()):
        raise ValueError(f"experiment rows per arm mismatch: {rows_per_arm}")
    for row in all_rows:
        row["selection_composite"] = sum(
            float(row[name]) * weight for name, weight in SELECTION_WEIGHTS.items()
        )
    metric_names = list(SELECTION_WEIGHTS) + ["selection_composite"]
    primary_metrics = {
        model: {
            metric: sum(
                float(row[metric]) for row in all_rows if row["model"] == model
            )
            / expected_per_arm
            for metric in metric_names
        }
        for model in LOGICAL_MODEL_ORDER
    }
    summary = {
        "schema_version": "audit-qlora-experiment-summary/v1",
        "selected_checkpoints": selected_steps,
        "adapter_sizes_mib": adapter_sizes_mib,
        "primary_metrics": primary_metrics,
        "failed_rows": {
            model: sum(
                row["row_failed"] for row in all_rows if row["model"] == model
            )
            for model in LOGICAL_MODEL_ORDER
        },
        "success_criteria": {
            "lightweight_adapter": all(
                size <= config.budgets.max_adapter_mib
                for size in adapter_sizes_mib.values()
            ),
            "complete_primary_rows": len(all_rows) == config.primary_rows,
        },
    }
    with atomic_stage(output_root, stage_name) as stage:
        rows_path = stage / "test-scored-rows.jsonl"
        summary_path = stage / "summary.json"
        report_path = stage / "report.md"
        _write_jsonl(rows_path, all_rows)
        write_json_atomic(summary_path, summary)
        report_path.write_text(build_final_report(summary), encoding="utf-8")
        stage_manifest = {
            "schema_version": "audit-qlora-stage/v1",
            "stage": "experiment",
            "inputs": {
                "approved_freeze_sha256": sha256_file(freeze_path),
                "selection_stage_manifest_sha256": sha256_file(
                    selection_stage_path / "stage-manifest.json"
                ),
                "variants_stage_manifest_sha256": sha256_file(
                    variants_stage_path / "stage-manifest.json"
                ),
            },
            "outputs": {
                "test_scored_rows": {
                    "path": rows_path.name,
                    "sha256": sha256_file(rows_path),
                },
                "summary": {
                    "path": summary_path.name,
                    "sha256": sha256_file(summary_path),
                },
                "report": {
                    "path": report_path.name,
                    "sha256": sha256_file(report_path),
                },
            },
            "counts": {
                "total_rows": len(all_rows),
                "rows_per_arm": rows_per_arm,
            },
        }
        write_json_atomic(stage / "stage-manifest.json", stage_manifest)

    final = output_root / stage_name
    return {
        "stage": "experiment",
        "path": str(final),
        "stage_sha256": sha256_file(final / "stage-manifest.json"),
        "total_rows": len(all_rows),
        "rows_per_arm": rows_per_arm,
        "failed_rows": summary["failed_rows"],
    }


def _load_json_object(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise TypeError(f"JSON object required: {path}")
    return value


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows = []
    for line_number, line in enumerate(
        path.read_text(encoding="utf-8").splitlines(),
        start=1,
    ):
        value = json.loads(line)
        if not isinstance(value, dict):
            raise TypeError(f"JSONL object required at {path}:{line_number}")
        rows.append(value)
    return rows


def _checkpoint_inventory(
    root: Path,
    checkpoint_steps: list[int],
) -> list[dict[str, Any]]:
    inventory = []
    for step in checkpoint_steps:
        checkpoint = root / f"checkpoint-{step}"
        adapter_model = checkpoint / "adapter_model.safetensors"
        adapter_config = checkpoint / "adapter_config.json"
        if not adapter_model.is_file() or not adapter_config.is_file():
            raise ValueError(f"missing adapter-only checkpoint at step {step}")
        forbidden = [
            checkpoint / "pytorch_model.bin",
            checkpoint / "model.safetensors",
        ]
        if any(path.exists() for path in forbidden):
            raise ValueError(f"full model artifact found in checkpoint {step}")
        inventory.append(
            {
                "step": step,
                "path": str(checkpoint),
                "adapter_size_bytes": adapter_model.stat().st_size,
                "adapter_model_sha256": sha256_file(adapter_model),
                "adapter_config_sha256": sha256_file(adapter_config),
            }
        )
    return inventory


def _teacher_template_signature(row: dict[str, Any]) -> str:
    completion = row["oracle_completion"]
    structure = {
        "slot": row["slot"],
        "audit_risk_level": completion["audit_risk_level"],
        "claims": [
            {
                "support_status": claim["support_status"],
                "evidence_ref_count": len(claim["evidence_refs"]),
                "numeric_keys": [
                    assertion["key"]
                    for assertion in claim.get("numeric_assertions", [])
                ],
            }
            for claim in completion["claims"]
        ],
        "missing_evidence_count": len(completion["missing_evidence"]),
        "uncertainty_level": completion["uncertainty"]["level"],
    }
    return sha256_bytes(canonical_bytes(structure))


def _load_source_records(
    split: dict[str, Any],
    data_dir: Path,
) -> list[dict[str, Any]]:
    records = []
    for parent in split["parents"]:
        source_path = data_dir / str(parent["filename"])
        actual_sha256 = sha256_file(source_path)
        expected_sha256 = str(parent["source_sha256"])
        if actual_sha256 != expected_sha256:
            raise ValueError(
                "source pkl sha256 mismatch: "
                f"{source_path.name} expected {expected_sha256}, got {actual_sha256}"
            )
        array, metadata = load_lu_pkl(source_path)
        vehicle_id = f"car_{int(metadata['car'])}"
        if vehicle_id != parent["vehicle_id"]:
            raise ValueError(
                f"source vehicle mismatch for {source_path.name}: "
                f"expected {parent['vehicle_id']}, got {vehicle_id}"
            )
        raw_features = extract_raw_features(array, metadata)
        saber_features, protocol_meta, raw_arrays = extract_saber_features(
            array,
            metadata,
        )
        records.append(
            {
                **parent,
                "variant_id": "clean",
                "label": int(str(metadata.get("label", "0"))),
                "mileage": float(metadata.get("mileage", 0.0)),
                "raw_features": raw_features,
                "saber_features": saber_features,
                "protocol_meta": protocol_meta,
                "raw_arrays": raw_arrays,
            }
        )
    return records


def _train_quantiles(records: list[dict[str, Any]]) -> dict[str, Any]:
    train = [record for record in records if record["split"] == "train"]
    fields = {
        "max_cell_imbalance_v": np.asarray(
            [record["raw_features"][13] for record in train],
            dtype=float,
        ),
        "charge_capacity_ah_proxy": np.asarray(
            [record["raw_features"][14] for record in train],
            dtype=float,
        ),
    }
    probabilities = (0.01, 0.25, 0.50, 0.75, 0.99)
    return {
        "schema_version": "audit-qlora-train-quantiles/v1",
        "source_split": "train",
        "record_count": len(train),
        "method": "linear",
        "fields": {
            field: {
                key: float(value)
                for key, value in zip(
                    ("q01", "q25", "q50", "q75", "q99"),
                    np.quantile(values, probabilities, method="linear"),
                )
            }
            for field, values in fields.items()
        },
    }


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("wb") as stream:
        for row in rows:
            stream.write(canonical_bytes(row) + b"\n")


def _student_visible_evidence(evidence: dict[str, Any]) -> dict[str, Any]:
    return {
        key: deepcopy_value
        for key, deepcopy_value in evidence.items()
        if key
        in {
            "parent_id",
            "variant_id",
            "record_id",
            "split",
            "input_segment_metadata",
            "raw_features",
            "mechanism_model_outputs",
            "visible_claims",
            "quality_flags",
        }
    }


def _validate_selection(
    selection: dict[str, Any],
    config: AuditQLoRAConfig,
) -> None:
    expected = {
        "sample_limit": config.parent_count,
        "seed": config.seed,
        "total_count": config.total_inventory,
        "filename_inventory_sha256": config.full_numeric_inventory_sha256,
        "label_csv_sha256": config.label_sha256,
        "selected_content_sha256": config.selected_content_sha256,
    }
    for key, expected_value in expected.items():
        actual = selection.get(key)
        if actual != expected_value:
            raise ValueError(
                f"selection {key} mismatch: expected {expected_value}, got {actual}"
            )
    selected = selection.get("selected")
    if not isinstance(selected, list) or len(selected) != config.parent_count:
        raise ValueError(
            f"selection parent count mismatch: expected {config.parent_count}"
        )


def _validate_split_against_config(
    split: dict[str, Any],
    config: AuditQLoRAConfig,
) -> None:
    if split_manifest_sha256(split) != config.split_manifest_sha256:
        raise ValueError("split manifest sha256 mismatch")
    parent_counts = _counts(split["parents"])
    vehicle_counts = _counts(split["vehicle_assignments"])
    if parent_counts != dict(config.split_counts):
        raise ValueError(
            f"split parent counts mismatch: expected {dict(config.split_counts)}, "
            f"got {parent_counts}"
        )
    if vehicle_counts != dict(config.vehicle_counts):
        raise ValueError(
            f"split vehicle counts mismatch: expected {dict(config.vehicle_counts)}, "
            f"got {vehicle_counts}"
        )


def _counts(rows: list[dict[str, Any]]) -> dict[str, int]:
    counts = Counter(str(row["split"]) for row in rows)
    return {key: counts[key] for key in ("train", "validation", "test")}
