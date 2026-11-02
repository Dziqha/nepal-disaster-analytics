#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/../env.sh"

if ! command -v podman-compose >/dev/null 2>&1; then
  printf 'ERROR: podman-compose belum terpasang.\n' >&2
  exit 1
fi

cd "$PROJECT_ROOT"
podman-compose -f "$COMPOSE_FILE" stop

printf 'Cluster dihentikan. Volume HDFS tetap tersimpan di %s.\n' "$NEPAL_RUNTIME_ROOT/cluster"
