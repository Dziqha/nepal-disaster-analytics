"""Benchmark skalabilitas: bandingkan skala 1x / 10x / 100x.

Untuk setiap skala yang ada di raw_events_volume, job ini mengukur:
  - waktu query agregasi bulanan dan per district,
  - waktu dedup grain (event_date, district, event_type),
  - jumlah event unik hasil dedup.

Bukti inti: dedup harus tetap menghasilkan 2.365 event pada semua skala.
Kalau berbeda, simulasi volume tidak valid dan job akan gagal.
"""

import json
import sys
import time
from pathlib import Path

from pyspark.sql import SparkSession

VOLUME_TABLE = "iceberg.nepal.raw_events_volume"
ANALYTICS_DIR = Path("/workspace/output/analytics")
OUTPUT_JSON = ANALYTICS_DIR / "volume_benchmark.json"
INGEST_JSONL = ANALYTICS_DIR / ".volume_ingest_times.jsonl"
EXPECTED_EVENTS = 2365
BASE_ROWS = 210197
BASE_POSITIVE_ROWS = 40716


def load_ingest_metrics():
    """Baca waktu ingest + ukuran yang dicatat 21_benchmark_volume.sh.

    Query agregasi pada replika identik nyaris datar karena kompresi dan
    caching, jadi waktu ingest dan ukuran data adalah bukti pertumbuhan yang
    lebih jujur.
    """
    if not INGEST_JSONL.exists():
        return {}
    metrics = {}
    for line in INGEST_JSONL.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        record = json.loads(line)
        metrics[int(record["scale"])] = record
    return metrics


def timed(label, func, repeat=1):
    """Ukur func beberapa kali dan ambil waktu tercepat.

    Cache dan JIT membuat pengukuran tunggal mudah meleset; waktu terbaik
    dari beberapa pengulangan lebih stabil untuk membandingkan skala.
    """
    best = None
    value = None
    for _ in range(repeat):
        start = time.perf_counter()
        value = func()
        elapsed = time.perf_counter() - start
        if best is None or elapsed < best:
            best = elapsed
    print(f"  {label}={best:.2f}s (best of {repeat})")
    return value, best


