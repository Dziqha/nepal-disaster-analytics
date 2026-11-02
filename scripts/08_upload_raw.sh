#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/../env.sh"

if [ ! -f "$NEPAL_CSV_RAW" ]; then
  printf 'ERROR: file salinan tidak ditemukan: %s\n' "$NEPAL_CSV_RAW" >&2
  printf 'Jalankan scripts/02_prepare_data.sh terlebih dahulu.\n' >&2
  exit 1
fi

if ! podman exec nepal-namenode hdfs dfsadmin -report >/dev/null 2>&1; then
  printf 'ERROR: NameNode belum berjalan. Jalankan scripts/05_start_cluster.sh.\n' >&2
  exit 1
fi

podman exec nepal-namenode hdfs dfs -mkdir -p /data/raw /warehouse /user/root

if podman exec nepal-namenode hdfs dfs -test -e /data/raw/nepal_disaster.csv; then
  printf 'File sudah ada di HDFS; tidak menimpa.\n'
else
  podman exec -i nepal-namenode hdfs dfs -put - /data/raw/nepal_disaster.csv < "$NEPAL_CSV_RAW"
  printf 'Upload selesai.\n'
fi

podman exec nepal-namenode hdfs dfs -ls -h /data/raw
