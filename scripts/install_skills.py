from __future__ import annotations

import argparse
import shutil
from pathlib import Path


def install_skills(root: Path, target: Path) -> None:
    dev_source = root / ".claude" / "skills"
    runtime_source = root / "container" / "skills"
    dev_target = target / "dev"
    runtime_target = target / "runtime"
    dev_target.mkdir(parents=True, exist_ok=True)
    runtime_target.mkdir(parents=True, exist_ok=True)

    _copy_children(dev_source, dev_target)
    _copy_children(runtime_source, runtime_target)


def main() -> int:
    parser = argparse.ArgumentParser(description="Install BatteryClaw skill directories into a target path.")
    parser.add_argument("--target", type=Path, required=True)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    install_skills(args.root.resolve(), args.target.resolve())
    print(args.target.resolve())
    return 0


def _copy_children(source: Path, target: Path) -> None:
    for child in source.iterdir():
        destination = target / child.name
        if child.is_dir():
            shutil.copytree(child, destination, dirs_exist_ok=True)


if __name__ == "__main__":
    raise SystemExit(main())
