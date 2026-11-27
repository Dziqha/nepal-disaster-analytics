#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/../env.sh"

STOP_CLUSTER=0

while [ "$#" -gt 0 ]; do
  case "$1" in
    --stop)
      STOP_CLUSTER=1
      shift
      ;;
    -h|--help)
      printf 'Usage: %s [--stop]\n' "$0"
      printf 'Menjalankan pipeline dari persiapan data sampai figure lanjutan, forecast, dashboard, dan bukti eksekusi.\n'
      printf '  --stop  hentikan cluster setelah pipeline selesai\n'
      exit 0
      ;;
    *)
      printf 'ERROR: argumen tidak dikenal: %s\n' "$1" >&2
      exit 2
      ;;
  esac
done

if ! command -v podman >/dev/null 2>&1; then
  printf 'ERROR: podman tidak ditemukan.\n' >&2
  exit 1
fi

if ! command -v podman-compose >/dev/null 2>&1; then
  printf 'ERROR: podman-compose tidak ditemukan.\n' >&2
  exit 1
fi

if [ ! -f "${NEPAL_RUNTIME_ROOT}/cluster/namenode/current/VERSION" ]; then
  printf 'ERROR: NameNode belum diformat.\n' >&2
  printf 'Jalankan scripts/04_format_hdfs.sh satu kali, lalu ulangi perintah ini.\n' >&2
  exit 1
fi

run_step() {
  local label="$1"
  local script="$2"
  printf '\n== %s ==\n' "$label"
  "${SCRIPT_DIR}/${script}"
}

run_step "Persiapan data" "02_prepare_data.sh"
run_step "Start cluster" "05_start_cluster.sh"
run_step "Upload CSV ke HDFS" "08_upload_raw.sh"
run_step "Verifikasi HDFS" "09_verify_hdfs.sh"
run_step "Buat tabel Iceberg" "10_create_tables.sh"
run_step "Ingest raw events" "11_ingest_raw.sh"
run_step "Build curated events" "12_build_curated.sh"
run_step "Analitik" "13_run_analytics.sh"
run_step "Unduh batas administrasi" "16_download_boundaries.sh"
run_step "Buat peta district" "17_make_map.sh"
run_step "Buat figure lanjutan" "18_make_advanced_figures.sh"
run_step "Forecast ilustratif" "19_run_forecast.sh"
run_step "Dashboard interaktif" "20_make_interactive_dashboard.sh"
run_step "Test pipeline" "14_run_tests.sh"
run_step "Kumpulkan bukti" "15_collect_evidence.sh"

printf '\nPipeline selesai.\n'
printf 'results=%s\n' "${PROJECT_ROOT}/docs/results.md"
printf 'analytics=%s\n' "${PROJECT_ROOT}/output/analytics"
printf 'figures=%s\n' "${PROJECT_ROOT}/output/figures"
printf 'evidence=%s\n' "${PROJECT_ROOT}/output/evidence"

if [ "$STOP_CLUSTER" -eq 1 ]; then
  run_step "Stop cluster" "06_stop_cluster.sh"
else
  printf 'Cluster tetap berjalan. Gunakan --stop untuk menghentikannya.\n'
fi
