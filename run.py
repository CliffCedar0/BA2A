#!/usr/bin/env python3
"""
SABER Unified Experiment Runner
================================
Single entry point for all Battery_A2A_Framework experiments.

Usage:
    python run.py                                # full dataset, all stages
    python run.py --n 100                        # 100 samples
    python run.py --n 1000 --groups formal       # formal only
    python run.py --n 1000 --groups pilot        # pilot only
    python run.py --print-plan                   # show plan without running
    python run.py --ollama-url http://server:11434/v1  # remote Ollama
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

DEFAULT_LLM_MODEL = "qwen2.5:7b"
DEFAULT_OLLAMA_URL = "http://localhost:11434/v1"
DEFAULT_GROUPS = ("formal", "pilot", "assemble")
ALLOWED_GROUPS = {"formal", "pilot", "assemble"}


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class RunConfig:
    """Unified run configuration (merged from test.py + testV2.py)."""

    project_root: Path
    run_root: Path
    logs_root: Path

    # formal stage paths
    formal_root: Path
    formal_raw_root: Path
    formal_summary_root: Path
    formal_report_root: Path
    formal_logs_root: Path

    # pilot stage paths
    pilot_root: Path
    pilot_logs_root: Path

    # assemble output
    current_output_root: Path

    # run parameters
    sample_limit: int | None
    pilot_n: int
    llm_model: str
    ollama_url: str
    selected_groups: tuple[str, ...]
    include_baseline_robustness: bool
    print_plan: bool


# ---------------------------------------------------------------------------
# Argument parsing
# ---------------------------------------------------------------------------

def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="SABER unified experiment runner.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python run.py --n 100                        # 100 samples, all stages
  python run.py --n 1000 --groups formal       # formal only
  python run.py --print-plan                   # dry-run
  python run.py --ollama-url http://gpu:11434/v1  # remote server
        """,
    )
    parser.add_argument(
        "--n",
        type=int,
        default=None,
        help="Number of Lu source samples. Omit for full dataset.",
    )
    parser.add_argument(
        "--pilot-n",
        type=int,
        default=10,
        help="Sample count for RF vs RF(SABER) pilot validation (default: 10).",
    )
    parser.add_argument(
        "--llm-model",
        default=DEFAULT_LLM_MODEL,
        help=f"LLM model name (default: {DEFAULT_LLM_MODEL}).",
    )
    parser.add_argument(
        "--ollama-url",
        default=DEFAULT_OLLAMA_URL,
        help=f"Ollama-compatible API base URL (default: {DEFAULT_OLLAMA_URL}).",
    )
    parser.add_argument(
        "--output-dir",
        default=None,
        help="Run output directory. Defaults to results/runs/<timestamp>.",
    )
    parser.add_argument(
        "--groups",
        default="formal,pilot,assemble",
        help="Comma-separated stages to run: formal,pilot,assemble (default: all).",
    )
    parser.add_argument(
        "--include-baseline-robustness",
        action="store_true",
        help="Include standalone baselines in robustness evaluation (default: SABER-only).",
    )
    parser.add_argument(
        "--print-plan",
        action="store_true",
        help="Print the execution plan and exit without running.",
    )
    return parser.parse_args(argv)


# ---------------------------------------------------------------------------
# Config builder
# ---------------------------------------------------------------------------

def _normalize_groups(raw: str) -> tuple[str, ...]:
    groups = tuple(g.strip() for g in raw.split(",") if g.strip())
    if not groups:
        raise ValueError("At least one group must be selected.")
    invalid = [g for g in groups if g not in ALLOWED_GROUPS]
    if invalid:
        raise ValueError(f"Unsupported groups: {', '.join(invalid)}. Choose from: {', '.join(sorted(ALLOWED_GROUPS))}")
    return groups


def build_config(args: argparse.Namespace, project_root: Path) -> RunConfig:
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    if args.output_dir:
        run_root = Path(args.output_dir).resolve()
    else:
        n_tag = f"n{args.n}" if args.n else "full"
        run_root = (project_root / "results" / "runs" / f"{ts}_{n_tag}").resolve()

    groups = _normalize_groups(args.groups)
    formal_root = run_root / "formal_results"
    pilot_root = run_root / "pilot_validation"

    return RunConfig(
        project_root=project_root.resolve(),
        run_root=run_root,
        logs_root=run_root / "logs",
        formal_root=formal_root,
        formal_raw_root=formal_root / "raw",
        formal_summary_root=formal_root / "summary",
        formal_report_root=formal_root / "report",
        formal_logs_root=formal_root / "logs",
        pilot_root=pilot_root,
        pilot_logs_root=pilot_root / "logs",
        current_output_root=run_root / "current_output",
        sample_limit=args.n,
        pilot_n=int(args.pilot_n),
        llm_model=args.llm_model,
        ollama_url=args.ollama_url,
        selected_groups=groups,
        include_baseline_robustness=bool(args.include_baseline_robustness),
        print_plan=bool(args.print_plan),
    )


