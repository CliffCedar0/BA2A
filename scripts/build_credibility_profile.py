from __future__ import annotations

import argparse
from pathlib import Path

from batteryclaw.credibility_profile import (
    build_credibility_profile_from_vehicle_files,
    save_credibility_profile,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build a credibility_profile.json for A2A audit credibility evaluation.")
    parser.add_argument(
        "inputs",
        nargs="*",
        help="Vehicle CSV files to include. If omitted, --input-dir is required.",
    )
    parser.add_argument("--input-dir", type=Path, help="Directory containing source/reference CSV files.")
    parser.add_argument("--glob", default="*.csv", help="Glob used with --input-dir. Default: *.csv")
    parser.add_argument("--output", type=Path, required=True, help="Output credibility_profile.json path.")
    parser.add_argument("--profile-version", default="credibility-profile-v1", help="profile_version field.")
    parser.add_argument("--model-checkpoint", type=Path, default=None)
    parser.add_argument("--ocv-table-path", type=Path, default=None)
    parser.add_argument("--relaxed", action="store_true", help="Disable strict perception screening.")
    return parser.parse_args()


def collect_vehicle_files(args: argparse.Namespace) -> list[Path]:
    files = [Path(item) for item in args.inputs]
    if args.input_dir is not None:
        files.extend(sorted(Path(args.input_dir).glob(args.glob)))
    deduped = []
    seen: set[Path] = set()
    for path in files:
        resolved = path.resolve()
        if resolved in seen or not path.exists():
            continue
        deduped.append(path)
        seen.add(resolved)
    if not deduped:
        raise SystemExit("No vehicle CSV files found. Provide explicit files or --input-dir.")
    return deduped


def main() -> int:
    args = parse_args()
    vehicle_files = collect_vehicle_files(args)
    profile = build_credibility_profile_from_vehicle_files(
        vehicle_files,
        model_checkpoint=args.model_checkpoint,
        ocv_table_path=args.ocv_table_path,
        strict=not args.relaxed,
        profile_version=args.profile_version,
    )
    output_path = save_credibility_profile(profile, args.output)
    print(f"Wrote credibility profile with {len(vehicle_files)} input files to {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
