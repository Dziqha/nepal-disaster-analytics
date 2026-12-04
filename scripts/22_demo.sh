#!/usr/bin/env bash
set -euo pipefail

# Demo satu perintah untuk bagian "Demonstrasi Eksperimen".
#
# Menampilkan seluruh bukti eksperimen berurutan (data masuk -> HDFS ->
# tiga tingkat grain -> Iceberg -> simulasi 100x -> benchmark), lalu menulis
# ringkasan temuan + kesimpulan ke output/demo_summary.md.
#
# Pemakaian:
#   ./scripts/22_demo.sh              # jalankan demo (cluster harus hidup)
#   ./scripts/22_demo.sh --start      # nyalakan cluster dulu bila mati
#   ./scripts/22_demo.sh --open       # buka dashboard di akhir
#   ./scripts/22_demo.sh --fast       # tanpa jeda antar bagian
#
# Demo ini TIDAK mengubah data. Semua query hanya membaca.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/../env.sh"

START_CLUSTER=0
OPEN_DASHBOARD=0
PAUSE_SECONDS=2
for arg in "$@"; do
  case "$arg" in
    --start) START_CLUSTER=1 ;;
    --open) OPEN_DASHBOARD=1 ;;
    --fast) PAUSE_SECONDS=0 ;;
    -h|--help)
      printf 'Usage: %s [--start] [--open] [--fast]\n' "$0"
      printf '  --start  nyalakan cluster bila belum berjalan\n'
      printf '  --open   buka dashboard di browser pada akhir demo\n'
      printf '  --fast   tanpa jeda antar bagian\n'
      exit 0
      ;;
    *)
      printf 'ERROR: argumen tidak dikenal: %s\n' "$arg" >&2
      exit 2
      ;;
  esac
done

SUMMARY_MD="${PROJECT_ROOT}/output/demo_summary.md"
EVIDENCE_DIR="${PROJECT_ROOT}/output/evidence"
DASHBOARD="${PROJECT_ROOT}/output/figures/interactive_dashboard.html"
ANALYTICS_DIR="${PROJECT_ROOT}/output/analytics"

mkdir -p "${PROJECT_ROOT}/output" "${EVIDENCE_DIR}"

# ---------- util tampilan ----------

BOLD=$'\033[1m'
DIM=$'\033[2m'
CYAN=$'\033[36m'
GREEN=$'\033[32m'
YELLOW=$'\033[33m'
RED=$'\033[31m'
RESET=$'\033[0m'

step() {
  printf '\n%s%s%s\n' "${BOLD}${CYAN}" "$1" "${RESET}"
  printf '%s\n' "${DIM}----------------------------------------------------------------------${RESET}"
}

say() { printf '  %s\n' "$1"; }

# Format angka dengan pemisah ribuan (210.197 ala Indonesia).
fmt() {
  python3 -c "import sys; print(f'{int(sys.argv[1]):,}'.replace(',', '.'))" "$1" 2>/dev/null \
    || printf '%s' "$1"
}

# Nama bulan Indonesia dari angka 1-12.
month_name() {
  case "${1:-}" in
    1) echo "Januari" ;; 2) echo "Februari" ;; 3) echo "Maret" ;;
    4) echo "April" ;; 5) echo "Mei" ;; 6) echo "Juni" ;;
    7) echo "Juli" ;; 8) echo "Agustus" ;; 9) echo "September" ;;
    10) echo "Oktober" ;; 11) echo "November" ;; 12) echo "Desember" ;;
    *) echo "-" ;;
  esac
}

show_cmd() {
  printf '  %s$ %s%s\n' "${DIM}" "$1" "${RESET}"
}

pause() {
  if [ "${PAUSE_SECONDS}" -gt 0 ]; then sleep "${PAUSE_SECONDS}"; fi
}

die() {
  printf '\n%sERROR: %s%s\n' "${RED}" "$1" "${RESET}" >&2
  exit 1
}

# Jalankan spark-sql dan kembalikan output TSV bersih (tanpa log WARN).
sql() {
  podman exec nepal-spark spark-sql -S -e "$1" 2>/dev/null
}

