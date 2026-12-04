#!/usr/bin/env bash
set -euo pipefail

# Simulasi volume 1x / 10x / 100x untuk membuktikan skalabilitas pipeline.
# Sengaja TIDAK dijalankan otomatis oleh run_all.sh karena berat (~4 GB disk).
#
# Pemakaian:
#   ./scripts/21_benchmark_volume.sh            # 1x, 10x, 100x
#   ./scripts/21_benchmark_volume.sh 10 100     # skala tertentu
#   KEEP_VOLUME_CSV=1 ./scripts/21_benchmark_volume.sh 100
#
# Setelah selesai, CSV besar dihapus kecuali KEEP_VOLUME_CSV=1, karena checksum
# dan hasil benchmark sudah tersimpan sebagai bukti.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/../env.sh"

SCALES=("$@")
if [ "${#SCALES[@]}" -eq 0 ]; then
  SCALES=(1 10 100)
fi

MIN_FREE_GB=6
LOG_DIR="${PROJECT_ROOT}/output/logs"
VOLUME_DIR="${PROJECT_ROOT}/data/raw/volume"
HDFS_VOLUME_DIR="/data/raw/volume"
ANALYTICS_DIR="${PROJECT_ROOT}/output/analytics"
INGEST_JSONL="${ANALYTICS_DIR}/.volume_ingest_times.jsonl"
KEEP_VOLUME_CSV="${KEEP_VOLUME_CSV:-0}"

mkdir -p "${LOG_DIR}" "${VOLUME_DIR}" "${ANALYTICS_DIR}"
# Mulai bersih agar angka ingest dari run sebelumnya tidak tercampur.
: > "${INGEST_JSONL}"

if ! podman exec nepal-spark true >/dev/null 2>&1; then
  printf 'ERROR: container nepal-spark belum berjalan. Jalankan scripts/05_start_cluster.sh.\n' >&2
  exit 1
fi

if [ ! -f "${NEPAL_CSV_ORIGINAL}" ]; then
  printf 'ERROR: CSV asli tidak ditemukan: %s\n' "${NEPAL_CSV_ORIGINAL}" >&2
  exit 1
fi

free_gb="$(df -BG --output=avail "${PROJECT_ROOT}" | tail -n 1 | tr -dc '0-9')"
if [ -z "${free_gb}" ] || [ "${free_gb}" -lt "${MIN_FREE_GB}" ]; then
  printf 'ERROR: ruang kosong %s GB, minimal %s GB untuk simulasi volume.\n' \
    "${free_gb:-0}" "${MIN_FREE_GB}" >&2
  exit 1
fi
printf 'free_space_gb=%s\n' "${free_gb}"

# Tabel volume harus ada sebelum ingest.
podman exec nepal-spark spark-sql -f /workspace/sql/02_create_volume_table.sql \
  > "${LOG_DIR}/create_volume_table.log" 2>&1

# Tabel lama mungkin dibuat sebelum partisi `scale` ditambahkan. Karena
# CREATE TABLE IF NOT EXISTS tidak mengubah tabel yang sudah ada, deteksi
# ketidakcocokan skema dan buat ulang. Tanpa ini, ingest 10x menimpa 1x.
partitions="$(podman exec nepal-spark spark-sql -e \
  "SHOW CREATE TABLE iceberg.nepal.raw_events_volume;" 2>/dev/null \
  | grep -i 'PARTITIONED BY' || true)"

if printf '%s' "${partitions}" | grep -qi 'scale'; then
  printf 'tabel_volume=siap (%s)\n' "${partitions##*PARTITIONED BY }"
else
  printf 'tabel_volume=skema_lama, membuat_ulang\n'
  printf 'PERINGATAN: tabel volume lama tidak dipartisi oleh scale; dihapus dan dibuat ulang.\n'
  # PURGE ikut menghapus file Parquet; DROP biasa hanya menghapus metadata dan
  # menyisakan ~1 GB file yatim di HDFS.
  podman exec nepal-spark spark-sql -e \
    "DROP TABLE IF EXISTS iceberg.nepal.raw_events_volume PURGE;" \
    >> "${LOG_DIR}/create_volume_table.log" 2>&1
  podman exec nepal-namenode hdfs dfs -rm -r -f \
    /warehouse/nepal/raw_events_volume >/dev/null 2>&1 || true
  podman exec nepal-spark spark-sql -f /workspace/sql/02_create_volume_table.sql \
    >> "${LOG_DIR}/create_volume_table.log" 2>&1
