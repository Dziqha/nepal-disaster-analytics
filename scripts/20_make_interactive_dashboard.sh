#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/../env.sh"

if [ ! -f "$NEPAL_DISTRICTS_GEOJSON" ]; then
  printf 'ERROR: GeoJSON belum tersedia: %s\n' "$NEPAL_DISTRICTS_GEOJSON" >&2
  printf 'Jalankan scripts/16_download_boundaries.sh terlebih dahulu.\n' >&2
  exit 1
fi

for input in \
  events_by_district.csv \
  events_by_district_year.csv \
  events_by_year.csv \
  events_by_month.csv \
  events_by_year_month.csv \
  district_seasonality.csv \
  summary.json; do
  if [ ! -f "${PROJECT_ROOT}/output/analytics/${input}" ]; then
    printf 'ERROR: %s belum ada. Jalankan scripts/13_run_analytics.sh.\n' "$input" >&2
    exit 1
  fi
done

if ! podman exec nepal-spark true >/dev/null 2>&1; then
  printf 'ERROR: container nepal-spark belum berjalan. Jalankan scripts/05_start_cluster.sh.\n' >&2
  exit 1
fi

mkdir -p "${PROJECT_ROOT}/output/logs"

podman exec nepal-spark python3 /workspace/jobs/make_interactive_dashboard.py \
  2>&1 | tee "${PROJECT_ROOT}/output/logs/make_interactive_dashboard.log"