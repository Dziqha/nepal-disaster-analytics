#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/../env.sh"

EVIDENCE_DIR="${PROJECT_ROOT}/output/evidence"
mkdir -p "${EVIDENCE_DIR}"

{
  date -u
  printf '\n'
  podman ps --format 'table {{.Names}}\t{{.Status}}\t{{.Ports}}'
  printf '\n'
  podman images --format 'table {{.Repository}}:{{.Tag}}\t{{.Size}}'
  printf '\n'
  df -h "${PROJECT_ROOT}" "${NEPAL_RUNTIME_ROOT}"
} > "${EVIDENCE_DIR}/environment.txt"

podman exec nepal-namenode hdfs dfsadmin -report \
  > "${EVIDENCE_DIR}/hdfs_report.txt"
podman exec nepal-namenode hdfs fsck /data/raw/nepal_disaster.csv -files -blocks -locations \
  > "${EVIDENCE_DIR}/hdfs_fsck_raw.txt"
podman exec nepal-namenode hdfs fsck /warehouse/nepal -files -blocks -locations \
  > "${EVIDENCE_DIR}/hdfs_fsck_warehouse.txt"
podman exec nepal-namenode hdfs dfs -ls -R /warehouse/nepal \
  > "${EVIDENCE_DIR}/hdfs_warehouse_tree.txt"
podman exec nepal-namenode hdfs dfs -du -h /data/raw /warehouse/nepal \
  > "${EVIDENCE_DIR}/hdfs_sizes.txt"
podman exec nepal-namenode hdfs dfs -checksum /data/raw/nepal_disaster.csv \
  > "${EVIDENCE_DIR}/hdfs_checksum.txt"
sha256sum "${NEPAL_CSV_RAW}" > "${EVIDENCE_DIR}/local_checksum.txt"

if [ -f "$NEPAL_DISTRICTS_GEOJSON" ] && [ -f "$NEPAL_PROVINCES_GEOJSON" ]; then
  sha256sum "$NEPAL_DISTRICTS_GEOJSON" "$NEPAL_PROVINCES_GEOJSON" \
    > "${EVIDENCE_DIR}/boundary_checksum.txt"
  stat -c '%n %s bytes' "$NEPAL_DISTRICTS_GEOJSON" "$NEPAL_PROVINCES_GEOJSON" \
    > "${EVIDENCE_DIR}/boundary_metadata.txt"
  if [ -f "${PROJECT_ROOT}/data/external/README.md" ]; then
    cp "${PROJECT_ROOT}/data/external/README.md" "${EVIDENCE_DIR}/boundary_source.md"
  fi
fi

if [ -f "${PROJECT_ROOT}/output/analytics/district_map_validation.json" ]; then
  cp "${PROJECT_ROOT}/output/analytics/district_map_validation.json" \
    "${EVIDENCE_DIR}/district_map_validation.json"
fi

if [ -f "${PROJECT_ROOT}/output/analytics/advanced_figures_validation.json" ]; then
  cp "${PROJECT_ROOT}/output/analytics/advanced_figures_validation.json" \
    "${EVIDENCE_DIR}/advanced_figures_validation.json"
fi

for artifact in \
  forecast_metrics.json \
  forecast_validation.json \
  temperature_association.json \
  dashboard_validation.json; do
  if [ -f "${PROJECT_ROOT}/output/analytics/${artifact}" ]; then
    cp "${PROJECT_ROOT}/output/analytics/${artifact}" "${EVIDENCE_DIR}/${artifact}"
  fi
done

for logfile in run_forecast.log make_interactive_dashboard.log; do
  if [ -f "${PROJECT_ROOT}/output/logs/${logfile}" ]; then
    cp "${PROJECT_ROOT}/output/logs/${logfile}" "${EVIDENCE_DIR}/${logfile}"
  fi
done

if [ -f "${PROJECT_ROOT}/output/logs/make_advanced_figures.log" ]; then
  cp "${PROJECT_ROOT}/output/logs/make_advanced_figures.log" \
    "${EVIDENCE_DIR}/make_advanced_figures.log"
fi

if [ -f "${PROJECT_ROOT}/output/figures/district_event_map.png" ] && \
   [ -f "${PROJECT_ROOT}/output/figures/district_event_map_by_type.png" ]; then
  stat -c '%n %s bytes' \
    "${PROJECT_ROOT}/output/figures/district_event_map.png" \
    "${PROJECT_ROOT}/output/figures/district_event_map_by_type.png" \
    > "${EVIDENCE_DIR}/map_outputs.txt"
fi

