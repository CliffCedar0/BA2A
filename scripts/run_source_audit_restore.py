#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path


ROOT = Path("/Users/cliffcedar/Desktop/code/Battery_A2A_Framework")
RESULTS_ROOT = ROOT / "results"


def run(cmd: list[str], env: dict[str, str]) -> None:
    print(f"$ {' '.join(cmd)}")
    subprocess.run(cmd, check=True, env=env)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--n", type=int, default=1000)
    parser.add_argument("--result-dir", type=Path, default=None)
    args = parser.parse_args()

    timestamp = time.strftime("%Y%m%d_%H%M%S")
    result_dir = args.result_dir or (RESULTS_ROOT / f"{timestamp}_source1000_audit_restore")
    raw_source_dir = result_dir / "raw" / "source"
    report_dir = result_dir / "report"
    summary_dir = result_dir / "summary"
    raw_source_dir.mkdir(parents=True, exist_ok=True)
    report_dir.mkdir(parents=True, exist_ok=True)
    summary_dir.mkdir(parents=True, exist_ok=True)

    env = os.environ.copy()
    env["BATTERYCLAW_N_SAMPLES"] = str(args.n)
    env["BATTERYCLAW_SOURCE_OUTPUT_DIR"] = str(raw_source_dir)
    env["BATTERYCLAW_SOURCE_RESULTS_DIR"] = str(raw_source_dir)
    env["BATTERYCLAW_EXPORT_FULL_SOURCE_AUDITS"] = "1"
    env["BATTERYCLAW_FORCE_AU_ONLY_POLICY"] = "1"
    env["BATTERYCLAW_SKIP_SAMPLE_AUDITS"] = "1"
    env["BATTERYCLAW_AUDIT_SAMPLE_WORKERS"] = env.get("BATTERYCLAW_AUDIT_SAMPLE_WORKERS", "2")
    env["BATTERYCLAW_AUDIT_EXPORT_WORKERS"] = env.get("BATTERYCLAW_AUDIT_EXPORT_WORKERS", "4")
    env["SKIP_LLM"] = "0"

    run(
        [sys.executable, str(ROOT / "scripts" / "a2a_vs_standalone.py")],
        env=env,
    )
    run(
        [
            sys.executable,
            str(ROOT / "scripts" / "build_source_audit_restore_report.py"),
            "--source-json",
            str(raw_source_dir / "a2a_vs_standalone.json"),
            "--report-dir",
            str(report_dir),
            "--summary-dir",
            str(summary_dir),
        ],
        env=env,
    )

    manifest = {
        "mode": "source-only-audit-restore",
        "n_samples": args.n,
        "policy_mode": "AU-only routed",
        "source_json": str(raw_source_dir / "a2a_vs_standalone.json"),
        "audit_manifest": str(raw_source_dir / "audit_reports" / "audit_manifest.json"),
        "report_md": str(report_dir / "experiment_report.md"),
        "appendix_md": str(report_dir / "experiment_appendix_tables.md"),
    }
    (result_dir / "run_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Results written to: {result_dir}")


if __name__ == "__main__":
    main()
