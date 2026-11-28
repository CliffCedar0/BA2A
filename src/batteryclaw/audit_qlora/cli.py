from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from .experiment import LOGICAL_MODEL_ORDER
from .metrics import score_status_row
from .training_plan import CANONICAL_SLOT_ORDER


REQUIRED_SUBCOMMANDS = (
    "preflight",
    "approve-freeze",
    "build-source",
    "fit-evidence",
    "build-variants",
    "generate-targets",
    "build-dataset",
    "train",
    "select",
    "serve",
    "experiment",
    "validate",
    "run-all",
)


def plan_stage(
    command: str,
    *,
    dry_run: bool,
    input_stage: str | None,
    input_hash: str | None,
    approved_freeze_hash: str | None = None,
) -> dict[str, Any]:
    if command not in REQUIRED_SUBCOMMANDS:
        raise ValueError(f"unknown audit qlora command: {command}")
    _reject_mutable_latest(input_stage)
    if command != "preflight" and command != "approve-freeze":
        if not input_stage or not input_hash:
            raise ValueError(f"{command} requires immutable input_stage and input_hash")
    result = {
        "schema_version": "audit-qlora-cli-plan/v1",
        "command": command,
        "dry_run": dry_run,
        "input_stage": input_stage,
        "input_hash": input_hash,
    }
    if command == "run-all" and not approved_freeze_hash:
        result.update({"stopped_after": "preflight", "next_action": "approve-freeze"})
    return result