fi

for scale in "${SCALES[@]}"; do
  if ! [[ "${scale}" =~ ^[0-9]+$ ]] || [ "${scale}" -lt 1 ]; then
    printf 'ERROR: skala tidak valid: %s\n' "${scale}" >&2
    exit 1
  fi

  csv_name="nepal_disaster_${scale}x.csv"
  csv_path="${VOLUME_DIR}/${csv_name}"
  expected_rows=$((210197 * scale))

  printf '\n== Skala %sx ==\n' "${scale}"

  printf '[1/3] generate %s\n' "${csv_name}"
  podman exec nepal-spark python3 /workspace/jobs/generate_volume.py \
    --scale "${scale}" \
    2>&1 | tee "${LOG_DIR}/generate_volume_${scale}x.log"

  printf '[2/3] upload ke HDFS\n'
  podman exec nepal-namenode hdfs dfs -mkdir -p "${HDFS_VOLUME_DIR}"
  if podman exec nepal-namenode hdfs dfs -test -e "${HDFS_VOLUME_DIR}/${csv_name}"; then
    podman exec nepal-namenode hdfs dfs -rm -f "${HDFS_VOLUME_DIR}/${csv_name}" \
      >/dev/null
  fi
  podman exec -i nepal-namenode hdfs dfs -put - \
    "${HDFS_VOLUME_DIR}/${csv_name}" < "${csv_path}"

  printf '[3/3] ingest ke Iceberg (%sx)\n' "${scale}"
  ingest_start="$(date +%s.%N)"
  podman exec nepal-spark spark-submit \
    --master 'local[8]' \
    --conf spark.driver.memory=3g \
    --conf spark.executor.memory=3g \
    --conf spark.sql.shuffle.partitions=32 \
    /workspace/jobs/ingest_volume.py \
    --scale "${scale}" \
    --source "hdfs://namenode:9000${HDFS_VOLUME_DIR}/${csv_name}" \
    2>&1 | tee "${LOG_DIR}/ingest_volume_${scale}x.log"
  ingest_end="$(date +%s.%N)"

  # Pastikan ingest benar-benar berhasil sebelum menghapus sumbernya.
  if ! grep -q "scale_rows=${expected_rows}" "${LOG_DIR}/ingest_volume_${scale}x.log"; then
    printf 'ERROR: ingest %sx tidak melaporkan scale_rows=%s. CSV tidak dihapus.\n' \
      "${scale}" "${expected_rows}" >&2
    exit 1
  fi

  ingest_seconds="$(awk -v a="$ingest_start" -v b="$ingest_end" 'BEGIN{printf "%.3f", b-a}')"
  csv_bytes="$(stat -c '%s' "${csv_path}")"
  hdfs_bytes="$(podman exec nepal-namenode hdfs dfs -du -s \
    "/warehouse/nepal/raw_events_volume/data/scale=${scale}" 2>/dev/null \
    | awk '{print $1}')"

  printf '%s\n' "$(printf \
    '{"scale":%s,"csv_bytes":%s,"hdfs_bytes":%s,"ingest_seconds":%s}' \
    "${scale}" "${csv_bytes}" "${hdfs_bytes:-0}" "${ingest_seconds}")" \
    >> "${INGEST_JSONL}"
  printf 'ingest_seconds=%s csv_bytes=%s hdfs_bytes=%s\n' \
    "${ingest_seconds}" "${csv_bytes}" "${hdfs_bytes:-0}"

  if [ "${KEEP_VOLUME_CSV}" != "1" ]; then
    rm -f "${csv_path}"
    podman exec nepal-namenode hdfs dfs -rm -f \
      "${HDFS_VOLUME_DIR}/${csv_name}" >/dev/null 2>&1 || true
    printf 'cleanup=ok (CSV %sx dihapus)\n' "${scale}"
  fi
done

printf '\n== Benchmark ==\n'
podman exec nepal-spark spark-submit \
  --master 'local[8]' \
  --conf spark.driver.memory=3g \
  --conf spark.executor.memory=3g \
  --conf spark.sql.shuffle.partitions=32 \
  /workspace/jobs/benchmark_volume.py \
  2>&1 | tee "${LOG_DIR}/benchmark_volume.log"

printf '\nSelesai. Hasil: %s\n' "${PROJECT_ROOT}/output/analytics/volume_benchmark.json"
