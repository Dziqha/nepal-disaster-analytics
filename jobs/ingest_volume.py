"""Ingest CSV volume (hasil generate_volume.py) ke iceberg.nepal.raw_events_volume.

Berbeda dari ingest_raw.py yang mengunci EXPECTED_ROWS = 210197, job ini
menerima skala berapa pun dan memvalidasi `rows == base_rows * scale`.

Tabel tujuan terpisah dari raw_events supaya data asli tidak tersentuh.
"""

import argparse
import sys
from pathlib import Path

from pyspark.sql import SparkSession
from pyspark.sql.functions import (
    col,
    current_timestamp,
    input_file_name,
    lit,
    regexp_extract,
    to_date,
)
from pyspark.sql.types import (
    DoubleType,
    IntegerType,
    StringType,
    StructField,
    StructType,
)

TABLE = "iceberg.nepal.raw_events_volume"
BASE_ROWS = 210197
HDFS_DIR = "hdfs://namenode:9000/data/raw/volume"


def build_schema():
    return StructType(
        [
            StructField("T2M", DoubleType(), False),
            StructField("precipitation", DoubleType(), False),
            StructField("date", StringType(), False),
            StructField("district", StringType(), False),
            StructField("event_type", StringType(), False),
            StructField("event_occurred", IntegerType(), False),
            StructField("landslide_occurred", IntegerType(), False),
            StructField("flood_occurred", IntegerType(), False),
            StructField("rainfall_3day_sum", DoubleType(), False),
            StructField("rainfall_7day_sum", DoubleType(), False),
            StructField("rainfall_30day_sum", DoubleType(), False),
            StructField("temp_7day_avg", DoubleType(), False),
            StructField("replica_id", IntegerType(), False),
        ]
    )


def main():
    parser = argparse.ArgumentParser(description="Ingest volume CSV ke Iceberg.")
    parser.add_argument("--scale", type=int, required=True)
    parser.add_argument(
        "--source",
        default=f"{HDFS_DIR}/nepal_disaster_100x.csv",
        help="Path HDFS file volume.",
    )
    args = parser.parse_args()

    if args.scale < 1:
        raise SystemExit("--scale harus >= 1")

    expected_rows = BASE_ROWS * args.scale

    spark = (
        SparkSession.builder.appName(f"nepal-ingest-volume-{args.scale}x").getOrCreate()
    )
    spark.sparkContext.setLogLevel("WARN")

    # Tabel dipartisi juga oleh `scale`, jadi hapus hanya partisi skala ini.
    # Tanpa ini, ingest 10x akan menimpa partisi tahun milik 1x.
    if spark.catalog.tableExists(TABLE):
        spark.sql(f"DELETE FROM {TABLE} WHERE scale = {args.scale}")

    raw = spark.read.option("header", "true").schema(build_schema()).csv(args.source)

    prepared = (
        raw.withColumn("event_date", to_date(col("date"), "yyyy-MM-dd"))
        .withColumn("scale", lit(args.scale).cast(IntegerType()))
        .withColumn("source_file", regexp_extract(input_file_name(), r"[^/]+$", 0))
        .withColumn("ingested_at", current_timestamp())
        .select(
            col("T2M").alias("t2m"),
            "precipitation",
            "event_date",
            "district",
            "event_type",
            "event_occurred",
            "landslide_occurred",
            "flood_occurred",
            "rainfall_3day_sum",
            "rainfall_7day_sum",
            "rainfall_30day_sum",
            "temp_7day_avg",
            "replica_id",
            "scale",
            "source_file",
            "ingested_at",
        )
    )

    null_dates = prepared.filter(col("event_date").isNull()).count()
    if null_dates:
        raise RuntimeError(f"{null_dates} baris memiliki event_date tidak valid")

    prepared.writeTo(TABLE).overwritePartitions()

    count = spark.table(TABLE).count()
    # Hitung hanya baris skala ini; tabel menyimpan semua skala sekaligus.
    scale_count = spark.sql(
        f"SELECT COUNT(*) AS n FROM {TABLE} WHERE scale = {args.scale}"
    ).first()["n"]
    if scale_count != expected_rows:
        raise RuntimeError(
            f"jumlah baris skala {args.scale} di {TABLE} {scale_count}, "
            f"seharusnya {expected_rows}"
        )

    replicas = (
        spark.sql(
            f"SELECT replica_id FROM {TABLE} WHERE scale = {args.scale} "
            "GROUP BY replica_id"
        ).count()
    )
    if replicas != args.scale:
        raise RuntimeError(
            f"jumlah replica_id unik {replicas}, seharusnya {args.scale}"
        )

    print(f"table={TABLE}")
    print(f"scale={args.scale}")
    print(f"scale_rows={scale_count}")
    print(f"table_total_rows={count}")
    print(f"replicas={replicas}")
    spark.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
