#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/../env.sh"

if ! command -v podman-compose >/dev/null 2>&1; then
  printf 'ERROR: podman-compose belum terpasang. Jalankan Tahap 3.\n' >&2
  exit 1
fi

if [ ! -f "${NEPAL_RUNTIME_ROOT}/cluster/namenode/current/VERSION" ]; then
  printf 'ERROR: NameNode belum diformat. Jalankan scripts/04_format_hdfs.sh.\n' >&2
  exit 1
fi

cd "$PROJECT_ROOT"
podman-compose -f "$COMPOSE_FILE" up -d

live=""
report=""
for _ in $(seq 1 30); do
  report="$(podman exec nepal-namenode hdfs dfsadmin -report 2>/dev/null || true)"
  live="$(printf '%s\n' "$report" | sed -n 's/^Live datanodes (\([0-9][0-9]*\)).*/\1/p' | head -n 1)"
  if [ -n "${live:-}" ] && [ "$live" -ge 2 ]; then
    break
  fi
  sleep 2
done

if [ -z "${live:-}" ] || [ "$live" -lt 2 ]; then
  printf 'ERROR: DataNode hidup kurang dari 2.\n' >&2
  printf '%s\n' "$report" >&2
  exit 1
fi

safemode=""
for _ in $(seq 1 60); do
  safemode="$(podman exec nepal-namenode hdfs dfsadmin -safemode get 2>/dev/null || true)"
  if printf '%s\n' "$safemode" | grep -q 'Safe mode is OFF'; then
    break
  fi
  sleep 2
done

if ! printf '%s\n' "$safemode" | grep -q 'Safe mode is OFF'; then
  printf 'ERROR: NameNode masih dalam safe mode.\n' >&2
  printf '%s\n' "$safemode" >&2
  exit 1
fi

podman exec nepal-namenode hdfs dfs -mkdir -p /data/raw /warehouse /user/root
podman exec nepal-namenode hdfs dfs -chmod -R 775 /data/raw /warehouse

report="$(podman exec nepal-namenode hdfs dfsadmin -report 2>/dev/null || true)"
live="$(printf '%s\n' "$report" | sed -n 's/^Live datanodes (\([0-9][0-9]*\)).*/\1/p' | head -n 1)"

printf 'live_datanodes=%s\n' "$live"
printf 'safemode=OFF\n'
printf '%s\n' "$report"
printf 'Jalankan scripts/07_status.sh untuk pemeriksaan lanjutan.\n'
