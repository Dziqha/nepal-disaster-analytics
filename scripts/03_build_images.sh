#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/../env.sh"

if ! command -v podman >/dev/null 2>&1; then
  printf 'ERROR: podman belum terpasang. Jalankan Tahap 3.\n' >&2
  exit 1
fi

if ! command -v podman-compose >/dev/null 2>&1; then
  printf 'ERROR: podman-compose belum terpasang. Jalankan Tahap 3.\n' >&2
  exit 1
fi

if [ ! -f "$COMPOSE_FILE" ]; then
  printf 'ERROR: compose file tidak ditemukan: %s\n' "$COMPOSE_FILE" >&2
  exit 1
fi

cd "$PROJECT_ROOT"

podman-compose -f "$COMPOSE_FILE" build namenode
podman-compose -f "$COMPOSE_FILE" build spark

podman images --format '{{.Repository}}:{{.Tag}}' | grep -E 'nepal-(hadoop|spark)' || true
