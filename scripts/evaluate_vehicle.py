from __future__ import annotations

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT, ROOT / "src"):
    location = str(candidate)
    if location not in sys.path:
        sys.path.insert(0, location)

from batteryclaw.pipeline import AuditRequest, run_audit_pipeline


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Liu-style BatteryClaw SOH evaluation.")
    parser.add_argument("vehicle_file", type=Path)
    parser.add_argument("--output-dir", type=Path, default=Path("artifacts"))
    parser.add_argument("--model-checkpoint", type=Path, default=None)
    parser.add_argument("--ocv-table-path", type=Path, default=None)
    parser.add_argument("--jurisdiction", default="Australia")
    parser.add_argument("--audit-mode", default="path_b_full", choices=["path_b_full", "path_b_no_policy"])
    parser.add_argument(
        "--policy-routing-mode",
        default="jurisdiction_routed",
        choices=["jurisdiction_routed", "mixed_corpus_stress"],
    )
    parser.add_argument(
        "--path-a-input-mode",
        default="saber_evidence",
        choices=["raw_benchmark", "saber_evidence"],
    )
    parser.add_argument("--relaxed", action="store_true")
    args = parser.parse_args()
    result = run_audit_pipeline(
        AuditRequest(
            dataset_root=args.vehicle_file.parent,
            vehicle_file=args.vehicle_file,
            task_type="audit",
            report_mode="audit",
            model_checkpoint=args.model_checkpoint,
            ocv_table_path=args.ocv_table_path,
            language="en",
            output_dir=args.output_dir,
            jurisdiction=args.jurisdiction,
            audit_mode=args.audit_mode,
            policy_routing_mode=args.policy_routing_mode,
            path_a_input_mode=args.path_a_input_mode,
            strict=not args.relaxed,
        )
    )
    print(result.status)
    print(result.evidence_path)
    print(result.report_path)
    return 0 if result.status == "ok" else 2


if __name__ == "__main__":
    raise SystemExit(main())
