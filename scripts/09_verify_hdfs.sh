#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/../env.sh"

if ! podman exec nepal-namenode hdfs dfsadmin -report >/dev/null 2>&1; then
  printf 'ERROR: NameNode belum berjalan. Jalankan scripts/05_start_cluster.sh.\n' >&2
  exit 1
fi

if ! podman exec nepal-namenode hdfs dfs -test -e /data/raw/nepal_disaster.csv; then
  printf 'ERROR: file belum ada di HDFS. Jalankan scripts/08_upload_raw.sh.\n' >&2
  exit 1
fi

local_sha="$(sha256sum "$NEPAL_CSV_RAW" | awk '{print $1}')"
remote_sha="$(podman exec nepal-namenode hdfs dfs -cat /data/raw/nepal_disaster.csv | sha256sum | awk '{print $1}')"

printf 'local_sha256=%s\n' "$local_sha"
printf 'hdfs_sha256=%s\n' "$remote_sha"
if [ "$local_sha" != "$remote_sha" ]; then
  printf 'ERROR: checksum HDFS tidak sama dengan file lokal.\n' >&2
  exit 1
fi

podman exec nepal-namenode hdfs dfs -stat '%b %n' /data/raw/nepal_disaster.csv
podman exec nepal-namenode hdfs dfs -ls -h /data/raw

fsck_out="$(podman exec nepal-namenode hdfs fsck /data/raw/nepal_disaster.csv -files -blocks -locations 2>&1)"
printf '%s\n' "$fsck_out"

replica_locations="$(printf '%s\n' "$fsck_out" | awk '{for (i = 1; i <= NF; i++) if ($i ~ /DatanodeInfoWithStorage/) count++} END {print count + 0}')"
printf 'replica_locations=%s\n' "$replica_locations"
if [ "$replica_locations" -lt 2 ]; then
  printf 'ERROR: blok belum memiliki dua replica pada dua DataNode.\n' >&2
  exit 1
fi

printf 'Verifikasi HDFS berhasil.\n'
