#!/usr/bin/env python3

import argparse
import json
import os
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Optional


DEFAULT_LLM_MODEL = "qwen3.5:9b"
DEFAULT_GROUPS = ("formal", "assemble")
DEFAULT_OLLAMA_BASE_URL = "http://localhost:11434/v1"
DEFAULT_OPENAI_API_KEY = "ollama"


@dataclass(frozen=True)
class RunConfig:
    project_root: Path
    lu_data_dir: Path
    lu_label_csv: Path
    liu_csv: Path
    baticm_csv_dir: Optional[Path]
    policy_corpus_dir: Optional[Path]
    run_root: Path
    logs_root: Path
    formal_root: Path
    current_output_root: Path
    formal_raw_root: Path
    formal_summary_root: Path
    formal_report_root: Path
    formal_logs_root: Path
    source_results_dir: Path
    cross_vin93_results_dir: Path
    cross_baticm_results_dir: Path
    robustness_results_dir: Path
    timing_results_dir: Path
    sample_limit: Optional[int]
    llm_model: str
    ollama_base_url: str
    openai_api_key: str
    selected_groups: tuple[str, ...]
    skip_llm: bool
    print_plan: bool


def parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Server-ready unified formal runner for full SABER/A2A experiments."
    )
    parser.add_argument("--lu-data-dir", type=Path, required=True)
    parser.add_argument("--lu-label-csv", type=Path, required=True)
    parser.add_argument("--liu-csv", type=Path, required=True)
    parser.add_argument("--baticm-csv-dir", type=Path)
    parser.add_argument("--policy-corpus-dir", type=Path)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument(
        "--n",
        type=int,
        help="Source sample limit. Omit for full dataset.",
    )
    parser.add_argument("--llm-model", default=DEFAULT_LLM_MODEL)
    parser.add_argument("--ollama-base-url", default=DEFAULT_OLLAMA_BASE_URL)
    parser.add_argument("--openai-api-key", default=DEFAULT_OPENAI_API_KEY)
    parser.add_argument(
        "--groups",
        default="formal,assemble",
        help="Comma-separated groups to run: formal,assemble",
    )
    parser.add_argument("--skip-llm", action="store_true")
    parser.add_argument("--print-plan", action="store_true")
    return parser.parse_args(argv)


def _normalize_groups(raw: str) -> tuple[str, ...]:
    allowed = {"formal", "assemble"}
    groups = tuple(part.strip() for part in raw.split(",") if part.strip())
    if not groups:
        raise ValueError("At least one group must be selected.")
    invalid = [group for group in groups if group not in allowed]
    if invalid:
        raise ValueError(f"Unsupported groups: {', '.join(invalid)}")
    return groups


def build_run_config(
    args: argparse.Namespace,
    *,
    project_root: Path,
    timestamp: Optional[str] = None,
) -> RunConfig:
    ts = timestamp or datetime.now().strftime("%Y%m%d_%H%M%S")
    if args.output_dir:
        run_root = Path(args.output_dir).resolve()
    else:
        run_root = (project_root / "results" / "formal_runs" / ts).resolve()
    selected_groups = _normalize_groups(args.groups)
    formal_root = run_root / "formal_results"
    formal_raw_root = formal_root / "raw"
    return RunConfig(
        project_root=project_root.resolve(),
        lu_data_dir=args.lu_data_dir.resolve(),
        lu_label_csv=args.lu_label_csv.resolve(),
        liu_csv=args.liu_csv.resolve(),
        baticm_csv_dir=args.baticm_csv_dir.resolve() if args.baticm_csv_dir else None,
        policy_corpus_dir=args.policy_corpus_dir.resolve() if args.policy_corpus_dir else None,
        run_root=run_root,
        logs_root=run_root / "logs",
        formal_root=formal_root,
        current_output_root=run_root / "current_output",
        formal_raw_root=formal_raw_root,
        formal_summary_root=formal_root / "summary",
        formal_report_root=formal_root / "report",
        formal_logs_root=formal_root / "logs",
        source_results_dir=formal_raw_root / "source",
        cross_vin93_results_dir=formal_raw_root / "cross_vin93",
        cross_baticm_results_dir=formal_raw_root / "cross_baticm",
        robustness_results_dir=formal_raw_root / "robustness",
        timing_results_dir=formal_raw_root / "timing",
        sample_limit=args.n,
        llm_model=args.llm_model,
        ollama_base_url=str(args.ollama_base_url),
        openai_api_key=str(args.openai_api_key),
        selected_groups=selected_groups,
        skip_llm=bool(args.skip_llm),
        print_plan=bool(args.print_plan),
    )


