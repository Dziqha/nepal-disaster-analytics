#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/../env.sh"

if [ ! -f "$NEPAL_CSV_ORIGINAL" ]; then
  printf 'ERROR: file asli tidak ditemukan: %s\n' "$NEPAL_CSV_ORIGINAL" >&2
  exit 1
fi

original_sha="$(sha256sum "$NEPAL_CSV_ORIGINAL" | awk '{print $1}')"
if [ "$original_sha" != "$NEPAL_CSV_SHA256" ]; then
  printf 'ERROR: checksum file asli tidak sesuai.\n' >&2
  printf 'expected=%s\nactual=%s\n' "$NEPAL_CSV_SHA256" "$original_sha" >&2
  exit 1
fi

mkdir -p "$(dirname "$NEPAL_CSV_RAW")"

if [ ! -f "$NEPAL_CSV_RAW" ]; then
  cp -p "$NEPAL_CSV_ORIGINAL" "$NEPAL_CSV_RAW"
fi

copy_sha="$(sha256sum "$NEPAL_CSV_RAW" | awk '{print $1}')"
if [ "$copy_sha" != "$NEPAL_CSV_SHA256" ]; then
  printf 'ERROR: checksum salinan tidak sesuai; tidak menimpa file.\n' >&2
  printf 'expected=%s\nactual=%s\n' "$NEPAL_CSV_SHA256" "$copy_sha" >&2
  exit 1
fi

printf 'source=%s\n' "$NEPAL_CSV_ORIGINAL"
printf 'copy=%s\n' "$NEPAL_CSV_RAW"
printf 'sha256=%s\n' "$copy_sha"
stat -c '%n %s bytes' "$NEPAL_CSV_ORIGINAL" "$NEPAL_CSV_RAW"
