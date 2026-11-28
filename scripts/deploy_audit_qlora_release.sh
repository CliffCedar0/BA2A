#!/usr/bin/env bash
set -euo pipefail

dry_run=0
release=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run)
      dry_run=1
      shift
      ;;
    --release)
      release="${2:-}"
      shift 2
      ;;
    *)
      echo "unknown argument: $1" >&2
      exit 2
      ;;
  esac
done

if [[ -z "$release" ]]; then
  echo "--release is required" >&2
  exit 2
fi

: "${BASTION_HOST:?BASTION_HOST is required}"
: "${TARGET_HOST:?TARGET_HOST is required}"
: "${AUDIT_QLORA_SELECTION_MANIFEST:?AUDIT_QLORA_SELECTION_MANIFEST is required}"
: "${AUDIT_QLORA_SPLIT_MANIFEST:?AUDIT_QLORA_SPLIT_MANIFEST is required}"

target_root="/mnt/data3/weisong/weisong2.0/EVA-Batt"
release_dir="$target_root/releases/$release"

if [[ "$dry_run" -eq 1 ]]; then
  cat <<EOF
deploy dry-run
release=$release
release_dir=$release_dir
BASTION_HOST=$BASTION_HOST
TARGET_HOST=$TARGET_HOST
AUDIT_QLORA_SELECTION_MANIFEST=$AUDIT_QLORA_SELECTION_MANIFEST
AUDIT_QLORA_SPLIT_MANIFEST=$AUDIT_QLORA_SPLIT_MANIFEST
archive_policy=committed-source-plus-frozen-manifests
overwrite_existing_release=false
EOF
  exit 0
fi

if [[ -e "$release_dir" ]]; then
  echo "release already exists: $release_dir" >&2
  exit 1
fi

tmp_archive="$(mktemp -t audit-qlora-release.XXXXXX.tar)"
git archive --format=tar --output="$tmp_archive" "$release"
sha256sum "$tmp_archive" > "$tmp_archive.sha256"

echo "prepared release archive for $release"
echo "target=$TARGET_HOST:$release_dir"
echo "archive=$tmp_archive"
