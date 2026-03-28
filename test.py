#!/usr/bin/env python3

import argparse
import json
import os
import subprocess
import sys
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path


DEFAULT_LLM_MODEL = "qwen2.5:7b"


@dataclass(frozen=True)
class RunConfig:
    project_root: Path
    run_root: Path
    raw_root: Path
    summary_root: Path
    report_root: Path
    logs_root: Path
    sample_limit: int | None
    llm_model: str
    include_baseline_robustness: bool
    source_results_dir: Path
    cross_results_dir: Path
    robustness_results_dir: Path
    timing_results_dir: Path
    report_md_path: Path
    appendix_md_path: Path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Unified Battery_A2A/SABER experiment runner."
    )
    parser.add_argument(
        "--n",
        type=int,
        help="Number of Lu source samples to use. Omit for full dataset.",
    )
    parser.add_argument(
        "--llm-model",
        default=DEFAULT_LLM_MODEL,
        help=f"LLM model for audit/imputation (default: {DEFAULT_LLM_MODEL}).",
    )
    parser.add_argument(
        "--output-dir",
        help="Run output directory. Defaults to results/runs/<timestamp>.",
    )
    parser.add_argument(
        "--include-baseline-robustness",
        action="store_true",
        help="Include standalone baselines in robustness evaluation. Default is SABER-only.",
    )
    return parser.parse_args()


def build_run_config(args: argparse.Namespace, project_root: Path, timestamp: str | None = None) -> RunConfig:
    ts = timestamp or datetime.now().strftime("%Y%m%d_%H%M%S")
    if args.output_dir:
        run_root = Path(args.output_dir).resolve()
    else:
        run_root = (project_root / "results" / "runs" / ts).resolve()
    raw_root = run_root / "raw"
    summary_root = run_root / "summary"
    report_root = run_root / "report"
    logs_root = run_root / "logs"
    return RunConfig(
        project_root=project_root.resolve(),
        run_root=run_root,
        raw_root=raw_root,
        summary_root=summary_root,
        report_root=report_root,
        logs_root=logs_root,
        sample_limit=args.n,
        llm_model=args.llm_model,
        include_baseline_robustness=bool(args.include_baseline_robustness),
        source_results_dir=raw_root / "source",
        cross_results_dir=raw_root / "cross_dataset",
        robustness_results_dir=raw_root / "robustness",
        timing_results_dir=raw_root / "timing",
        report_md_path=report_root / "experiment_report.md",
        appendix_md_path=report_root / "experiment_appendix_tables.md",
    )


def ensure_dirs(config: RunConfig) -> None:
    for path in [
        config.run_root,
        config.raw_root,
        config.summary_root,
        config.report_root,
        config.logs_root,
        config.source_results_dir,
        config.cross_results_dir,
        config.robustness_results_dir,
        config.timing_results_dir,
    ]:
        path.mkdir(parents=True, exist_ok=True)


def _base_env(config: RunConfig) -> dict[str, str]:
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


def run_source_experiment(config: RunConfig) -> None:
    env = _base_env(config)
    env["BATTERYCLAW_SOURCE_OUTPUT_DIR"] = str(config.source_results_dir)
    env["BATTERYCLAW_SOURCE_RESULTS_DIR"] = str(config.source_results_dir)
    _run_logged(
        [sys.executable, "scripts/a2a_vs_standalone.py"],
        cwd=config.project_root,
        env=env,
        log_path=config.logs_root / "source_benchmark.log",
        label="source benchmark + source LLM audit + ablations",
    )


def run_cross_experiment(config: RunConfig) -> None:
    env = _base_env(config)
    env["BATTERYCLAW_CROSS_OUTPUT_DIR"] = str(config.cross_results_dir)
    _run_logged(
        [sys.executable, "scripts/cross_dataset_eval.py"],
        cwd=config.project_root,
        env=env,
        log_path=config.logs_root / "cross_dataset.log",
        label="cross-dataset transfer + cross LLM audit",
    )


def run_robustness_experiment(config: RunConfig) -> None:
    env = _base_env(config)
    env["BATTERYCLAW_ROBUSTNESS_OUTPUT_DIR"] = str(config.robustness_results_dir)
    env["BATTERYCLAW_ROBUSTNESS_ONLY_SABER"] = "0" if config.include_baseline_robustness else "1"
    _run_logged(
        [sys.executable, "scripts/robustness_eval.py"],
        cwd=config.project_root,
        env=env,
        log_path=config.logs_root / "robustness_eval.log",
        label="robustness evaluation",
    )


def run_per_model_timing(config: RunConfig) -> None:
    env = _base_env(config)
    cmd = [
        sys.executable,
        "scripts/collect_per_model_timing.py",
        "--output-dir",
        str(config.timing_results_dir),
    ]
    if config.sample_limit is not None:
        cmd.extend(["--n", str(config.sample_limit)])
    _run_logged(
        cmd,
        cwd=config.project_root,
        env=env,
        log_path=config.logs_root / "per_model_timing.log",
        label="per-model timing collection",
    )


def run_report(config: RunConfig) -> None:
    env = _base_env(config)
    cmd = [
        sys.executable,
        "scripts/build_1000_result_report.py",
        "--source-json",
        str(config.source_results_dir / "a2a_vs_standalone.json"),
        "--cross-json",
        str(config.cross_results_dir / "cross_dataset_results.json"),
        "--robust-json",
        str(config.robustness_results_dir / "robustness_eval.json"),
        "--source-timing-json",
        str(config.source_results_dir / "source_timing_summary.json"),
        "--cross-timing-json",
        str(config.cross_results_dir / "cross_timing_summary.json"),
        "--full-timing-json",
        str(config.timing_results_dir / "full_timing.json"),
        "--report-root",
        str(config.report_root),
        "--summary-dir",
        str(config.summary_root),
        "--report-path",
        str(config.report_md_path),
        "--appendix-path",
        str(config.appendix_md_path),
        "--title",
        "Unified Experiment Report",
    ]
    _run_logged(
        cmd,
        cwd=config.project_root,
        env=env,
        log_path=config.logs_root / "report_build.log",
        label="report generation",
    )


def write_manifest(config: RunConfig) -> None:
    manifest = {
        **asdict(config),
        "project_root": str(config.project_root),
        "run_root": str(config.run_root),
        "raw_root": str(config.raw_root),
        "summary_root": str(config.summary_root),
        "report_root": str(config.report_root),
        "logs_root": str(config.logs_root),
        "source_results_dir": str(config.source_results_dir),
        "cross_results_dir": str(config.cross_results_dir),
        "robustness_results_dir": str(config.robustness_results_dir),
        "timing_results_dir": str(config.timing_results_dir),
        "report_md_path": str(config.report_md_path),
        "appendix_md_path": str(config.appendix_md_path),
    }
    (config.run_root / "run_manifest.json").write_text(json.dumps(manifest, indent=2))


def main() -> None:
    args = parse_args()
    project_root = Path(__file__).resolve().parent
    config = build_run_config(args, project_root=project_root)
    ensure_dirs(config)
    write_manifest(config)

    run_source_experiment(config)
    run_cross_experiment(config)
    run_robustness_experiment(config)
    run_per_model_timing(config)
    run_report(config)

    print(f"\nDone. Report: {config.report_md_path}")


if __name__ == "__main__":
    main()