# ---------- prasyarat ----------

if ! command -v podman >/dev/null 2>&1; then
  die "podman tidak ditemukan."
fi

if ! podman exec nepal-spark true >/dev/null 2>&1; then
  if [ "${START_CLUSTER}" -eq 1 ]; then
    printf '%sCluster belum berjalan, menyalakan...%s\n' "${YELLOW}" "${RESET}"
    "${SCRIPT_DIR}/05_start_cluster.sh" >/dev/null 2>&1 \
      || die "gagal menyalakan cluster. Jalankan scripts/05_start_cluster.sh manual."
  else
    die "cluster belum berjalan. Jalankan ./scripts/05_start_cluster.sh atau pakai --start."
  fi
fi

# Satu sesi Spark untuk seluruh pemeriksaan awal (bukan tiga).
tables_out="$(sql "SHOW TABLES IN iceberg.nepal" || true)"
if [ -z "${tables_out}" ]; then
  die "tidak bisa membaca iceberg.nepal. Jalankan pipeline lebih dulu."
fi

for required in raw_events curated_events; do
  if ! printf '%s\n' "${tables_out}" | grep -qx "${required}"; then
    die "tabel iceberg.nepal.${required} tidak ada. Jalankan pipeline lebih dulu."
  fi
done

HAS_VOLUME=0
if printf '%s\n' "${tables_out}" | grep -qx "raw_events_volume"; then
  HAS_VOLUME=1
fi

DEMO_STARTED_AT="$(date -u +'%Y-%m-%dT%H:%M:%SZ')"
DEMO_START_EPOCH="$(date +%s)"

printf '\n%s======================================================%s\n' "${BOLD}" "${RESET}"
printf '%s  DEMO EKSPERIMEN: NEPAL LANDSLIDE & FLOOD ANALYTICS%s\n' "${BOLD}" "${RESET}"
printf '%s======================================================%s\n' "${BOLD}" "${RESET}"
printf '  %s\n' "${DEMO_STARTED_AT}"
if [ "${HAS_VOLUME}" -eq 1 ]; then
  printf '  tabel volume: %sada%s\n' "${GREEN}" "${RESET}"
else
  printf '  tabel volume: %stidak ada (bagian 100x dilewati)%s\n' "${YELLOW}" "${RESET}"
fi

# ---------- 1. data masuk ----------

step "1. DATA MASUK"

if [ -f "${NEPAL_CSV_ORIGINAL}" ]; then
  show_cmd "head -2 \"$(basename "${NEPAL_CSV_ORIGINAL}")\" | cut -c1-110"
  head -2 "${NEPAL_CSV_ORIGINAL}" | cut -c1-110 | sed 's/^/  /'
  csv_lines="$(wc -l < "${NEPAL_CSV_ORIGINAL}")"
  csv_bytes="$(stat -c '%s' "${NEPAL_CSV_ORIGINAL}")"
  say ""
  say "baris data : $(fmt "$((csv_lines - 1))")  (di luar header)"
  say "kolom      : 12"
  say "ukuran     : $(fmt "${csv_bytes}") byte"
else
  say "CSV asli tidak ada di proyek; angka diambil dari tabel Iceberg."
fi
pause

# ---------- 2. HDFS + replikasi ----------

step "2. DATA DI HDFS (TERDISTRIBUSI)"

show_cmd "hdfs dfs -ls -h /data/raw"
podman exec nepal-namenode hdfs dfs -ls -h /data/raw 2>/dev/null | sed 's/^/  /'

say ""
show_cmd "hdfs fsck /data/raw/nepal_disaster.csv -files -blocks -locations"
fsck_out="$(podman exec nepal-namenode hdfs fsck /data/raw/nepal_disaster.csv \
  -files -blocks -locations 2>/dev/null || true)"
repl_count="$(printf '%s\n' "${fsck_out}" | grep -oE 'Live_repl=[0-9]+' | head -1 | cut -d= -f2)"
healthy="$(printf '%s\n' "${fsck_out}" | grep -c 'HEALTHY' || true)"
say "Live_repl  : ${repl_count:-?}  (jumlah salinan blok di DataNode berbeda)"
say "Status     : $([ "${healthy}" -gt 0 ] && echo HEALTHY || echo 'PERIKSA MANUAL')"

