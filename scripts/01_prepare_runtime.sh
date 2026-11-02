#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/../env.sh"

for d in \
  "" \
  cluster \
  cluster/namenode \
  cluster/namenode-tmp \
  cluster/datanode1 \
  cluster/datanode1-tmp \
  cluster/datanode2 \
  cluster/datanode2-tmp \
  spark-tmp \
  logs; do
  mkdir -p "${NEPAL_RUNTIME_ROOT}/${d}"
done

fstype="$(findmnt -no FSTYPE --target "$NEPAL_RUNTIME_ROOT")"
case "$fstype" in
  ntfs|ntfs3|fuseblk)
    printf 'ERROR: runtime berada di filesystem %s. Gunakan btrfs/ext4/xfs.\n' "$fstype" >&2
    exit 1
    ;;
esac

chmod 700 "$NEPAL_RUNTIME_ROOT"

printf 'runtime_root=%s\n' "$NEPAL_RUNTIME_ROOT"
printf 'runtime_fstype=%s\n' "$fstype"
find "$NEPAL_RUNTIME_ROOT" -maxdepth 2 -type d | sort
