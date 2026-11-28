from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from batteryclaw.liu_vin93_preprocessing import (
    build_factory_document_evidence,
    run_auditbench_llm_consistency,
)


DEFAULT_AUDITBENCH_DIR = Path("artifacts/liu_preprocessed/vin93/saber_auditbench")


def _load_json(path: Path) -> dict:
    if not path.exists() or path.stat().st_size == 0:
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _load_jsonl(path: Path) -> list[dict]:
    if not path.exists() or path.stat().st_size == 0:
        return []
    records: list[dict] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            records.append(json.loads(line))
    return records


def _write_jsonl(path: Path, records: list[dict]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run local LLM consistency audit for Liu vin93 SABER-AuditBench.")
    parser.add_argument("--auditbench-dir", type=Path, default=DEFAULT_AUDITBENCH_DIR)
    parser.add_argument("--model", default=os.environ.get("BATTERYCLAW_LLM_MODEL", "qwen2.5:7b"))
    parser.add_argument("--base-url", default=os.environ.get("OPENAI_BASE_URL", "http://localhost:11434/v1"))
    parser.add_argument("--max-cases", type=int, default=None)
    parser.add_argument("--timeout-s", type=float, default=120.0)
    args = parser.parse_args(argv)

    packages = _load_jsonl(args.auditbench_dir / "evidence_packages.jsonl")
    if args.max_cases is not None:
        packages = packages[: args.max_cases]
    factory_evidence = _load_json(args.auditbench_dir / "factory_document_evidence.json")
    if not factory_evidence:
        factory_evidence = build_factory_document_evidence([])

    reviews, summary = run_auditbench_llm_consistency(
        packages,
        factory_evidence,
        model=args.model,
        base_url=args.base_url,
        timeout_s=args.timeout_s,
    )
    summary["auditbench_dir"] = str(args.auditbench_dir)
    summary["max_cases"] = args.max_cases
    _write_jsonl(args.auditbench_dir / "llm_consistency_reviews.jsonl", reviews)
    (args.auditbench_dir / "llm_consistency_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"auditbench_dir={args.auditbench_dir}")
    print(f"review_count={summary['review_count']}")
    print(f"completed_count={summary['completed_count']}")
    print(f"model={summary['model']}")
    print(f"factory_document_status={summary['factory_document_status']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