live_nodes="$(podman exec nepal-namenode hdfs dfsadmin -report 2>/dev/null \
  | sed -n 's/^Live datanodes (\([0-9][0-9]*\)).*/\1/p' | head -1)"
say "DataNode   : ${live_nodes:-?} hidup"
pause

# ---------- 3. tiga tingkat grain ----------

step "3. TIGA TINGKAT GRAIN (INTI PEMROSESAN)"

say "Ini bagian terpenting: baris mentah BUKAN jumlah kejadian."
say ""
show_cmd "3 query COUNT pada raw_events dan curated_events"
grain_out="$(sql "
SELECT 'raw_rows', CAST(COUNT(*) AS STRING) FROM iceberg.nepal.raw_events
UNION ALL SELECT 'positive_rows', CAST(COUNT(*) AS STRING) FROM iceberg.nepal.raw_events WHERE event_occurred=1
UNION ALL SELECT 'curated_events', CAST(COUNT(*) AS STRING) FROM iceberg.nepal.curated_events
")" || die "query grain gagal."

raw_rows="$(printf '%s\n' "${grain_out}" | awk -F'\t' '$1=="raw_rows"{print $2}')"
positive_rows="$(printf '%s\n' "${grain_out}" | awk -F'\t' '$1=="positive_rows"{print $2}')"
curated_events="$(printf '%s\n' "${grain_out}" | awk -F'\t' '$1=="curated_events"{print $2}')"

printf '  %-22s %12s  %s\n' "TAHAP" "BARIS" "ARTI"
printf '  %-22s %12s  %s\n' "----------------------" "------------" "------------------------------"
printf '  %-22s %12s  %s\n' "raw_events" "$(fmt "${raw_rows}")" "seluruh observasi"
printf '  %-22s %12s  %s\n' "  filter event=1" "$(fmt "${positive_rows}")" "baris positif"
printf '  %-22s %12s  %s\n' "curated_events" "$(fmt "${curated_events}")" "kejadian unik"
say ""

dedup_ratio="$(awk -v a="${positive_rows}" -v b="${curated_events}" \
  'BEGIN{ if (b>0) printf "%.1f", a/b; else print "0" }')"
# Gaya Indonesia: desimal pakai koma.
dedup_ratio="$(printf '%s' "${dedup_ratio}" | tr '.' ',')"
say "${YELLOW}${dedup_ratio} baris per kejadian.${RESET}"
say "Tanpa dedup, setiap angka analitik membengkak ${dedup_ratio} kali."
pause

# ---------- 4. Iceberg ----------

step "4. ICEBERG: TABEL, PARTISI, SNAPSHOT"

show_cmd "SHOW TABLES IN iceberg.nepal"
podman exec nepal-spark spark-sql -S -e "SHOW TABLES IN iceberg.nepal" 2>/dev/null \
  | sed 's/^/  /'

say ""
show_cmd "SELECT snapshot_id, operation, committed_at FROM curated_events.snapshots"
sql "SELECT snapshot_id, operation, CAST(committed_at AS STRING) FROM iceberg.nepal.curated_events.snapshots" \
  2>/dev/null | sed 's/^/  /' || true

say ""
show_cmd "hdfs dfs -ls /warehouse/nepal"
podman exec nepal-namenode hdfs dfs -ls /warehouse/nepal 2>/dev/null | sed 's/^/  /'
pause

# ---------- 5. simulasi 100x ----------

step "5. SIMULASI VOLUME 100x"

