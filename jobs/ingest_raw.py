from pyspark.sql import SparkSession
from pyspark.sql.functions import col, current_timestamp, input_file_name, regexp_extract, to_date
from pyspark.sql.types import DoubleType, IntegerType, StringType, StructField, StructType

SOURCE = "hdfs://namenode:9000/data/raw/nepal_disaster.csv"
TABLE = "iceberg.nepal.raw_events"
EXPECTED_ROWS = 210197


def main():
    spark = SparkSession.builder.appName("nepal-ingest-raw").getOrCreate()
    spark.sparkContext.setLogLevel("WARN")

    schema = StructType(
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
        ]
    )

    raw = spark.read.option("header", "true").schema(schema).csv(SOURCE)
    prepared = (
        raw.withColumn("event_date", to_date(col("date"), "yyyy-MM-dd"))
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
            "source_file",
            "ingested_at",
        )
    )

    null_dates = prepared.filter(col("event_date").isNull()).count()
    if null_dates:
        raise RuntimeError(f"{null_dates} baris memiliki event_date tidak valid")

    prepared.writeTo(TABLE).overwritePartitions()

    count = spark.table(TABLE).count()
    if count != EXPECTED_ROWS:
        raise RuntimeError(f"jumlah raw_events {count}, seharusnya {EXPECTED_ROWS}")

    print(f"raw_events_rows={count}")
    spark.stop()


if __name__ == "__main__":
    main()
