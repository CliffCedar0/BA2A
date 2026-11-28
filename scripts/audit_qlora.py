#!/usr/bin/env python3
from __future__ import annotations

import sys
import types
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))
if "batteryclaw" not in sys.modules:
    package = types.ModuleType("batteryclaw")
    package.__path__ = [str(SRC / "batteryclaw")]
    sys.modules["batteryclaw"] = package

from batteryclaw.audit_qlora.cli import main


if __name__ == "__main__":
    raise SystemExit(main())
