import json
from datetime import datetime, timezone
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from pyspark.sql import SparkSession

RAW_TABLE = "iceberg.nepal.raw_events"
CURATED_TABLE = "iceberg.nepal.curated_events"
ANALYTICS_DIR = Path("/workspace/output/analytics")
FIGURES_DIR = Path("/workspace/output/figures")

ORIGINAL_COLUMNS = [
    "t2m",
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
]


def write_csv(df, filename):
    path = ANALYTICS_DIR / filename
    df.toPandas().to_csv(path, index=False)
    print(f"wrote={path}")


def main():
    spark = SparkSession.builder.appName("nepal-analytics").getOrCreate()
    spark.sparkContext.setLogLevel("WARN")
    ANALYTICS_DIR.mkdir(parents=True, exist_ok=True)
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)

    raw = spark.table(RAW_TABLE)
    curated = spark.table(CURATED_TABLE)

    by_type = spark.sql(
        f"""
        SELECT event_type, COUNT(*) AS event_count
        FROM {CURATED_TABLE}
        GROUP BY event_type
        ORDER BY event_count DESC, event_type
        """
    )

    by_year = spark.sql(
        f"""
        SELECT
          YEAR(event_date) AS year,
          SUM(CASE WHEN event_type = 'Landslide' THEN 1 ELSE 0 END) AS landslide,
          SUM(CASE WHEN event_type = 'Flood' THEN 1 ELSE 0 END) AS flood,
          COUNT(*) AS total
        FROM {CURATED_TABLE}
        GROUP BY YEAR(event_date)
        ORDER BY year
        """
    )

    by_month = spark.sql(
        f"""
        SELECT
          MONTH(event_date) AS month,
          COUNT(*) AS event_count
        FROM {CURATED_TABLE}
        GROUP BY MONTH(event_date)
        ORDER BY month
        """
    )

    by_district = spark.sql(
        f"""
        SELECT
          district,
          SUM(CASE WHEN event_type = 'Landslide' THEN 1 ELSE 0 END) AS landslide,
          SUM(CASE WHEN event_type = 'Flood' THEN 1 ELSE 0 END) AS flood,
          COUNT(*) AS total
        FROM {CURATED_TABLE}
        GROUP BY district
        ORDER BY total DESC, district
        """
    )

    by_year_month = spark.sql(
        f"""
        SELECT
          YEAR(event_date) AS year,
          MONTH(event_date) AS month,
          SUM(CASE WHEN event_type = 'Landslide' THEN 1 ELSE 0 END) AS landslide,
          SUM(CASE WHEN event_type = 'Flood' THEN 1 ELSE 0 END) AS flood,
          COUNT(*) AS total
        FROM {CURATED_TABLE}
        GROUP BY YEAR(event_date), MONTH(event_date)
        ORDER BY year, month
        """
    )

    by_district_year = spark.sql(
        f"""
        SELECT
          district,
          YEAR(event_date) AS year,
          SUM(CASE WHEN event_type = 'Landslide' THEN 1 ELSE 0 END) AS landslide,
          SUM(CASE WHEN event_type = 'Flood' THEN 1 ELSE 0 END) AS flood,
          COUNT(*) AS total
        FROM {CURATED_TABLE}
        GROUP BY district, YEAR(event_date)
        ORDER BY district, year
        """
    )

    active_by_year = spark.sql(
        f"""
        SELECT
          year,
          COUNT(*) AS active_districts,
          SUM(total) AS total_events
        FROM (
          SELECT
            district,
            YEAR(event_date) AS year,
            COUNT(*) AS total
          FROM {CURATED_TABLE}
          GROUP BY district, YEAR(event_date)
        )
        GROUP BY year
        ORDER BY year
        """
    )

    snapshots = spark.sql(
        f"""
        SELECT 'raw_events' AS table_name, snapshot_id, committed_at, operation
        FROM {RAW_TABLE}.snapshots
        UNION ALL
        SELECT 'curated_events' AS table_name, snapshot_id, committed_at, operation
        FROM {CURATED_TABLE}.snapshots
        ORDER BY table_name, committed_at
        """
    )

    write_csv(by_type, "events_by_type.csv")
    write_csv(by_year, "events_by_year.csv")
    write_csv(by_month, "events_by_month.csv")
    write_csv(by_district, "events_by_district.csv")
    write_csv(by_year_month, "events_by_year_month.csv")
    write_csv(by_district_year, "events_by_district_year.csv")
    write_csv(active_by_year, "active_districts_by_year.csv")
    write_csv(snapshots, "iceberg_snapshots.csv")

    raw_count = raw.count()
    positive = raw.filter("event_occurred = 1")
    positive_count = positive.count()
    raw_unique = raw.select(*ORIGINAL_COLUMNS).dropDuplicates().count()
    positive_unique = positive.select(*ORIGINAL_COLUMNS).dropDuplicates().count()
    curated_count = curated.count()
    rainfall_nonzero = raw.filter(
        "precipitation <> 0 OR rainfall_3day_sum <> 0 OR "
        "rainfall_7day_sum <> 0 OR rainfall_30day_sum <> 0"
    ).count()
    district_count = positive.select("district").distinct().count()

    summary = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "raw_rows": raw_count,
        "raw_positive_rows": positive_count,
        "raw_unique_rows": raw_unique,
        "raw_duplicate_rows": raw_count - raw_unique,
        "positive_unique_rows": positive_unique,
        "positive_duplicate_rows": positive_count - positive_unique,
        "curated_event_rows": curated_count,
        "curated_raw_row_count": curated.selectExpr("SUM(raw_row_count)").first()[0],
        "districts_with_positive_events": district_count,
        "rainfall_nonzero_rows": rainfall_nonzero,
        "event_type_counts": {
            row["event_type"]: row["event_count"] for row in by_type.collect()
        },
    }
    (ANALYTICS_DIR / "summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(f"wrote={ANALYTICS_DIR / 'summary.json'}")

    by_type_pdf = by_type.toPandas()
    fig, ax = plt.subplots(figsize=(7, 4.5))
    ax.bar(by_type_pdf["event_type"], by_type_pdf["event_count"], color=["#2f6f9f", "#c0504d"])
    ax.set_title("Jumlah Event Unik per Tipe (2011-2019)")
    ax.set_xlabel("Tipe event")
    ax.set_ylabel("Jumlah event")
    for index, value in enumerate(by_type_pdf["event_count"]):
        ax.text(index, value, str(value), ha="center", va="bottom")
    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "events_by_type.png", dpi=150)
    plt.close(fig)

    by_year_pdf = by_year.toPandas().set_index("year")
    fig, ax = plt.subplots(figsize=(9, 4.8))
    by_year_pdf[["landslide", "flood"]].plot(
        kind="bar", stacked=True, ax=ax, color=["#2f6f9f", "#c0504d"]
    )
    ax.set_title("Event Unik per Tahun dan Tipe")
    ax.set_xlabel("Tahun")
    ax.set_ylabel("Jumlah event")
    ax.legend(["Landslide", "Flood"])
    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "events_by_year.png", dpi=150)
    plt.close(fig)

    by_month_pdf = by_month.toPandas()
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.plot(by_month_pdf["month"], by_month_pdf["event_count"], marker="o", color="#2f6f9f")
    ax.set_title("Event Unik per Bulan (2011-2019)")
    ax.set_xlabel("Bulan")
    ax.set_ylabel("Jumlah event")
    ax.set_xticks(range(1, 13))
    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "events_by_month.png", dpi=150)
    plt.close(fig)

    top_districts = by_district.limit(15).toPandas().sort_values("total")
    fig, ax = plt.subplots(figsize=(8, 6))
    ax.barh(top_districts["district"], top_districts["total"], color="#2f6f9f")
    ax.set_title("15 District dengan Event Unik Terbanyak")
    ax.set_xlabel("Jumlah event")
    ax.set_ylabel("District")
    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "top_districts.png", dpi=150)
    plt.close(fig)

    print(json.dumps(summary, indent=2, ensure_ascii=False))
    spark.stop()


if __name__ == "__main__":
    main()
