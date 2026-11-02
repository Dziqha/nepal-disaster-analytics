#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/../env.sh"

if [ ! -f "$NEPAL_DISTRICTS_GEOJSON" ]; then
  printf 'ERROR: GeoJSON belum tersedia: %s\n' "$NEPAL_DISTRICTS_GEOJSON" >&2
  printf 'Jalankan scripts/16_download_boundaries.sh terlebih dahulu.\n' >&2
  exit 1
fi

if [ ! -f "${PROJECT_ROOT}/output/analytics/events_by_district.csv" ]; then
  printf 'ERROR: events_by_district.csv belum ada. Jalankan scripts/13_run_analytics.sh.\n' >&2
  exit 1
fi

if ! podman exec nepal-spark true >/dev/null 2>&1; then
  printf 'ERROR: container nepal-spark belum berjalan. Jalankan scripts/05_start_cluster.sh.\n' >&2
  exit 1
fi

mkdir -p "${PROJECT_ROOT}/output/logs"

podman exec nepal-spark python3 /workspace/jobs/make_district_map.py \
  2>&1 | tee "${PROJECT_ROOT}/output/logs/make_district_map.log"
