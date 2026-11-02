#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/../env.sh"

printf '== Sistem ==\n'
uname -srm
grep -E '^(PRETTY_NAME|ID)=' /etc/os-release || true
printf 'CPU: %s thread\n' "$(nproc)"
free -h

printf '\n== Penyimpanan ==\n'
df -h "$PROJECT_ROOT" "$NEPAL_RUNTIME_ROOT"
printf 'project_fstype=%s\n' "$(findmnt -no FSTYPE --target "$PROJECT_ROOT")"
printf 'runtime_fstype=%s\n' "$(findmnt -no FSTYPE --target "$NEPAL_RUNTIME_ROOT")"

printf '\n== Tools ==\n'
for c in java python3 uv podman podman-compose; do
  if command -v "$c" >/dev/null 2>&1; then
    printf '%-16s %s\n' "$c" "$(command -v "$c")"
  else
    printf '%-16s %s\n' "$c" "<tidak ada>"
  fi
done
if command -v java >/dev/null 2>&1; then java -version 2>&1 | head -n 2; fi
if command -v python3 >/dev/null 2>&1; then python3 --version; fi
if command -v podman >/dev/null 2>&1; then podman --version; fi
if command -v podman-compose >/dev/null 2>&1; then podman-compose --version; fi

printf '\n== Dataset ==\n'
if [ -f "$NEPAL_CSV_ORIGINAL" ]; then
  actual="$(sha256sum "$NEPAL_CSV_ORIGINAL" | awk '{print $1}')"
  printf 'original_sha256=%s\n' "$actual"
  if [ "$actual" = "$NEPAL_CSV_SHA256" ]; then
    printf 'checksum=OK\n'
  else
    printf 'checksum=MISMATCH\n'
    exit 1
  fi
else
  printf 'original_csv=<tidak ada>\n'
  exit 1
fi

if [ -f "$NEPAL_CSV_RAW" ]; then
  raw="$(sha256sum "$NEPAL_CSV_RAW" | awk '{print $1}')"
  printf 'copy_sha256=%s\n' "$raw"
  if [ "$raw" = "$NEPAL_CSV_SHA256" ]; then
    printf 'copy_checksum=OK\n'
  else
    printf 'copy_checksum=MISMATCH\n'
    exit 1
  fi
else
  printf 'copy_csv=<belum ada>\n'
fi

printf '\n== Port ==\n'
for port in 9000 9870 9864 9865 4040; do
  if ss -ltnH 2>/dev/null | awk '{print $4}' | grep -qE "[:.]${port}$"; then
    printf 'port_%s=IN_USE\n' "$port"
  else
    printf 'port_%s=FREE\n' "$port"
  fi
done

printf '\nTahap 3 diperlukan untuk memasang Podman dan podman-compose jika belum ada.\n'
