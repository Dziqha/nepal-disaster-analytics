#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/../env.sh"

BOUNDARY_DIR="$(dirname "$NEPAL_DISTRICTS_GEOJSON")"
mkdir -p "$BOUNDARY_DIR"

if ! command -v curl >/dev/null 2>&1; then
  printf 'ERROR: curl tidak ditemukan.\n' >&2
  exit 1
fi

check_file() {
  local label="$1"
  local path="$2"
  local expected_sha="$3"
  local expected_bytes="$4"
  local sha
  local bytes

  sha="$(sha256sum "$path" | awk '{print $1}')"
  bytes="$(stat -c '%s' "$path")"

  if [ "$sha" != "$expected_sha" ] || [ "$bytes" != "$expected_bytes" ]; then
    printf 'ERROR: %s tidak sesuai ekspektasi.\n' "$label" >&2
    printf 'path=%s\n' "$path" >&2
    printf 'expected_sha256=%s\nactual_sha256=%s\n' "$expected_sha" "$sha" >&2
    printf 'expected_bytes=%s\nactual_bytes=%s\n' "$expected_bytes" "$bytes" >&2
    return 1
  fi
}

ensure_geojson() {
  local label="$1"
  local url="$2"
  local path="$3"
  local expected_sha="$4"
  local expected_bytes="$5"
  local tmp_file

  if [ -f "$path" ]; then
    if check_file "$label" "$path" "$expected_sha" "$expected_bytes"; then
      printf '%s sudah tersedia dan valid: %s\n' "$label" "$path"
      printf '%s_sha256=%s\n' "$label" "$expected_sha"
      return 0
    fi
    printf 'Hapus atau pindahkan file tersebut untuk mengunduh ulang.\n' >&2
    return 1
  fi

  tmp_file="$(mktemp "${BOUNDARY_DIR}/.${label}.XXXXXX.tmp")"
  if ! curl -fsSL --retry 3 --retry-delay 2 --connect-timeout 30 "$url" -o "$tmp_file"; then
    rm -f "$tmp_file"
    return 1
  fi

  if ! check_file "$label" "$tmp_file" "$expected_sha" "$expected_bytes"; then
    rm -f "$tmp_file"
    return 1
  fi

  chmod 644 "$tmp_file"
  mv "$tmp_file" "$path"

  printf '%s diunduh: %s\n' "$label" "$path"
  printf '%s_source=%s\n' "$label" "$url"
  printf '%s_sha256=%s\n' "$label" "$expected_sha"
  printf '%s_bytes=%s\n' "$label" "$expected_bytes"
}

ensure_geojson \
  "district" \
  "$NEPAL_DISTRICTS_URL" \
  "$NEPAL_DISTRICTS_GEOJSON" \
  "$NEPAL_DISTRICTS_SHA256" \
  "$NEPAL_DISTRICTS_BYTES"

ensure_geojson \
  "province" \
  "$NEPAL_PROVINCES_URL" \
  "$NEPAL_PROVINCES_GEOJSON" \
  "$NEPAL_PROVINCES_SHA256" \
  "$NEPAL_PROVINCES_BYTES"

printf 'license=%s\n' "$NEPAL_DISTRICTS_LICENSE"