if [ -f "${PROJECT_ROOT}/output/figures/data_quality_dashboard.png" ]; then
  stat -c '%n %s bytes' \
    "${PROJECT_ROOT}/output/figures/year_month_heatmap.png" \
    "${PROJECT_ROOT}/output/figures/district_year_heatmap.png" \
    "${PROJECT_ROOT}/output/figures/district_pareto.png" \
    "${PROJECT_ROOT}/output/figures/landslide_flood_scatter.png" \
    "${PROJECT_ROOT}/output/figures/district_event_map_by_year.png" \
    "${PROJECT_ROOT}/output/figures/province_event_map.png" \
    "${PROJECT_ROOT}/output/figures/district_dominant_type_map.png" \
    "${PROJECT_ROOT}/output/figures/district_landslide_share_map.png" \
    "${PROJECT_ROOT}/output/figures/active_districts_by_year.png" \
    "${PROJECT_ROOT}/output/figures/district_monsoon_share.png" \
    "${PROJECT_ROOT}/output/figures/temperature_vs_events.png" \
    "${PROJECT_ROOT}/output/figures/forecast_monthly.png" \
    "${PROJECT_ROOT}/output/figures/data_quality_dashboard.png" \
    > "${EVIDENCE_DIR}/advanced_figure_outputs.txt"
fi

if [ -f "${PROJECT_ROOT}/output/figures/interactive_dashboard.html" ]; then
  stat -c '%n %s bytes' \
    "${PROJECT_ROOT}/output/figures/interactive_dashboard.html" \
    > "${EVIDENCE_DIR}/dashboard_output.txt"
fi

podman exec nepal-spark spark-sql -e \
  "SHOW TABLES IN iceberg.nepal; DESCRIBE TABLE iceberg.nepal.raw_events; DESCRIBE TABLE iceberg.nepal.curated_events;" \
  > "${EVIDENCE_DIR}/iceberg_tables.txt" 2>&1

podman exec nepal-spark spark-sql -e \
  "SELECT 'raw_events' AS table_name, COUNT(*) AS row_count FROM iceberg.nepal.raw_events UNION ALL SELECT 'curated_events' AS table_name, COUNT(*) AS row_count FROM iceberg.nepal.curated_events;" \
  > "${EVIDENCE_DIR}/iceberg_counts.txt" 2>&1

podman exec nepal-spark spark-sql -e \
  "SELECT 'raw_events' AS table_name, snapshot_id, committed_at, operation FROM iceberg.nepal.raw_events.snapshots UNION ALL SELECT 'curated_events' AS table_name, snapshot_id, committed_at, operation FROM iceberg.nepal.curated_events.snapshots ORDER BY table_name, committed_at;" \
  > "${EVIDENCE_DIR}/iceberg_snapshots.txt" 2>&1

cp "${PROJECT_ROOT}/output/logs/pytest.log" "${EVIDENCE_DIR}/pytest.log"
cp "${PROJECT_ROOT}/output/analytics/summary.json" "${EVIDENCE_DIR}/summary.json"

# Artefak simulasi volume hanya disalin jika memang pernah dijalankan.
if [ -f "${PROJECT_ROOT}/output/analytics/volume_benchmark.json" ]; then
  cp "${PROJECT_ROOT}/output/analytics/volume_benchmark.json" \
    "${EVIDENCE_DIR}/volume_benchmark.json"
fi

if [ -f "${PROJECT_ROOT}/output/analytics/volume_generation.json" ]; then
  cp "${PROJECT_ROOT}/output/analytics/volume_generation.json" \
    "${EVIDENCE_DIR}/volume_generation.json"
fi

for logfile in \
  benchmark_volume.log \
  generate_volume_1x.log \
  generate_volume_10x.log \
  generate_volume_100x.log \
  ingest_volume_1x.log \
  ingest_volume_10x.log \
  ingest_volume_100x.log \
  create_volume_table.log; do
  if [ -f "${PROJECT_ROOT}/output/logs/${logfile}" ]; then
    cp "${PROJECT_ROOT}/output/logs/${logfile}" "${EVIDENCE_DIR}/${logfile}"
  fi
done

if podman exec nepal-spark spark-sql -e \
  "SELECT 'raw_events' AS table_name, COUNT(*) AS row_count FROM iceberg.nepal.raw_events UNION ALL SELECT 'curated_events', COUNT(*) FROM iceberg.nepal.curated_events UNION ALL SELECT 'raw_events_volume', COUNT(*) FROM iceberg.nepal.raw_events_volume;" \
  > "${EVIDENCE_DIR}/iceberg_counts_with_volume.txt" 2>/dev/null; then
  printf 'volume_table_included=yes\n'
else
  printf 'volume_table_included=no\n'
fi

if [ -f "${PROJECT_ROOT}/output/demo_summary.md" ]; then
  cp "${PROJECT_ROOT}/output/demo_summary.md" "${EVIDENCE_DIR}/demo_summary.md"
fi

printf 'evidence_written=%s\n' "${EVIDENCE_DIR}"
