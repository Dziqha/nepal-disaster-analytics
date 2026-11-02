#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/../env.sh"

if ! command -v podman >/dev/null 2>&1; then
  printf 'ERROR: podman belum terpasang. Jalankan Tahap 3.\n' >&2
  exit 1
fi

if ! podman image exists "$HADOOP_IMAGE"; then
  printf 'ERROR: image %s belum ada. Jalankan scripts/03_build_images.sh.\n' "$HADOOP_IMAGE" >&2
  exit 1
fi

name_dir="${NEPAL_RUNTIME_ROOT}/cluster/namenode"
tmp_dir="${NEPAL_RUNTIME_ROOT}/cluster/namenode-tmp"
mkdir -p "$name_dir" "$tmp_dir"

if [ -f "${name_dir}/current/VERSION" ]; then
  printf 'NameNode sudah diformat di %s; tidak memformat ulang.\n' "$name_dir"
  exit 0
fi

if [ -n "$(find "$name_dir" -mindepth 1 -maxdepth 1 -print -quit)" ]; then
  printf 'ERROR: direktori NameNode tidak kosong tetapi belum memiliki VERSION.\n' >&2
  printf 'Periksa %s secara manual; script menolak memformat ulang.\n' "$name_dir" >&2
  exit 1
fi

printf 'Memformat NameNode baru di %s\n' "$name_dir"
podman run --rm \
  -e HDFS_ROLE=format \
  -v "${name_dir}:/hadoop/name" \
  -v "${tmp_dir}:/hadoop/tmp" \
  "$HADOOP_IMAGE"
