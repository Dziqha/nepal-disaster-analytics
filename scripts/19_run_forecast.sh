#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/../env.sh"

if [ ! -f "${PROJECT_ROOT}/output/analytics/events_by_year_month.csv" ]; then
  printf 'ERROR: events_by_year_month.csv belum ada. Jalankan scripts/13_run_analytics.sh.\n' >&2
  exit 1
fi

if ! podman exec nepal-spark true >/dev/null 2>&1; then
  printf 'ERROR: container nepal-spark belum berjalan. Jalankan scripts/05_start_cluster.sh.\n' >&2
  exit 1
fi

mkdir -p "${PROJECT_ROOT}/output/logs"

podman exec nepal-spark python3 /workspace/jobs/run_forecast.py \
  2>&1 | tee "${PROJECT_ROOT}/output/logs/run_forecast.log"