def main():
    spark = SparkSession.builder.appName("nepal-benchmark-volume").getOrCreate()
    spark.sparkContext.setLogLevel("WARN")

    if not spark.catalog.tableExists(VOLUME_TABLE):
        raise RuntimeError(
            f"{VOLUME_TABLE} belum ada. Jalankan ingest_volume.py lebih dulu."
        )

    scales = [
        row["scale"]
        for row in spark.sql(
            f"SELECT DISTINCT scale FROM {VOLUME_TABLE} ORDER BY scale"
        ).collect()
    ]
    if not scales:
        raise RuntimeError(f"{VOLUME_TABLE} kosong.")

    # Warmup: query pertama membayar biaya start JVM/JIT dan pembukaan file
    # Parquet, sehingga tanpa warmup skala yang diukur pertama selalu tampak
    # paling lambat (10x bisa terlihat lebih cepat dari 1x). Warmup tidak
    # dihitung agar perbandingan antar skala adil.
    print("warmup")
    spark.sql(f"SELECT SUM(event_occurred) FROM {VOLUME_TABLE}").first()
    print("warmup=selesai")

    ingest_metrics = load_ingest_metrics()

    results = []
    for scale in scales:
        print(f"scale={scale}")
        view = f"volume_scale_{scale}"
        spark.sql(
            f"""
            CREATE OR REPLACE TEMPORARY VIEW {view} AS
            SELECT * FROM {VOLUME_TABLE} WHERE scale = {scale}
            """
        )

        # COUNT(*) dijawab dari metadata Iceberg (LocalTableScan) sehingga tidak
        # menyentuh 21 juta baris dan waktunya menyesatkan. Paksa baca kolom
        # nilai (event_occurred) agar waktu mengukur scan sebenarnya.
        scan, t_scan = timed(
            "scan_rows",
            lambda: spark.sql(
                f"SELECT COUNT(*) AS n, SUM(event_occurred) AS positives FROM {view}"
            ).first(),
            repeat=3,
        )
        rows = int(scan["n"])
        positives = int(scan["positives"])

        # Replika harus utuh: total baris positif = 40.716 x skala.
        expected_positives = BASE_POSITIVE_ROWS * int(scale)
        if positives != expected_positives:
            raise RuntimeError(
                f"scale {scale}: SUM(event_occurred)={positives}, "
                f"seharusnya {expected_positives}. Replika tidak utuh."
            )

        monthly, t_monthly = timed(
            "query_monthly",
            lambda: spark.sql(
                f"""
                SELECT event_date, district, event_type, COUNT(*) AS n
                FROM {view}
                WHERE event_occurred = 1
                GROUP BY event_date, district, event_type
                """
            ).count(),
        )

        district, t_district = timed(
            "query_district",
            lambda: spark.sql(
                f"""
                SELECT district, COUNT(*) AS n
                FROM {view}
                WHERE event_occurred = 1
                GROUP BY district
                """
            ).count(),
        )

        dedup, t_dedup = timed(
            "dedup_events",
            lambda: spark.sql(
                f"""
                SELECT COUNT(*) AS events FROM (
                  SELECT event_date, district, event_type
                  FROM {view}
                  WHERE event_occurred = 1
                  GROUP BY event_date, district, event_type
                )
                """
            ).first()["events"],
        )

        if dedup != EXPECTED_EVENTS:
            raise RuntimeError(
                f"scale {scale}: dedup menghasilkan {dedup} event, "
                f"seharusnya {EXPECTED_EVENTS}. Simulasi volume tidak valid."
            )

        entry = {
            "scale": int(scale),
            "rows": int(rows),
            "positive_rows": int(positives),
            "distinct_positive_keys": int(monthly),
            "districts": int(district),
            "deduped_events": int(dedup),
            "seconds": {
                "scan_rows": round(t_scan, 3),
                "query_monthly": round(t_monthly, 3),
                "query_district": round(t_district, 3),
                "dedup_events": round(t_dedup, 3),
            },
            "throughput_rows_per_sec": (
                round(rows / t_scan, 1) if t_scan > 0 else None
            ),
        }

        ingest = ingest_metrics.get(int(scale))
        if ingest:
            entry["ingest_seconds"] = ingest["ingest_seconds"]
            entry["csv_bytes"] = ingest["csv_bytes"]
            entry["hdfs_bytes"] = ingest["hdfs_bytes"]
            entry["hdfs_bytes_per_row"] = (
                round(ingest["hdfs_bytes"] / rows, 2) if rows else None
            )
        results.append(entry)
        print(
            f"  rows={entry['rows']:,} dedup={entry['deduped_events']} "
            f"total={sum(entry['seconds'].values()):.2f}s"
        )

    # Baseline selalu data asli 1x, bukan skala pertama yang kebetulan ada.
    # Tanpa ini, jika tabel hanya berisi 100x, rasio akan tampil 1.0 dan
    # menyesatkan (seolah tidak ada pembesaran).
    baseline_rows = BASE_ROWS
    baseline_entry = next((e for e in results if e["scale"] == 1), None)
    baseline_time = (
        sum(baseline_entry["seconds"].values()) if baseline_entry else None
    )
    baseline_ingest = (
        baseline_entry.get("ingest_seconds") if baseline_entry else None
    )
    baseline_csv = baseline_entry.get("csv_bytes") if baseline_entry else None

    for entry in results:
        entry["rows_vs_original"] = round(entry["rows"] / baseline_rows, 2)
        entry["time_vs_1x"] = (
            round(sum(entry["seconds"].values()) / baseline_time, 2)
            if baseline_time
            else None
        )
        if baseline_ingest and entry.get("ingest_seconds"):
            entry["ingest_vs_1x"] = round(
                entry["ingest_seconds"] / baseline_ingest, 2
            )
        if baseline_csv and entry.get("csv_bytes"):
            entry["csv_bytes_vs_1x"] = round(entry["csv_bytes"] / baseline_csv, 2)

    payload = {
        "table": VOLUME_TABLE,
        "expected_events_after_dedup": EXPECTED_EVENTS,
        "baseline_rows": baseline_rows,
        "baseline_scale_present": baseline_entry is not None,
        "scales": results,
        "interpretation": (
            f"Volume naik sampai 100x ({results[-1]['rows']:,} baris) namun "
            f"jumlah event unik setelah dedup tetap {EXPECTED_EVENTS}. "
            "Waktu query agregasi relatif datar karena replika identik "
            "dikompresi sangat baik oleh Parquet+zstd; pertumbuhan yang nyata "
            "terlihat pada waktu ingest dan ukuran CSV, bukan pada waktu scan."
        ),
    }

    ANALYTICS_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_JSON.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"wrote={OUTPUT_JSON}")
    spark.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