def ensure_dirs(config: RunConfig) -> None:
    for path in [
        config.run_root,
        config.logs_root,
        config.formal_root,
        config.formal_raw_root,
        config.formal_summary_root,
        config.formal_report_root,
        config.formal_logs_root,
        config.pilot_root,
        config.pilot_logs_root,
        config.current_output_root,
    ]:
        path.mkdir(parents=True, exist_ok=True)


# ---------------------------------------------------------------------------
# Environment
# ---------------------------------------------------------------------------

def _base_env(config: RunConfig) -> dict[str, str]:
    env = os.environ.copy()
    # LLM backend
    env["BATTERYCLAW_LLM_BACKEND"] = "openai"
    env["BATTERYCLAW_LLM_MODEL"] = config.llm_model
    env["BATTERYCLAW_LLM_IMPUTE_MODEL"] = config.llm_model
    env.setdefault("OPENAI_API_KEY", "ollama")
    env["OPENAI_BASE_URL"] = config.ollama_url
    # Thread pinning (avoid oversubscription on servers)
    for var in [
        "OMP_NUM_THREADS",
        "OPENBLAS_NUM_THREADS",
        "MKL_NUM_THREADS",
        "VECLIB_MAXIMUM_THREADS",
        "NUMEXPR_NUM_THREADS",
    ]:
        env.setdefault(var, "1")
    env.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
    # Sample limit
    if config.sample_limit is None:
        env.pop("BATTERYCLAW_N_SAMPLES", None)
    else:
        env["BATTERYCLAW_N_SAMPLES"] = str(config.sample_limit)
    return env


# ---------------------------------------------------------------------------
# Subprocess runner
# ---------------------------------------------------------------------------

def _run_logged(cmd: list[str], *, cwd: Path, env: dict[str, str], log_path: Path, label: str) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    print(f"\n{'='*60}")
    print(f"[run] {label}")
    print(f"[cmd] {' '.join(cmd)}")
    print(f"[log] {log_path}")
    print(f"{'='*60}")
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


# ---------------------------------------------------------------------------
# Stage runners
# ---------------------------------------------------------------------------

def _run_formal(config: RunConfig) -> None:
    """formal: source benchmark + cross-dataset + robustness + timing + report."""
    env = _base_env(config)

    # 1. Source benchmark + audit
    env_source = dict(env)
    env_source["BATTERYCLAW_SOURCE_OUTPUT_DIR"] = str(config.formal_raw_root / "source")
    env_source["BATTERYCLAW_SOURCE_RESULTS_DIR"] = str(config.formal_raw_root / "source")
    env_source["BATTERYCLAW_EXPORT_FULL_SOURCE_AUDITS"] = "1"
    _run_logged(
        [sys.executable, "scripts/a2a_vs_standalone.py"],
        cwd=config.project_root,
        env=env_source,
        log_path=config.formal_logs_root / "source_benchmark.log",
        label="formal: source benchmark + source audit",
    )

    # 2. Cross-dataset transfer
    env_cross = dict(env)
    env_cross["BATTERYCLAW_CROSS_OUTPUT_DIR"] = str(config.formal_raw_root / "cross_dataset")
    _run_logged(
        [sys.executable, "scripts/cross_dataset_eval.py"],
        cwd=config.project_root,
        env=env_cross,
        log_path=config.formal_logs_root / "cross_dataset.log",
        label="formal: cross-dataset transfer",
    )

    # 3. Robustness evaluation
    env_robust = dict(env)
    env_robust["BATTERYCLAW_ROBUSTNESS_OUTPUT_DIR"] = str(config.formal_raw_root / "robustness")
    env_robust["BATTERYCLAW_ROBUSTNESS_ONLY_SABER"] = "0" if config.include_baseline_robustness else "1"
    env_robust["BATTERYCLAW_EXPORT_ROBUSTNESS_AUDITS"] = "1"
    _run_logged(
        [sys.executable, "scripts/robustness_eval.py"],
        cwd=config.project_root,
        env=env_robust,
        log_path=config.formal_logs_root / "robustness_eval.log",
        label="formal: robustness audit",
    )

    # 4. Per-model timing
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

    # 5. Report generation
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
        "SABER Experiment Report",
    ]
    _run_logged(
        report_cmd,
        cwd=config.project_root,
        env=env,
        log_path=config.formal_logs_root / "report_build.log",
        label="formal: report build",
    )


