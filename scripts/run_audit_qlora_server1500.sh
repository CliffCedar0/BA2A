#!/usr/bin/env bash
set -euo pipefail

dry_run=0
stage="run-all"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run)
      dry_run=1
      shift
      ;;
    --stage)
      stage="${2:-}"
      shift 2
      ;;
    *)
      echo "unknown argument: $1" >&2
      exit 2
      ;;
  esac
done

: "${AUDIT_QLORA_SELECTION_MANIFEST:?AUDIT_QLORA_SELECTION_MANIFEST is required}"
: "${AUDIT_QLORA_SPLIT_MANIFEST:?AUDIT_QLORA_SPLIT_MANIFEST is required}"

run_dir="${AUDIT_QLORA_RUN_DIR:-runs/source1500-$(date +%Y%m%d-%H%M%S)}"
logs_dir="$run_dir/logs"
status_dir="$run_dir/status"

if [[ "$dry_run" -eq 1 ]]; then
  cat <<EOF
server1500 dry-run
stage=$stage
config=configs/audit_qlora/source1500.json
parents=1500
workers=1
service=127.0.0.1:18080
logs/$stage.log
status_dir=$status_dir
selection_manifest=$AUDIT_QLORA_SELECTION_MANIFEST
split_manifest=$AUDIT_QLORA_SPLIT_MANIFEST
completion_marker=RUN_COMPLETE
EOF
  exit 0
fi

mkdir -p "$logs_dir" "$status_dir"
uv run python scripts/audit_qlora.py "$stage" \
  --input-stage "$run_dir/preflight" \
  --input-hash "${AUDIT_QLORA_INPUT_HASH:?AUDIT_QLORA_INPUT_HASH is required}" \
  > "$logs_dir/$stage.log" 2>&1
touch "$status_dir/RUN_COMPLETE"
