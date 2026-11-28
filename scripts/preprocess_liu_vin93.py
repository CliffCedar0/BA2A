from __future__ import annotations

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT, ROOT / "src"):
    location = str(candidate)
    if location not in sys.path:
        sys.path.insert(0, location)

from batteryclaw.liu_vin93_preprocessing import main


if __name__ == "__main__":
    raise SystemExit(main())
