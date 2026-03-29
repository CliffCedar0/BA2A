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


DEFAULT_LLM_MODEL = "qwen2.5:7b"
DEFAULT_GROUPS = ("formal", "pilot", "assemble")


@dataclass(frozen=True)
class RunConfigV2:
    project_root: Path
    run_root: Path
    logs_root: Path
    formal_root: Path
    pilot_root: Path
    current_output_root: Path
    formal_raw_root: Path
    formal_summary_root: Path
    formal_report_root: Path
    formal_logs_root: Path
    pilot_logs_root: Path
    sample_limit: int | None
    pilot_n: int
    llm_model: str
    selected_groups: tuple[str, ...]
    print_plan: bool


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Organized experiment runner aligned with current_output_tables.md."
    )
    parser.add_argument(
        "--n",
        "--formal-n",
        dest="n",
        type=int,
        help="Number of Lu source samples to use for the formal pipeline. Omit for the full dataset.",
    )
    parser.add_argument(
        "--pilot-n",
        type=int,
        default=10,
        help="Sample count for the RF vs RF(SABER) pilot validation pipeline.",
    )
    parser.add_argument(
        "--llm-model",
        default=DEFAULT_LLM_MODEL,
        help=f"LLM model for audit/imputation (default: {DEFAULT_LLM_MODEL}).",
    )
    parser.add_argument(
        "--output-dir",
        help="Run output directory. Defaults to results/runs_v2/<timestamp>.",
    )
    parser.add_argument(
        "--groups",
        default="formal,pilot,assemble",
        help="Comma-separated groups to run: formal,pilot,assemble",
    )
    parser.add_argument(
        "--print-plan",
        action="store_true",
        help="Print the execution plan and exit without running commands.",
    )
    return parser.parse_args(argv)


def _normalize_groups(raw: str) -> tuple[str, ...]:
    allowed = {"formal", "pilot", "assemble"}
    groups = tuple(g.strip() for g in raw.split(",") if g.strip())
    if not groups:
        raise ValueError("At least one group must be selected.")
    invalid = [g for g in groups if g not in allowed]
    if invalid:
        raise ValueError(f"Unsupported groups: {', '.join(invalid)}")
    return groups


def build_run_config(args: argparse.Namespace, project_root: Path, timestamp: str | None = None) -> RunConfigV2:
    ts = timestamp or datetime.now().strftime("%Y%m%d_%H%M%S")
    if args.output_dir:
        run_root = Path(args.output_dir).resolve()
    else:
        run_root = (project_root / "results" / "runs_v2" / ts).resolve()
    groups = _normalize_groups(args.groups)
    formal_root = run_root / "formal_results"
    pilot_root = run_root / "pilot_validation"
    current_output_root = run_root / "current_output"
    return RunConfigV2(
        project_root=project_root.resolve(),
        run_root=run_root,
        logs_root=run_root / "logs",
        formal_root=formal_root,
        pilot_root=pilot_root,
        current_output_root=current_output_root,
        formal_raw_root=formal_root / "raw",
        formal_summary_root=formal_root / "summary",
        formal_report_root=formal_root / "report",
        formal_logs_root=formal_root / "logs",
        pilot_logs_root=pilot_root / "logs",
        sample_limit=args.n,
        pilot_n=int(args.pilot_n),
        llm_model=args.llm_model,
        selected_groups=groups,
        print_plan=bool(args.print_plan),
    )


def ensure_dirs(config: RunConfigV2) -> None:
    for path in [
        config.run_root,
        config.logs_root,
        config.formal_root,
        config.pilot_root,
        config.current_output_root,
        config.formal_raw_root,
        config.formal_summary_root,
        config.formal_report_root,
        config.formal_logs_root,
        config.pilot_logs_root,
    ]:
        path.mkdir(parents=True, exist_ok=True)


