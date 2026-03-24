from __future__ import annotations

import argparse
from pathlib import Path

from .pipeline import AuditRequest, run_audit_pipeline


def main() -> int:
    parser = argparse.ArgumentParser(description="BatteryClaw minimal audit runtime.")
    parser.add_argument("vehicle_file", type=Path, help="Path to a Liu-format EV CSV file.")
    parser.add_argument("--dataset-root", type=Path, default=None, help="Dataset root directory.")
    parser.add_argument("--task-type", default="audit")
    parser.add_argument("--report-mode", default="audit")
    parser.add_argument("--model-checkpoint", type=Path, default=None)
    parser.add_argument("--ocv-table-path", type=Path, default=None)
    parser.add_argument("--language", default="en")
    parser.add_argument("--output-dir", type=Path, default=Path("artifacts"))
    args = parser.parse_args()

    request = AuditRequest(
        dataset_root=args.dataset_root or args.vehicle_file.parent,
        vehicle_file=args.vehicle_file,
        task_type=args.task_type,
        report_mode=args.report_mode,
        model_checkpoint=args.model_checkpoint,
        ocv_table_path=args.ocv_table_path,
        language=args.language,
        output_dir=args.output_dir,
    )
    result = run_audit_pipeline(request)
    print(result.status)
    print(result.evidence_path)
    print(result.report_path)
    return 0 if result.status == "ok" else 2


if __name__ == "__main__":
    raise SystemExit(main())
