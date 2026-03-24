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

from batteryclaw.triage import triage_vehicle_file


def main() -> int:
    parser = argparse.ArgumentParser(description="Run BatteryClaw data triage on a Liu-format EV CSV.")
    parser.add_argument("vehicle_file", type=Path)
    args = parser.parse_args()
    print(json.dumps(triage_vehicle_file(args.vehicle_file), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