def run_mocked_e2e(
    *,
    parent_count: int,
    inject_unresolved_prediction: bool,
) -> dict[str, Any]:
    from .contracts import schema_hashes

    rows = []
    failed_injected = False
    for model in LOGICAL_MODEL_ORDER:
        for parent_index in range(parent_count):
            for slot in CANONICAL_SLOT_ORDER:
                row = {
                    "model": model,
                    "parent_id": f"parent-{parent_index:03d}",
                    "record_id": f"parent-{parent_index:03d}:{slot}",
                    "slot": slot,
                    "status": "ok",
                    "scores": {"schema_validity": 1.0, "row_failed": False},
                }
                if inject_unresolved_prediction and not failed_injected:
                    row["status"] = "failed"
                    row["scores"] = score_status_row(
                        {
                            "status": "ok",
                            "prediction": {"unresolved_reference": "bad-ref"},
                            "gold": {},
                        }
                    )
                    failed_injected = True
                rows.append(row)
    return {
        "schema_version": "audit-qlora-mocked-e2e/v1",
        "parents": parent_count,
        "status_rows": len(rows),
        "failed_rows": sum(1 for row in rows if row["status"] != "ok"),
        "rows": rows,
        "manifests": {
            "schemas": schema_hashes(),
        },
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="audit_qlora.py")
    subparsers = parser.add_subparsers(dest="command", required=True)
    for command in REQUIRED_SUBCOMMANDS:
        subparser = subparsers.add_parser(command)
        subparser.add_argument("--dry-run", action="store_true")
        subparser.add_argument("--input-stage")
        subparser.add_argument("--input-hash")
        subparser.add_argument("--approved-freeze-hash")
        if command == "build-source":
            subparser.add_argument("--config", required=False)
            subparser.add_argument("--output-root", required=False)
            subparser.add_argument("--selection-manifest", required=False)
            subparser.add_argument("--stage-name", default="source")
        if command == "fit-evidence":
            subparser.add_argument("--config", required=False)
            subparser.add_argument("--output-root", required=False)
            subparser.add_argument("--source-stage", required=False)
            subparser.add_argument("--data-dir", required=False)
            subparser.add_argument("--frozen-run-timestamp", required=False)
            subparser.add_argument("--stage-name", default="evidence")
        if command == "build-variants":
            subparser.add_argument("--config", required=False)
            subparser.add_argument("--output-root", required=False)
            subparser.add_argument("--evidence-stage", required=False)
            subparser.add_argument("--stage-name", default="variants")
        if command == "preflight":
            subparser.add_argument("--config", required=False)
            subparser.add_argument("--output-root", required=False)
            subparser.add_argument("--stage-name", default="preflight")
        if command == "approve-freeze":
            subparser.add_argument("--output-root", required=False)
            subparser.add_argument("--preflight-stage", required=False)
            subparser.add_argument("--pending-freeze-sha256", required=False)
            subparser.add_argument("--operator", required=False)
            subparser.add_argument("--approved-at", required=False)
            subparser.add_argument("--stage-name", default="freeze")
        if command == "generate-targets":
            subparser.add_argument("--config", required=False)
            subparser.add_argument("--output-root", required=False)
            subparser.add_argument("--variants-stage", required=False)
            subparser.add_argument("--freeze-stage", required=False)
            subparser.add_argument(
                "--ollama-base-url",
                default="http://127.0.0.1:11434/v1",
            )
            subparser.add_argument("--stage-name", default="targets")
        if command == "build-dataset":
            subparser.add_argument("--config", required=False)
            subparser.add_argument("--output-root", required=False)
            subparser.add_argument("--variants-stage", required=False)
            subparser.add_argument("--targets-stage", required=False)
            subparser.add_argument("--freeze-stage", required=False)
            subparser.add_argument("--model-cache", required=False)
            subparser.add_argument("--stage-name", default="dataset")
        if command == "train":
            subparser.add_argument("--config", required=False)
            subparser.add_argument("--output-root", required=False)
            subparser.add_argument("--dataset-stage", required=False)
            subparser.add_argument("--freeze-stage", required=False)
            subparser.add_argument("--arm", choices=("clean", "cfmut"))
            subparser.add_argument("--gpu-index", type=int)
            subparser.add_argument("--model-cache", required=False)
            subparser.add_argument("--stage-name", required=False)
        if command == "select":
            subparser.add_argument("--config", required=False)
            subparser.add_argument("--output-root", required=False)
            subparser.add_argument("--variants-stage", required=False)
            subparser.add_argument("--freeze-stage", required=False)
            subparser.add_argument("--train-clean-stage", required=False)
            subparser.add_argument("--train-cfmut-stage", required=False)
            subparser.add_argument("--gpu-index", type=int)
            subparser.add_argument("--model-cache", required=False)
            subparser.add_argument("--stage-name", default="selection")
            subparser.add_argument(
                "--selection-mode",
                choices=("full-generation", "fixed-final"),
                default="full-generation",
            )
        if command == "experiment":
            subparser.add_argument("--config", required=False)
            subparser.add_argument("--output-root", required=False)
            subparser.add_argument("--variants-stage", required=False)
            subparser.add_argument("--freeze-stage", required=False)
            subparser.add_argument("--selection-stage", required=False)
            subparser.add_argument("--train-clean-stage", required=False)
            subparser.add_argument("--train-cfmut-stage", required=False)
            subparser.add_argument("--gpu-index", type=int)
            subparser.add_argument("--model-cache", required=False)
            subparser.add_argument("--stage-name", default="experiment")
    legacy = subparsers.add_parser("legacy-credibility")
    legacy.add_argument("--output-root", required=True)
    legacy.add_argument("--scored-rows", required=True)
    legacy.add_argument("--variants", required=True)
    legacy.add_argument("--stage-name", default="legacy-audit-credibility")
    legacy.add_argument("--no-production-counts", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "legacy-credibility":
        from .legacy_credibility import run_legacy_credibility_stage

        result = run_legacy_credibility_stage(
            output_root=Path(args.output_root),
            scored_rows_path=Path(args.scored_rows),
            variants_path=Path(args.variants),
            stage_name=args.stage_name,
            enforce_production_counts=not args.no_production_counts,
            command_line=[
                Path(sys.argv[0]).name,
                *(argv if argv is not None else sys.argv[1:]),
            ],
        )
        print(json.dumps(result, sort_keys=True))
        return 0
    result = plan_stage(
        args.command,
        dry_run=args.dry_run,
        input_stage=args.input_stage,
        input_hash=args.input_hash,
        approved_freeze_hash=args.approved_freeze_hash,
    )
    if args.dry_run:
        print(json.dumps(result, sort_keys=True))
        return 0
    if args.command == "preflight":
        from .config import load_config
        from .preflight import ServerModelIdentityResolver
        from .stages import run_preflight_stage

        required = {
            "--config": args.config,
            "--output-root": args.output_root,
        }
        missing = [flag for flag, value in required.items() if not value]
        if missing:
            raise ValueError("preflight requires " + ", ".join(missing))
        stage_result = run_preflight_stage(
            output_root=Path(args.output_root),
            config=load_config(Path(args.config)),
            resolver=ServerModelIdentityResolver(),
            stage_name=args.stage_name,
        )
        print(json.dumps(stage_result, sort_keys=True))
        return 0
    if args.command == "approve-freeze":
        from .stages import run_approve_freeze_stage

        required = {
            "--output-root": args.output_root,
            "--preflight-stage": args.preflight_stage,
            "--pending-freeze-sha256": args.pending_freeze_sha256,
            "--operator": args.operator,
        }
        missing = [flag for flag, value in required.items() if not value]
        if missing:
            raise ValueError(
                "approve-freeze requires " + ", ".join(missing)
            )
        stage_result = run_approve_freeze_stage(
            output_root=Path(args.output_root),
            preflight_stage_path=Path(args.preflight_stage),
            expected_pending_sha256=args.pending_freeze_sha256,
            operator=args.operator,
            approved_at=args.approved_at,
            stage_name=args.stage_name,
        )
        print(json.dumps(stage_result, sort_keys=True))
        return 0
    if args.command == "generate-targets":
        from openai import OpenAI

        from .config import load_config
        from .stages import run_generate_targets_stage

        required = {
            "--config": args.config,
            "--output-root": args.output_root,
            "--variants-stage": args.variants_stage,
            "--freeze-stage": args.freeze_stage,
        }
        missing = [flag for flag, value in required.items() if not value]
        if missing:
            raise ValueError(
                "generate-targets requires " + ", ".join(missing)
            )
        stage_result = run_generate_targets_stage(
            output_root=Path(args.output_root),
            variants_stage_path=Path(args.variants_stage),
            freeze_stage_path=Path(args.freeze_stage),
            config=load_config(Path(args.config)),
            client=OpenAI(base_url=args.ollama_base_url, api_key="ollama-local"),
            stage_name=args.stage_name,
        )
        print(json.dumps(stage_result, sort_keys=True))
        return 0
    if args.command == "build-dataset":
        from transformers import AutoConfig, AutoTokenizer

        from .config import load_config
        from .stages import run_build_dataset_stage

        required = {
            "--config": args.config,
            "--output-root": args.output_root,
            "--variants-stage": args.variants_stage,
            "--targets-stage": args.targets_stage,
            "--freeze-stage": args.freeze_stage,
            "--model-cache": args.model_cache,
        }
        missing = [flag for flag, value in required.items() if not value]
        if missing:
            raise ValueError("build-dataset requires " + ", ".join(missing))
        freeze_path = Path(args.freeze_stage) / "model-freeze-manifest.json"
        freeze = json.loads(freeze_path.read_text(encoding="utf-8"))
        base_model = freeze["base_model"]
        model_id = base_model["model_id"]
        revision = base_model["revision"]
        tokenizer = AutoTokenizer.from_pretrained(
            model_id,
            revision=revision,
            cache_dir=args.model_cache,
            trust_remote_code=False,
        )
        model_config = AutoConfig.from_pretrained(
            model_id,
            revision=revision,
            cache_dir=args.model_cache,
            trust_remote_code=False,
        )
        stage_result = run_build_dataset_stage(
            output_root=Path(args.output_root),
            variants_stage_path=Path(args.variants_stage),
            targets_stage_path=Path(args.targets_stage),
            freeze_stage_path=Path(args.freeze_stage),
            config=load_config(Path(args.config)),
            tokenizer=tokenizer,
            model_layers=int(model_config.num_hidden_layers),
            hidden_size=int(model_config.hidden_size),
            stage_name=args.stage_name,
        )
        print(json.dumps(stage_result, sort_keys=True))
        return 0
    if args.command == "train":
        from .config import load_config
        from .stages import run_train_stage
        from .training import HuggingFaceQLoRABackend

        required = {
            "--config": args.config,
            "--output-root": args.output_root,
            "--dataset-stage": args.dataset_stage,
            "--freeze-stage": args.freeze_stage,
            "--arm": args.arm,
            "--gpu-index": args.gpu_index,
            "--model-cache": args.model_cache,
            "--stage-name": args.stage_name,
        }
        missing = [
            flag for flag, value in required.items() if value is None or value == ""
        ]
        if missing:
            raise ValueError("train requires " + ", ".join(missing))
        stage_result = run_train_stage(
            output_root=Path(args.output_root),
            dataset_stage_path=Path(args.dataset_stage),
            freeze_stage_path=Path(args.freeze_stage),
            config=load_config(Path(args.config)),
            backend=HuggingFaceQLoRABackend(),
            arm=args.arm,
            gpu_index=args.gpu_index,
            model_cache=Path(args.model_cache),
            stage_name=args.stage_name,
        )
        print(json.dumps(stage_result, sort_keys=True))
        return 0
    if args.command == "select":
        from .config import load_config
        from .service import HuggingFaceSelectionBackend
        from .stages import run_select_stage

        required = {
            "--config": args.config,
            "--output-root": args.output_root,
            "--variants-stage": args.variants_stage,
            "--freeze-stage": args.freeze_stage,
            "--train-clean-stage": args.train_clean_stage,
            "--train-cfmut-stage": args.train_cfmut_stage,
            "--gpu-index": args.gpu_index,
            "--model-cache": args.model_cache,
        }
        missing = [
            flag for flag, value in required.items() if value is None or value == ""
        ]
        if missing:
            raise ValueError("select requires " + ", ".join(missing))
        stage_result = run_select_stage(
            output_root=Path(args.output_root),
            variants_stage_path=Path(args.variants_stage),
            freeze_stage_path=Path(args.freeze_stage),
            train_clean_stage_path=Path(args.train_clean_stage),
            train_cfmut_stage_path=Path(args.train_cfmut_stage),
            config=load_config(Path(args.config)),
            backend=HuggingFaceSelectionBackend(),
            model_cache=Path(args.model_cache),
            gpu_index=args.gpu_index,
            selection_mode=args.selection_mode,
            stage_name=args.stage_name,
        )
        print(json.dumps(stage_result, sort_keys=True))
        return 0
    if args.command == "experiment":
        from .config import load_config
        from .service import HuggingFaceExperimentBackend
        from .stages import run_experiment_stage

        required = {
            "--config": args.config,
            "--output-root": args.output_root,
            "--variants-stage": args.variants_stage,
            "--freeze-stage": args.freeze_stage,
            "--selection-stage": args.selection_stage,
            "--train-clean-stage": args.train_clean_stage,
            "--train-cfmut-stage": args.train_cfmut_stage,
            "--gpu-index": args.gpu_index,
            "--model-cache": args.model_cache,
        }
        missing = [
            flag for flag, value in required.items() if value is None or value == ""
        ]
        if missing:
            raise ValueError("experiment requires " + ", ".join(missing))
        stage_result = run_experiment_stage(
            output_root=Path(args.output_root),
            variants_stage_path=Path(args.variants_stage),
            freeze_stage_path=Path(args.freeze_stage),
            selection_stage_path=Path(args.selection_stage),
            train_clean_stage_path=Path(args.train_clean_stage),
            train_cfmut_stage_path=Path(args.train_cfmut_stage),
            config=load_config(Path(args.config)),
            backend=HuggingFaceExperimentBackend(),
            model_cache=Path(args.model_cache),
            gpu_index=args.gpu_index,
            stage_name=args.stage_name,
        )
        print(json.dumps(stage_result, sort_keys=True))
        return 0
    if args.command == "build-source":
        from .config import load_config
        from .stages import run_build_source_stage

        required = {
            "--config": args.config,
            "--output-root": args.output_root,
            "--selection-manifest": args.selection_manifest,
        }
        missing = [flag for flag, value in required.items() if not value]
        if missing:
            raise ValueError(
                "build-source requires " + ", ".join(missing)
            )
        stage_result = run_build_source_stage(
            output_root=Path(args.output_root),
            selection_manifest_path=Path(args.selection_manifest),
            config=load_config(Path(args.config)),
            stage_name=args.stage_name,
        )
        print(json.dumps(stage_result, sort_keys=True))
        return 0
    if args.command == "fit-evidence":
        from .config import load_config
        from .stages import run_fit_evidence_stage

        required = {
            "--config": args.config,
            "--output-root": args.output_root,
            "--source-stage": args.source_stage,
            "--data-dir": args.data_dir,
            "--frozen-run-timestamp": args.frozen_run_timestamp,
        }
        missing = [flag for flag, value in required.items() if not value]
        if missing:
            raise ValueError(
                "fit-evidence requires " + ", ".join(missing)
            )
        stage_result = run_fit_evidence_stage(
            output_root=Path(args.output_root),
            source_stage_path=Path(args.source_stage),
            data_dir=Path(args.data_dir),
            config=load_config(Path(args.config)),
            frozen_run_timestamp=args.frozen_run_timestamp,
            stage_name=args.stage_name,
        )
        print(json.dumps(stage_result, sort_keys=True))
        return 0
    if args.command == "build-variants":
        from .config import load_config
        from .stages import run_build_variants_stage

        required = {
            "--config": args.config,
            "--output-root": args.output_root,
            "--evidence-stage": args.evidence_stage,
        }
        missing = [flag for flag, value in required.items() if not value]
        if missing:
            raise ValueError(
                "build-variants requires " + ", ".join(missing)
            )
        stage_result = run_build_variants_stage(
            output_root=Path(args.output_root),
            evidence_stage_path=Path(args.evidence_stage),
            config=load_config(Path(args.config)),
            stage_name=args.stage_name,
        )
        print(json.dumps(stage_result, sort_keys=True))
        return 0
    raise NotImplementedError(
        f"real stage execution is not implemented yet for {args.command}"
    )


def _reject_mutable_latest(input_stage: str | None) -> None:
    if input_stage and "latest" in input_stage.split("/"):
        raise ValueError("mutable latest stage references are forbidden")
