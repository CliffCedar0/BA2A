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
        )
    )
    print(result.status)
    print(result.evidence_path)
    print(result.report_path)
    return 0 if result.status == "ok" else 2


if __name__ == "__main__":
    raise SystemExit(main())