def validate_config(config: RunConfig) -> None:
    if "formal" in config.selected_groups and config.baticm_csv_dir is None:
        raise ValueError("baticm csv dir is required for the formal experiment group")


def ensure_dirs(config: RunConfig) -> None:
    for path in [
        config.run_root,
        config.logs_root,
        config.formal_root,
        config.current_output_root,
        config.formal_raw_root,
        config.formal_summary_root,
        config.formal_report_root,
        config.formal_logs_root,
        config.source_results_dir,
        config.cross_vin93_results_dir,
        config.cross_baticm_results_dir,
        config.robustness_results_dir,
        config.timing_results_dir,
    ]:
        path.mkdir(parents=True, exist_ok=True)


def _base_env(config: RunConfig) -> dict[str, str]:
    env = os.environ.copy()
    env["BATTERYCLAW_LLM_BACKEND"] = "openai"
    env["BATTERYCLAW_LLM_MODEL"] = config.llm_model
    env["BATTERYCLAW_LLM_IMPUTE_MODEL"] = config.llm_model
    env["OPENAI_BASE_URL"] = config.ollama_base_url
    env["OPENAI_API_KEY"] = config.openai_api_key
    env["BATTERYCLAW_LU_DATA_DIR"] = str(config.lu_data_dir)
    env["BATTERYCLAW_LU_LABEL_CSV"] = str(config.lu_label_csv)
    env["BATTERYCLAW_LIU_CSV"] = str(config.liu_csv)
    env.setdefault("OMP_NUM_THREADS", "1")
    env.setdefault("OPENBLAS_NUM_THREADS", "1")
    env.setdefault("MKL_NUM_THREADS", "1")
    env.setdefault("VECLIB_MAXIMUM_THREADS", "1")
    env.setdefault("NUMEXPR_NUM_THREADS", "1")
    env.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
    if config.policy_corpus_dir is not None:
        env["BATTERYCLAW_POLICY_CORPUS_DIR"] = str(config.policy_corpus_dir)
    if config.sample_limit is None:
        env.pop("BATTERYCLAW_N_SAMPLES", None)
    else:
        env["BATTERYCLAW_N_SAMPLES"] = str(config.sample_limit)
    if config.skip_llm:
        env["BATTERYCLAW_SKIP_LLM"] = "1"
    else:
        env.pop("BATTERYCLAW_SKIP_LLM", None)
    return env


def build_execution_plan(config: RunConfig) -> list[dict[str, str]]:
    plan: list[dict[str, str]] = []
    if "formal" in config.selected_groups:
        plan.extend(
            [
                {
                    "group": "formal",
                    "label": "formal: source full benchmark + full source audit export",
                    "kind": "command",
                },
                {
                    "group": "formal",
                    "label": "formal: vin93 cross-dataset transfer + full audit export",
                    "kind": "command",
                },
                {
                    "group": "formal",
                    "label": "formal: BatICM cross-dataset transfer + full audit export",
                    "kind": "command",
                },
                {
                    "group": "formal",
                    "label": "formal: robustness full numeric + full audit export",
                    "kind": "command",
                },
                {
                    "group": "formal",
                    "label": "formal: per-model timing collection",
                    "kind": "command",
                },
                {
                    "group": "formal",
                    "label": "formal: report build",
                    "kind": "command",
                },
            ]
        )
    if "assemble" in config.selected_groups:
        plan.append(
            {
                "group": "assemble",
                "label": "assemble: current_output packaging",
                "kind": "internal",
            }
        )
    return plan