def _base_env(config: RunConfigV2) -> dict[str, str]:
    env = os.environ.copy()
    env["BATTERYCLAW_LLM_BACKEND"] = "openai"
    env["BATTERYCLAW_LLM_MODEL"] = config.llm_model
    env["BATTERYCLAW_LLM_IMPUTE_MODEL"] = config.llm_model
    env.setdefault("OPENAI_API_KEY", "ollama")
    env.setdefault("OPENAI_BASE_URL", "http://localhost:11434/v1")
    env.setdefault("OMP_NUM_THREADS", "1")
    env.setdefault("OPENBLAS_NUM_THREADS", "1")
    env.setdefault("MKL_NUM_THREADS", "1")
    env.setdefault("VECLIB_MAXIMUM_THREADS", "1")
    env.setdefault("NUMEXPR_NUM_THREADS", "1")
    env.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
    if config.sample_limit is None:
        env.pop("BATTERYCLAW_N_SAMPLES", None)
    else:
        env["BATTERYCLAW_N_SAMPLES"] = str(config.sample_limit)
    return env


def build_execution_plan(config: RunConfigV2) -> list[dict]:
    plan: list[dict] = []
    if "formal" in config.selected_groups:
        plan.extend(
            [
                {
                    "group": "formal",
                    "label": "formal: source benchmark + source audit + source/cross timing report",
                    "kind": "command",
                },
                {
                    "group": "formal",
                    "label": "formal: cross-dataset transfer timing inputs",
                    "kind": "command",
                },
                {
                    "group": "formal",
                    "label": "formal: robustness audit",
                    "kind": "command",
                },
            ]
        )
    if "pilot" in config.selected_groups:
        plan.extend(
            [
                {
                    "group": "pilot",
                    "label": f"pilot: rf vs rf(saber) compare (n={config.pilot_n})",
                    "kind": "command",
                },
                {
                    "group": "pilot",
                    "label": "pilot: validator-only recompute",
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
    with log_path.open("w") as log_fh:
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


def _run_formal(config: RunConfigV2) -> None:
    env = _base_env(config)

    env_source = dict(env)
    env_source["BATTERYCLAW_SOURCE_OUTPUT_DIR"] = str(config.formal_raw_root / "source")
    env_source["BATTERYCLAW_SOURCE_RESULTS_DIR"] = str(config.formal_raw_root / "source")
    env_source["BATTERYCLAW_EXPORT_FULL_SOURCE_AUDITS"] = "1"
    _run_logged(
        [sys.executable, "scripts/a2a_vs_standalone.py"],
        cwd=config.project_root,
        env=env_source,
        log_path=config.formal_logs_root / "source_benchmark.log",
        label="formal: source benchmark + source audit + source/cross timing report",
    )

    env_cross = dict(env)
    env_cross["BATTERYCLAW_CROSS_OUTPUT_DIR"] = str(config.formal_raw_root / "cross_dataset")
    _run_logged(
        [sys.executable, "scripts/cross_dataset_eval.py"],
        cwd=config.project_root,
        env=env_cross,
        log_path=config.formal_logs_root / "cross_dataset.log",
        label="formal: cross-dataset transfer timing inputs",
    )

    env_robust = dict(env)
    env_robust["BATTERYCLAW_ROBUSTNESS_OUTPUT_DIR"] = str(config.formal_raw_root / "robustness")
    env_robust["BATTERYCLAW_ROBUSTNESS_ONLY_SABER"] = "1"
    env_robust["BATTERYCLAW_EXPORT_ROBUSTNESS_AUDITS"] = "1"
    _run_logged(
        [sys.executable, "scripts/robustness_eval.py"],
        cwd=config.project_root,
        env=env_robust,
        log_path=config.formal_logs_root / "robustness_eval.log",
        label="formal: robustness audit",
    )

    timing_cmd = [
        sys.executable,
        "scripts/collect_per_model_timing.py",
        "--output-dir",
        str(config.formal_raw_root / "timing"),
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

    report_cmd = [
        sys.executable,
        "scripts/build_1000_result_report.py",
        "--source-json",
        str(config.formal_raw_root / "source" / "a2a_vs_standalone.json"),
        "--cross-json",
        str(config.formal_raw_root / "cross_dataset" / "cross_dataset_results.json"),
        "--robust-json",
        str(config.formal_raw_root / "robustness" / "robustness_eval.json"),
        "--source-timing-json",
        str(config.formal_raw_root / "source" / "source_timing_summary.json"),
        "--cross-timing-json",
        str(config.formal_raw_root / "cross_dataset" / "cross_timing_summary.json"),
        "--full-timing-json",
        str(config.formal_raw_root / "timing" / "full_timing.json"),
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
    ]
    _run_logged(
        report_cmd,
        cwd=config.project_root,
        env=env,
        log_path=config.formal_logs_root / "report_build.log",
        label="formal: report build",
    )


def _run_pilot(config: RunConfigV2) -> None:
    env = _base_env(config)
    compare_root = config.pilot_root / "compare_raw"
    compare_cmd = [
        sys.executable,
        "scripts/run_source_rf_vs_rf_saber_llm_compare.py",
        "--n",
        str(config.pilot_n),
        "--result-dir",
        str(compare_root),
    ]
    _run_logged(
        compare_cmd,
        cwd=config.project_root,
        env=env,
        log_path=config.pilot_logs_root / "compare.log",
        label=f"pilot: rf vs rf(saber) compare (n={config.pilot_n})",
    )

    recompute_cmd = [
        sys.executable,
        "scripts/recompute_source_rf_vs_rf_saber_validation.py",
        "--input-dir",
        str(compare_root),
        "--result-dir",
        str(config.pilot_root),
    ]
    _run_logged(
        recompute_cmd,
        cwd=config.project_root,
        env=env,
        log_path=config.pilot_logs_root / "recompute.log",
        label="pilot: validator-only recompute",
    )


def _assemble_current_output(config: RunConfigV2) -> None:
    formal_appendix = config.formal_report_root / "experiment_appendix_tables.md"
    pilot_report = config.pilot_root / "report" / "experiment_report.md"
    pilot_appendix = config.pilot_root / "report" / "experiment_appendix_tables.md"

    for path in [
        config.current_output_root / "formal_results",
        config.current_output_root / "pilot_validation",
    ]:
        path.mkdir(parents=True, exist_ok=True)

    if formal_appendix.exists():
        shutil.copy2(
            formal_appendix,
            config.current_output_root / "formal_results" / "1000_result_appendix_tables.md",
        )
    if pilot_report.exists():
        shutil.copy2(
            pilot_report,
            config.current_output_root / "pilot_validation" / "experiment_report.md",
        )
    if pilot_appendix.exists():
        shutil.copy2(
            pilot_appendix,
            config.current_output_root / "pilot_validation" / "experiment_appendix_tables.md",
        )


def write_manifest(config: RunConfigV2) -> None:
    payload = {
        **asdict(config),
        "project_root": str(config.project_root),
        "run_root": str(config.run_root),
        "logs_root": str(config.logs_root),
        "formal_root": str(config.formal_root),
        "pilot_root": str(config.pilot_root),
        "current_output_root": str(config.current_output_root),
        "formal_raw_root": str(config.formal_raw_root),
        "formal_summary_root": str(config.formal_summary_root),
        "formal_report_root": str(config.formal_report_root),
        "formal_logs_root": str(config.formal_logs_root),
        "pilot_logs_root": str(config.pilot_logs_root),
        "selected_groups": list(config.selected_groups),
        "execution_plan": build_execution_plan(config),
    }
    (config.run_root / "run_manifest.json").write_text(json.dumps(payload, indent=2))


def print_plan(config: RunConfigV2) -> None:
    print("Execution plan:")
    for step in build_execution_plan(config):
        print(f"- [{step['group']}] {step['label']}")


def main() -> None:
    args = parse_args()
    project_root = Path(__file__).resolve().parent
    config = build_run_config(args, project_root=project_root)
    ensure_dirs(config)
    write_manifest(config)

    if config.print_plan:
        print_plan(config)
        return

    if "formal" in config.selected_groups:
        _run_formal(config)
    if "pilot" in config.selected_groups:
        _run_pilot(config)
    if "assemble" in config.selected_groups:
        _assemble_current_output(config)

    print(f"\nDone. Run root: {config.run_root}")


if __name__ == "__main__":
    main()