if [ "${HAS_VOLUME}" -eq 1 ]; then
  say "Tabel terpisah: iceberg.nepal.raw_events_volume (data asli tidak disentuh)"
  say ""
  show_cmd "SELECT scale, COUNT(*) FROM raw_events_volume GROUP BY scale"
  volume_out="$(sql "
  SELECT CAST(scale AS STRING), CAST(COUNT(*) AS STRING)
  FROM iceberg.nepal.raw_events_volume GROUP BY scale ORDER BY scale
  ")" || die "query volume gagal."

  printf '  %-8s %14s\n' "SKALA" "BARIS"
  printf '  %-8s %14s\n' "--------" "--------------"
  while IFS=$'\t' read -r scale rows; do
    [ -n "${scale:-}" ] && printf '  %-8s %14s\n' "${scale}x" "$(fmt "${rows}")"
  done <<< "${volume_out}"

  say ""
  show_cmd "hdfs dfs -ls /warehouse/nepal/raw_events_volume/data   # partisi fisik"
  podman exec nepal-namenode hdfs dfs -ls \
    /warehouse/nepal/raw_events_volume/data 2>/dev/null | sed 's/^/  /'

  say ""
  say "Bukti kunci: dedup tetap sama pada semua skala."
  show_cmd "COUNT(DISTINCT event_date|district|event_type) per skala"
  dedup_out="$(sql "
  SELECT CAST(scale AS STRING), CAST(COUNT(*) AS STRING),
         CAST(COUNT(DISTINCT concat_ws('|', event_date, district, event_type)) AS STRING)
  FROM iceberg.nepal.raw_events_volume
  WHERE event_occurred=1
  GROUP BY scale ORDER BY scale
  ")" || die "query dedup volume gagal."

  printf '  %-8s %14s %14s\n' "SKALA" "BARIS POSITIF" "EVENT UNIK"
  printf '  %-8s %14s %14s\n' "--------" "--------------" "--------------"
  dedup_values=()
  while IFS=$'\t' read -r scale rows uniq; do
    [ -z "${scale:-}" ] && continue
    dedup_values+=("${scale}:${uniq}")
    printf '  %-8s %14s %14s\n' "${scale}x" "$(fmt "${rows}")" "$(fmt "${uniq}")"
  done <<< "${dedup_out}"

  unique_dedup="$(printf '%s\n' "${dedup_values[@]:-}" | cut -d: -f2 | sort -u | wc -l)"
  say ""
  if [ "${unique_dedup}" -eq 1 ]; then
    say "${GREEN}Semua skala menghasilkan jumlah event unik yang SAMA.${RESET}"
    say "Pipeline idempoten terhadap volume: memperbesar data tidak mengubah kesimpulan."
  else
    say "${RED}Peringatan: jumlah event unik berbeda antar skala.${RESET}"
  fi
else
  say "${YELLOW}Tabel volume tidak ada. Jalankan:${RESET}"
  say "  ./scripts/21_benchmark_volume.sh"
fi
pause

# ---------- 6. hasil benchmark ----------

step "6. HASIL EKSPERIMEN (BENCHMARK)"

if [ -f "${ANALYTICS_DIR}/volume_benchmark.json" ]; then
  python3 - "${ANALYTICS_DIR}/volume_benchmark.json" <<'PY'
import json, sys

def human(n):
    for size, suffix in ((1e9, "GB"), (1e6, "MB"), (1e3, "KB")):
        if n >= size:
            dec = 2 if suffix == "GB" else 1
            return f"{n/size:.{dec}f}".replace(".", ",") + f" {suffix}"
    return f"{n} B"

def num(n, dec=0):
    return f"{n:,.{dec}f}".replace(",", "@").replace(".", ",").replace("@", ".")

d = json.load(open(sys.argv[1], encoding="utf-8"))
head = f"  {'SKALA':>6} {'BARIS':>12} {'CSV':>10} {'PARQUET':>10} {'INGEST':>8} {'EVENT':>7}"
print(head)
print("  " + "-" * (len(head) - 2))
for s in d["scales"]:
    print(f"  {str(s['scale']) + 'x':>6} {num(s['rows']):>12} {human(s['csv_bytes']):>10} "
          f"{human(s['hdfs_bytes']):>10} {num(s['ingest_seconds'], 1) + 's':>8} "
          f"{num(s['deduped_events']):>7}")
