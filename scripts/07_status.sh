#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/../env.sh"

printf '== Container ==\n'
podman ps --format 'table {{.Names}}\t{{.Image}}\t{{.Status}}\t{{.Ports}}'

printf '\n== HDFS DataNode ==\n'
podman exec nepal-namenode hdfs dfsadmin -report 2>/dev/null || {
  printf 'NameNode belum berjalan atau belum siap.\n'
  exit 1
}

printf '\n== HDFS Root ==\n'
podman exec nepal-namenode hdfs dfs -ls / 2>/dev/null || true