def _run_pilot(config: RunConfig) -> None:
    """pilot: RF vs RF(SABER) comparison + validator recompute."""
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


def _assemble_current_output(config: RunConfig) -> None:
    """assemble: copy key outputs into current_output/ for easy access."""
    formal_appendix = config.formal_report_root / "experiment_appendix_tables.md"
    pilot_report = config.pilot_root / "report" / "experiment_report.md"
    pilot_appendix = config.pilot_root / "report" / "experiment_appendix_tables.md"

    for path in [
        config.current_output_root / "formal_results",
        config.current_output_root / "pilot_validation",
    ]:
        path.mkdir(parents=True, exist_ok=True)

    copies = [
        (formal_appendix, config.current_output_root / "formal_results" / "1000_result_appendix_tables.md"),
        (pilot_report, config.current_output_root / "pilot_validation" / "experiment_report.md"),
        (pilot_appendix, config.current_output_root / "pilot_validation" / "experiment_appendix_tables.md"),
    ]
    for src, dst in copies:
        if src.exists():
            shutil.copy2(src, dst)
            print(f"[assemble] {src.name} -> {dst}")
        else:
            print(f"[assemble] skip (not found): {src}")


# ---------------------------------------------------------------------------
# Plan & manifest
# ---------------------------------------------------------------------------

def build_execution_plan(config: RunConfig) -> list[dict]:
    plan: list[dict] = []
    if "formal" in config.selected_groups:
        plan.extend([
            {"group": "formal", "label": "source benchmark + source audit"},
            {"group": "formal", "label": "cross-dataset transfer"},
            {"group": "formal", "label": "robustness audit"},
            {"group": "formal", "label": "per-model timing collection"},
            {"group": "formal", "label": "report build"},
        ])
    if "pilot" in config.selected_groups:
        plan.extend([
            {"group": "pilot", "label": f"rf vs rf(saber) compare (n={config.pilot_n})"},
            {"group": "pilot", "label": "validator-only recompute"},
        ])
    if "assemble" in config.selected_groups:
        plan.append({"group": "assemble", "label": "current_output packaging"})
    return plan


def print_plan(config: RunConfig) -> None:
    n_str = str(config.sample_limit) if config.sample_limit else "full"
    print(f"\n{'='*60}")
    print(f"SABER Experiment Plan")
    print(f"{'='*60}")
    print(f"  Dataset size:  {n_str}")
    print(f"  Pilot samples: {config.pilot_n}")
    print(f"  LLM model:     {config.llm_model}")
    print(f"  Ollama URL:    {config.ollama_url}")
    print(f"  Output dir:    {config.run_root}")
    print(f"  Groups:        {', '.join(config.selected_groups)}")
    print(f"  Baseline robustness: {config.include_baseline_robustness}")
    print(f"{'='*60}")
    print(f"\nExecution steps:")
    for i, step in enumerate(build_execution_plan(config), 1):
        print(f"  {i}. [{step['group']}] {step['label']}")
    print()


def write_manifest(config: RunConfig) -> None:
    payload = {
        k: str(v) if isinstance(v, Path) else v
        for k, v in asdict(config).items()
    }
    payload["selected_groups"] = list(config.selected_groups)
    payload["execution_plan"] = build_execution_plan(config)
    payload["timestamp"] = datetime.now().isoformat()
    manifest_path = config.run_root / "run_manifest.json"
    manifest_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False))
    print(f"[manifest] {manifest_path}")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    args = parse_args()
    project_root = Path(__file__).resolve().parent
    config = build_config(args, project_root=project_root)

    if config.print_plan:
        print_plan(config)
        return

    ensure_dirs(config)
    write_manifest(config)
    print_plan(config)

    if "formal" in config.selected_groups:
        _run_formal(config)
    if "pilot" in config.selected_groups:
        _run_pilot(config)
    if "assemble" in config.selected_groups:
        _assemble_current_output(config)

    print(f"\n{'='*60}")
    print(f"Done. Run root: {config.run_root}")
    print(f"{'='*60}")


if __name__ == "__main__":
    main()