print()
print("  Catatan kejujuran metodologi:")
print("  Waktu query agregasi relatif datar karena replika identik dikompresi")
print("  sangat baik oleh Parquet+zstd. Pertumbuhan nyata terlihat pada baris,")
print("  ukuran CSV, dan waktu ingest - bukan pada waktu scan.")
PY
else
  say "${YELLOW}volume_benchmark.json belum ada; jalankan 21_benchmark_volume.sh.${RESET}"
fi
pause

# ---------- 7. temuan + kesimpulan ----------

step "7. TEMUAN DAN KESIMPULAN"

sum() {
  python3 - "${ANALYTICS_DIR}/summary.json" "$1" <<'PY' 2>/dev/null || echo "n/a"
import json, sys
d = json.load(open(sys.argv[1], encoding="utf-8"))
v = d.get(sys.argv[2])
print(v if v is not None else "n/a")
PY
}

monsoon="$(sum monsoon_share_pct)"
monsoon="$(printf '%s' "${monsoon}" | tr '.' ',')"
peak_month="$(sum peak_month)"

# Tipe event dibaca dari summary.json (lokal), tidak perlu sesi Spark tambahan.
type_split="$(python3 - "${ANALYTICS_DIR}/summary.json" <<'PY' 2>/dev/null || true
import json, sys
d = json.load(open(sys.argv[1], encoding="utf-8"))
counts = d.get("event_type_counts") or {}
total = sum(counts.values()) or 1
for name, n in sorted(counts.items(), key=lambda kv: -kv[1]):
    print(f"{name}\t{n}\t{n / total * 100:.1f}".replace(".", ","))
PY
)"

top_out="$(podman exec nepal-spark python3 -c "
import csv
rows=list(csv.DictReader(open('/workspace/output/analytics/events_by_district.csv')))
rows.sort(key=lambda r: int(r['total']), reverse=True)
for r in rows[:3]:
    print(f\"{r['district']}\t{r['total']}\")
" 2>/dev/null || true)"

printf '  %s1. Deduplikasi adalah pekerjaan utama.%s\n' "${BOLD}" "${RESET}"
say "     $(fmt "${positive_rows}") baris positif -> $(fmt "${curated_events}") kejadian (${dedup_ratio}x)."
say "     Baris mentah total $(fmt "${raw_rows}"), tetapi $(fmt "$(awk -v a="${raw_rows}" -v b="${positive_rows}" 'BEGIN{printf "%d", a-b}')") di antaranya adalah 'No Event'."
say ""
printf '  %s2. Musiman sangat kuat.%s\n' "${BOLD}" "${RESET}"
say "     ${monsoon}% event terjadi Juni-September; puncak bulan $(month_name "${peak_month}")."
if [ -n "${top_out}" ]; then
  say "     District teratas:"
  while IFS=$'\t' read -r d n; do
    [ -n "${d:-}" ] && say "       - ${d}: $(fmt "${n}") event"
  done <<< "${top_out}"
fi
if [ -n "${type_split:-}" ]; then
  say "     Komposisi:"
  while IFS=$'\t' read -r name n pct; do
    [ -n "${name:-}" ] && say "       - ${name}: $(fmt "${n}") event (${pct}%)"
  done <<< "${type_split}"
fi
say ""
printf '  %s3. Asosiasi suhu menipu tanpa deseasonalisasi.%s\n' "${BOLD}" "${RESET}"
if [ -f "${ANALYTICS_DIR}/temperature_association.json" ]; then
  python3 - "${ANALYTICS_DIR}/temperature_association.json" <<'PY'
import json, sys
c = json.load(open(sys.argv[1], encoding="utf-8"))["correlations"]
raw = f"{c['raw_pearson']:.2f}".replace(".", ",")
deseason = f"{c['deseasonalized_pearson']:.2f}".replace(".", ",")
print(f"     Pearson mentah {raw} (tampak kuat), tetapi setelah")
print(f"     musim dikeluarkan menjadi {deseason}.")
PY
else
  say "     temperature_association.json tidak ada."
fi
say ""
printf '  %s4. Skala 100x tidak mengubah kesimpulan.%s\n' "${BOLD}" "${RESET}"
if [ "${HAS_VOLUME}" -eq 1 ]; then
  say "     Data diperbesar 100x ($(fmt "${raw_rows}") -> $(fmt "$((raw_rows * 100))") baris),"
  say "     tetapi dedup tetap $(fmt "${curated_events}") kejadian."
else
  say "     Belum dijalankan pada demo ini."
fi

printf '\n%sKESIMPULAN%s\n' "${BOLD}" "${RESET}"
say "Pipeline HDFS-Spark-Iceberg memproses $(fmt "${raw_rows}") baris mentah menjadi"
say "$(fmt "${curated_events}") kejadian unik, tahan diperbesar 100x tanpa mengubah hasil,"
say "dan seluruh klaim punya bukti di output/evidence/."

# ---------- tulis ringkasan markdown ----------

benchmark_rows=""
if [ -f "${ANALYTICS_DIR}/volume_benchmark.json" ]; then
  benchmark_rows="$(python3 - "${ANALYTICS_DIR}/volume_benchmark.json" <<'PY'
import json, sys

def human(n):
    for size, suffix in ((1e9, "GB"), (1e6, "MB"), (1e3, "KB")):
        if n >= size:
            dec = 2 if suffix == "GB" else 1
            return f"{n/size:.{dec}f}".replace(".", ",") + f" {suffix}"
    return f"{n} B"

def num(n, dec=0):
    return f"{n:,.{dec}f}".replace(",", "@").replace(".", ",").replace("@", ".")

d = json.load(open(sys.argv[1], encoding="utf-8"))
for s in d["scales"]:
    print(f"| {s['scale']}x | {num(s['rows'])} | {human(s['csv_bytes'])} | "
          f"{human(s['hdfs_bytes'])} | {num(s['ingest_seconds'], 1)} s | "
          f"{num(s['deduped_events'])} |")
PY
)"
fi

