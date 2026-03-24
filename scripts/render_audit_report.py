from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT, ROOT / "src"):
    location = str(candidate)
    if location not in sys.path:
        sys.path.insert(0, location)

from batteryclaw.reporting import render_markdown_report


def main() -> int:
    parser = argparse.ArgumentParser(description="Render a Markdown audit report from an evidence JSON file.")
    parser.add_argument("evidence_file", type=Path)
    parser.add_argument("--output-file", type=Path, default=None)
    args = parser.parse_args()

    evidence = json.loads(args.evidence_file.read_text(encoding="utf-8"))
    report = render_markdown_report(evidence)
    if args.output_file:
        args.output_file.write_text(report, encoding="utf-8")
        print(args.output_file.resolve())
    else:
        print(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
