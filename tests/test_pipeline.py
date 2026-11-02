import pytest
from pyspark.sql import SparkSession

RAW_TABLE = "iceberg.nepal.raw_events"
CURATED_TABLE = "iceberg.nepal.curated_events"


@pytest.fixture(scope="session")
def spark():
    session = SparkSession.builder.appName("nepal-tests").getOrCreate()
    session.sparkContext.setLogLevel("WARN")
    yield session
    session.stop()


def test_raw_row_count(spark):
    assert spark.table(RAW_TABLE).count() == 210197


def test_curated_row_count(spark):
    assert spark.table(CURATED_TABLE).count() == 2365


def test_curated_type_counts(spark):
    counts = {
        row["event_type"]: row["event_count"]
        for row in spark.sql(
            f"""
            SELECT event_type, COUNT(*) AS event_count
            FROM {CURATED_TABLE}
            GROUP BY event_type
            """
        ).collect()
    }
    assert counts == {"Landslide": 1276, "Flood": 1089}


def test_curated_raw_row_count(spark):
    assert (
        spark.table(CURATED_TABLE).selectExpr("SUM(raw_row_count)").first()[0]
        == 40716
    )


def test_no_duplicate_curated_keys(spark):
    duplicates = (
        spark.table(CURATED_TABLE)
        .groupBy("event_date", "district", "event_type")
        .count()
        .filter("count > 1")
        .count()
    )
    assert duplicates == 0


def test_no_null_curated_keys(spark):
    nulls = spark.table(CURATED_TABLE).filter(
        "event_date IS NULL OR district IS NULL OR event_type IS NULL"
    )
    assert nulls.count() == 0


def test_event_types_are_expected(spark):
    event_types = {
        row["event_type"] for row in spark.table(CURATED_TABLE).select("event_type").distinct().collect()
    }
    assert event_types == {"Landslide", "Flood"}


def test_positive_date_range(spark):
    row = spark.sql(
        f"""
        SELECT MIN(event_date) AS min_date, MAX(event_date) AS max_date
        FROM {RAW_TABLE}
        WHERE event_occurred = 1
        """
    ).first()
    assert str(row["min_date"]) == "2011-05-13"
    assert str(row["max_date"]) == "2019-12-12"


def test_rainfall_columns_are_zero(spark):
    nonzero = spark.table(RAW_TABLE).filter(
        "precipitation <> 0 OR rainfall_3day_sum <> 0 OR "
        "rainfall_7day_sum <> 0 OR rainfall_30day_sum <> 0"
    )
    assert nonzero.count() == 0


def test_snapshot_exists(spark):
    snapshots = spark.sql(f"SELECT COUNT(*) AS snapshot_count FROM {RAW_TABLE}.snapshots")
    assert snapshots.first()["snapshot_count"] >= 1