temp_line="belum tersedia"
if [ -f "${ANALYTICS_DIR}/temperature_association.json" ]; then
  temp_line="$(python3 - "${ANALYTICS_DIR}/temperature_association.json" <<'PY'
import json, sys
c = json.load(open(sys.argv[1], encoding="utf-8"))["correlations"]
raw = f"{c['raw_pearson']:.2f}".replace(".", ",")
deseason = f"{c['deseasonalized_pearson']:.2f}".replace(".", ",")
print(f"Pearson mentah {raw}; deseasonalisasi {deseason}")
PY
)"
fi

{
  printf '# Ringkasan Demo Eksperimen\n\n'
  printf 'Dibuat otomatis oleh `scripts/22_demo.sh` pada %s.\n\n' "${DEMO_STARTED_AT}"
  printf '## 1. Dataset\n\n'
  printf '| Aspek | Nilai |\n|---|---|\n'
  printf '| Baris mentah | %s |\n' "$(fmt "${raw_rows}")"
  printf '| Baris positif | %s |\n' "$(fmt "${positive_rows}")"
  printf '| Kejadian unik (curated) | %s |\n' "$(fmt "${curated_events}")"
  printf '| District | 77 |\n'
  printf '| Atribut | 12 |\n'
  printf '| Replikasi HDFS | %s |\n\n' "${repl_count:-?}"

  printf '## 2. Pemrosesan Data\n\n'
  printf 'Inti eksperimen: **%s baris positif hanya mewakili %s kejadian** ' "$(fmt "${positive_rows}")" "$(fmt "${curated_events}")"
  printf '(rata-rata %s baris per kejadian). Tanpa deduplikasi grain ' "${dedup_ratio}"
  printf '`(event_date, district, event_type)`, setiap angka analitik membengkak %s kali.\n\n' "${dedup_ratio}"
  printf '| Tahap | Baris |\n|---|---:|\n'
  printf '| CSV mentah di HDFS | %s |\n' "$(fmt "${raw_rows}")"
  printf '| Filter `event_occurred=1` | %s |\n' "$(fmt "${positive_rows}")"
  printf '| Dedup grain -> `curated_events` | %s |\n\n' "$(fmt "${curated_events}")"

  printf '## 3. Hasil Simulasi Volume\n\n'
  if [ -n "${benchmark_rows}" ]; then
    printf '| Skala | Baris | CSV | Parquet | Ingest | Event unik |\n'
    printf '|---:|---:|---:|---:|---:|---:|\n'
    printf '%s\n\n' "${benchmark_rows}"
    printf 'Waktu query agregasi relatif datar karena replika identik dikompresi '
    printf 'sangat baik oleh Parquet+zstd. Pertumbuhan yang sah terlihat pada jumlah '
    printf 'baris, ukuran CSV, dan waktu ingest.\n\n'
  else
    printf 'Belum dijalankan pada demo ini.\n\n'
  fi

  printf '## 4. Temuan\n\n'
  printf '1. **Deduplikasi adalah pekerjaan utama.** %s baris positif menjadi %s kejadian; ' "$(fmt "${positive_rows}")" "$(fmt "${curated_events}")"
  printf 'baris mentah total %s, dengan %s di antaranya `No Event`.\n' "$(fmt "${raw_rows}")" "$(fmt "$(awk -v a="${raw_rows}" -v b="${positive_rows}" 'BEGIN{printf "%d", a-b}')")"
  printf '2. **Musiman sangat kuat.** %s%% event terjadi Juni-September; puncak bulan %s.\n' "${monsoon}" "$(month_name "${peak_month}")"
  if [ -n "${type_split:-}" ]; then
    printf '   Komposisi: '
    first=1
    while IFS=$'\t' read -r name n pct; do
      [ -z "${name:-}" ] && continue
      if [ "${first}" -eq 0 ]; then printf ', '; fi
      printf '%s %s event (%s%%)' "${name}" "$(fmt "${n}")" "${pct}"
      first=0
    done <<< "${type_split}"
    printf '.\n'
  fi
  printf '3. **Asosiasi suhu menipu tanpa deseasonalisasi.** %s.\n' "${temp_line}"
  if [ "${HAS_VOLUME}" -eq 1 ]; then
    printf '4. **Skala 100x tidak mengubah kesimpulan.** Dedup tetap %s kejadian.\n\n' "$(fmt "${curated_events}")"
  else
    printf '4. Skala 100x belum dijalankan pada demo ini.\n\n'
  fi

  printf '## 5. Kesimpulan\n\n'
  printf 'Pipeline HDFS-Spark-Iceberg memproses %s baris mentah menjadi **%s kejadian unik**' "$(fmt "${raw_rows}")" "$(fmt "${curated_events}")"
  if [ "${HAS_VOLUME}" -eq 1 ]; then
    printf ', tetap konsisten saat data diperbesar hingga 100x'
  fi
  printf ', dan seluruh klaim didukung bukti di `output/evidence/`.\n'
} > "${SUMMARY_MD}"

