#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/../env.sh"

mkdir -p "${PROJECT_ROOT}/output/logs"

if ! podman container exists nepal-spark; then
  printf 'ERROR: container nepal-spark belum berjalan. Jalankan scripts/05_start_cluster.sh.\n' >&2
  exit 1
fi

podman exec nepal-spark spark-sql -f /workspace/sql/01_create_tables.sql \
  2>&1 | tee "${PROJECT_ROOT}/output/logs/create_tables.log"

podman exec nepal-spark spark-sql -e "SHOW TABLES IN iceberg.nepal;" \
  2>&1 | tee -a "${PROJECT_ROOT}/output/logs/create_tables.log"