def _run_logged(cmd: list[str], *, cwd: Path, env: dict[str, str], log_path: Path, label: str) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    print(f"[run] {label}")
    print(f"[cmd] {' '.join(cmd)}")
    with log_path.open("w", encoding="utf-8") as log_fh:
        log_fh.write(f"$ {' '.join(cmd)}\n\n")
        process = subprocess.Popen(
            cmd,
            cwd=str(cwd),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
        assert process.stdout is not None
        for line in process.stdout:
            sys.stdout.write(line)
            log_fh.write(line)
        rc = process.wait()
    if rc != 0:
        raise RuntimeError(f"{label} failed with exit code {rc}. See {log_path}")


def _run_formal(config: RunConfig) -> None:
    env = _base_env(config)

    source_env = dict(env)
    source_env["BATTERYCLAW_SOURCE_OUTPUT_DIR"] = str(config.source_results_dir)
    source_env["BATTERYCLAW_SOURCE_RESULTS_DIR"] = str(config.source_results_dir)
    source_env["BATTERYCLAW_EXPORT_FULL_SOURCE_AUDITS"] = "1"
    _run_logged(
        [
            sys.executable,
            "scripts/a2a_vs_standalone.py",
        ],
        cwd=config.project_root,
        env=source_env,
        log_path=config.formal_logs_root / "source_benchmark.log",
        label="formal: source full benchmark + full source audit export",
    )

    vin_env = dict(env)
    vin_env["BATTERYCLAW_CROSS_OUTPUT_DIR"] = str(config.cross_vin93_results_dir)
    vin_env["BATTERYCLAW_EXPORT_FULL_CROSS_AUDITS"] = "1"
    _run_logged(
        [
            sys.executable,
            "scripts/cross_dataset_eval.py",
            "--lu-data-dir",
            str(config.lu_data_dir),
            "--lu-label-csv",
            str(config.lu_label_csv),
            "--liu-csv",
            str(config.liu_csv),
            "--output-dir",
            str(config.cross_vin93_results_dir),
        ],
        cwd=config.project_root,
        env=vin_env,
        log_path=config.formal_logs_root / "cross_vin93.log",
        label="formal: vin93 cross-dataset transfer + full audit export",
    )

    baticm_env = dict(env)
    baticm_env["BATTERYCLAW_EXPORT_FULL_BATICM_AUDITS"] = "1"
    _run_logged(
        [
            sys.executable,
            "scripts/cross_dataset_eval_baticm.py",
            "--lu-data-dir",
            str(config.lu_data_dir),
            "--lu-label-csv",
            str(config.lu_label_csv),
            "--baticm-csv-dir",
            str(config.baticm_csv_dir),
            "--output-dir",
            str(config.cross_baticm_results_dir),
        ],
        cwd=config.project_root,
        env=baticm_env,
        log_path=config.formal_logs_root / "cross_baticm.log",
        label="formal: BatICM cross-dataset transfer + full audit export",
    )

    robust_env = dict(env)
    robust_env["BATTERYCLAW_ROBUSTNESS_OUTPUT_DIR"] = str(config.robustness_results_dir)
    robust_env["BATTERYCLAW_ROBUSTNESS_ONLY_SABER"] = "1"
    robust_env["BATTERYCLAW_EXPORT_ROBUSTNESS_AUDITS"] = "1"
    robust_env["BATTERYCLAW_ROBUSTNESS_LLM_MAX_CASES"] = "all"
    _run_logged(
        [
            sys.executable,
            "scripts/robustness_eval.py",
        ],
        cwd=config.project_root,
        env=robust_env,
        log_path=config.formal_logs_root / "robustness_eval.log",
        label="formal: robustness full numeric + full audit export",
    )

    timing_cmd = [
        sys.executable,
        "scripts/collect_per_model_timing.py",
        "--output-dir",
        str(config.timing_results_dir),
    ]
    if config.sample_limit is not None:
        timing_cmd.extend(["--n", str(config.sample_limit)])
    _run_logged(
        timing_cmd,
        cwd=config.project_root,
        env=env,
        log_path=config.formal_logs_root / "per_model_timing.log",
        label="formal: per-model timing collection",
    )

    _run_logged(
        [
            sys.executable,
            "scripts/build_experiment_report.py",
            "--source-json",
            str(config.source_results_dir / "a2a_vs_standalone.json"),
            "--cross-json",
            str(config.cross_vin93_results_dir / "cross_dataset_results.json"),
            "--robust-json",
            str(config.robustness_results_dir / "robustness_eval.json"),
            "--source-timing-json",
            str(config.source_results_dir / "source_timing_summary.json"),
            "--cross-timing-json",
            str(config.cross_vin93_results_dir / "cross_timing_summary.json"),
            "--full-timing-json",
            str(config.timing_results_dir / "full_timing.json"),
            "--report-root",
            str(config.formal_report_root),
            "--summary-dir",
            str(config.formal_summary_root),
            "--report-path",
            str(config.formal_report_root / "experiment_report.md"),
            "--appendix-path",
            str(config.formal_report_root / "experiment_appendix_tables.md"),
            "--title",
            "Formal Results Report",
        ],
        cwd=config.project_root,
        env=env,
        log_path=config.formal_logs_root / "report_build.log",
        label="formal: report build",
    )


def _assemble_current_output(config: RunConfig) -> None:
    config.current_output_root.mkdir(parents=True, exist_ok=True)
    formal_dst = config.current_output_root / "formal_results"
    if formal_dst.exists():
        shutil.rmtree(formal_dst)
    shutil.copytree(config.formal_root, formal_dst, dirs_exist_ok=True)


def write_manifest(config: RunConfig) -> None:
    payload = {
        **asdict(config),
        "project_root": str(config.project_root),
        "lu_data_dir": str(config.lu_data_dir),
        "lu_label_csv": str(config.lu_label_csv),
        "liu_csv": str(config.liu_csv),
        "baticm_csv_dir": str(config.baticm_csv_dir) if config.baticm_csv_dir else None,
        "policy_corpus_dir": str(config.policy_corpus_dir) if config.policy_corpus_dir else None,
        "run_root": str(config.run_root),
        "logs_root": str(config.logs_root),
        "formal_root": str(config.formal_root),
        "current_output_root": str(config.current_output_root),
        "formal_raw_root": str(config.formal_raw_root),
        "formal_summary_root": str(config.formal_summary_root),
        "formal_report_root": str(config.formal_report_root),
        "formal_logs_root": str(config.formal_logs_root),
        "source_results_dir": str(config.source_results_dir),
        "cross_vin93_results_dir": str(config.cross_vin93_results_dir),
        "cross_baticm_results_dir": str(config.cross_baticm_results_dir),
        "robustness_results_dir": str(config.robustness_results_dir),
        "timing_results_dir": str(config.timing_results_dir),
        "selected_groups": list(config.selected_groups),
        "execution_plan": build_execution_plan(config),
    }
    (config.run_root / "run_manifest.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")


def print_plan(config: RunConfig) -> None:
    print("Execution plan:")
    for step in build_execution_plan(config):
        print(f"- [{step['group']}] {step['label']}")


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    project_root = Path(__file__).resolve().parent.parent
    config = build_run_config(args, project_root=project_root)
    validate_config(config)
    ensure_dirs(config)
    write_manifest(config)

    if config.print_plan:
        print_plan(config)
        return

    if "formal" in config.selected_groups:
        _run_formal(config)
    if "assemble" in config.selected_groups:
        _assemble_current_output(config)

    print(f"\nDone. Run root: {config.run_root}")


if __name__ == "__main__":
    main()