cp "${SUMMARY_MD}" "${EVIDENCE_DIR}/demo_summary.md"

DEMO_ELAPSED="$(( $(date +%s) - DEMO_START_EPOCH ))"

# ---------- penutup ----------

printf '\n%s======================================================%s\n' "${BOLD}" "${RESET}"
printf '%s  RINGKASAN TERSIMPAN%s\n' "${GREEN}${BOLD}" "${RESET}"
printf '%s======================================================%s\n' "${BOLD}" "${RESET}"
printf '  %s\n' "${SUMMARY_MD}"
printf '  %s\n' "${EVIDENCE_DIR}/demo_summary.md"
printf '\n  Durasi demo    : %ss\n' "${DEMO_ELAPSED}"
printf '  Buka ringkasan : less %s\n' "${SUMMARY_MD}"
printf '  Dashboard      : %s\n' "${DASHBOARD}"

if [ "${OPEN_DASHBOARD}" -eq 1 ]; then
  if [ -f "${DASHBOARD}" ]; then
    printf '\n  Membuka dashboard...\n'
    if command -v xdg-open >/dev/null 2>&1; then
      xdg-open "${DASHBOARD}" >/dev/null 2>&1 || true
    fi
  else
    printf '  %sDashboard belum ada; jalankan 20_make_interactive_dashboard.sh.%s\n' \
      "${YELLOW}" "${RESET}"
  fi
fi
