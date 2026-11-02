from pyspark.sql import SparkSession

RAW_TABLE = "iceberg.nepal.raw_events"
CURATED_TABLE = "iceberg.nepal.curated_events"
EXPECTED_ROWS = 2365
EXPECTED_RAW_ROWS = 40716


def main():
    spark = SparkSession.builder.appName("nepal-build-curated").getOrCreate()
    spark.sparkContext.setLogLevel("WARN")

    curated = spark.sql(
        """
        SELECT
          event_date,
          district,
          event_type,
          landslide_occurred,
          flood_occurred,
          raw_row_count,
          current_timestamp() AS ingested_at
        FROM (
          SELECT
            event_date,
            district,
            event_type,
            MAX(landslide_occurred) AS landslide_occurred,
            MAX(flood_occurred) AS flood_occurred,
            COUNT(*) AS raw_row_count
          FROM iceberg.nepal.raw_events
          WHERE event_occurred = 1
          GROUP BY event_date, district, event_type
        )
        """
    )

    curated.writeTo(CURATED_TABLE).overwritePartitions()

    table = spark.table(CURATED_TABLE)
    count = table.count()
    raw_sum = table.selectExpr("SUM(raw_row_count)").first()[0]
    duplicates = (
        table.groupBy("event_date", "district", "event_type")
        .count()
        .filter("count > 1")
        .count()
    )

    if count != EXPECTED_ROWS:
        raise RuntimeError(f"jumlah curated_events {count}, seharusnya {EXPECTED_ROWS}")
    if raw_sum != EXPECTED_RAW_ROWS:
        raise RuntimeError(
            f"jumlah raw_row_count {raw_sum}, seharusnya {EXPECTED_RAW_ROWS}"
        )
    if duplicates:
        raise RuntimeError(f"ditemukan {duplicates} kunci event duplikat")

    print(f"curated_events_rows={count}")
    print(f"curated_raw_row_count={raw_sum}")
    spark.stop()


if __name__ == "__main__":
    main()
