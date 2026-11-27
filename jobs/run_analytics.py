import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import matplotlib
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from pyspark.sql import SparkSession

import viz_style as vs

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

    # Diagnostik 1: dekomposisi musiman per district.
    # Menjawab "kapan dan di mana" pada level district, bukan klaim kausalitas.
    district_seasonality = spark.sql(
        f"""
        WITH per_district_month AS (
          SELECT district, MONTH(event_date) AS month, COUNT(*) AS events
          FROM {CURATED_TABLE}
          GROUP BY district, MONTH(event_date)
        ),
        ranked AS (
          SELECT
            district,
            month,
            events,
            ROW_NUMBER() OVER (PARTITION BY district ORDER BY events DESC, month) AS rn
          FROM per_district_month
        ),
        totals AS (
          SELECT
            district,
            SUM(events) AS events,
            SUM(CASE WHEN month BETWEEN 6 AND 9 THEN events ELSE 0 END) AS monsoon_events
          FROM per_district_month
          GROUP BY district
        )
        SELECT
          t.district,
          t.events,
          t.monsoon_events,
          ROUND(100.0 * t.monsoon_events / t.events, 2) AS monsoon_share_pct,
          r.month AS peak_month,
          r.events AS peak_month_events
        FROM totals t
        JOIN ranked r ON t.district = r.district AND r.rn = 1
        ORDER BY t.events DESC, t.district
        """
    )

    # Diagnostik 2: suhu bulanan (baseline semua baris) vs suhu pada event.
    # Curah hujan seluruhnya nol, sehingga suhu adalah satu-satunya variabel
    # kontinu yang tersedia. Hasilnya asosiasi, bukan sebab-akibat.
    temperature_monthly = spark.sql(
        f"""
        WITH baseline AS (
          SELECT
            YEAR(event_date) AS year,
            MONTH(event_date) AS month,
            AVG(t2m) AS mean_t2m_all,
            AVG(temp_7day_avg) AS mean_temp_7day_all,
            COUNT(*) AS raw_rows
          FROM {RAW_TABLE}
          GROUP BY YEAR(event_date), MONTH(event_date)
        ),
        event_temp AS (
          SELECT
            event_date,
            district,
            event_type,
            AVG(t2m) AS t2m,
            AVG(temp_7day_avg) AS temp_7day_avg
          FROM {RAW_TABLE}
          WHERE event_occurred = 1
          GROUP BY event_date, district, event_type
        ),
        event_month AS (
          SELECT
            YEAR(event_date) AS year,
            MONTH(event_date) AS month,
            AVG(t2m) AS mean_t2m_event,
            AVG(temp_7day_avg) AS mean_temp_7day_event,
            COUNT(*) AS events
          FROM event_temp
          GROUP BY YEAR(event_date), MONTH(event_date)
        )
        SELECT
          b.year,
          b.month,
          ROUND(b.mean_t2m_all, 3) AS mean_t2m_all,
          ROUND(e.mean_t2m_event, 3) AS mean_t2m_event,
          ROUND(e.mean_t2m_event - b.mean_t2m_all, 3) AS t2m_anomaly,
          b.raw_rows,
          COALESCE(e.events, 0) AS events
        FROM baseline b
        LEFT JOIN event_month e ON b.year = e.year AND b.month = e.month
        WHERE b.year BETWEEN 2011 AND 2019
        ORDER BY b.year, b.month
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
    write_csv(district_seasonality, "district_seasonality.csv")
    write_csv(temperature_monthly, "temperature_monthly.csv")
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

    by_month_pdf = by_month.toPandas()
    by_year_pdf = by_year.toPandas().set_index("year")
    district_seasonality_pdf = district_seasonality.toPandas()
    temperature_monthly_pdf = temperature_monthly.toPandas()
    by_year_month_pdf = by_year_month.toPandas()

    # Lengkapi grid bulanan agar bulan tanpa event dihitung sebagai 0, bukan hilang.
    grid = pd.period_range("2011-05", "2019-12", freq="M")
    monthly = pd.DataFrame({"period": grid, "year": grid.year, "month": grid.month})
    monthly = monthly.merge(
        by_year_month_pdf[["year", "month", "total", "landslide", "flood"]],
        on=["year", "month"],
        how="left",
    )
    monthly[["total", "landslide", "flood"]] = (
        monthly[["total", "landslide", "flood"]].fillna(0).astype(int)
    )
    monthly = monthly.merge(
        temperature_monthly_pdf[
            ["year", "month", "mean_t2m_all", "mean_t2m_event", "t2m_anomaly", "events"]
        ],
        on=["year", "month"],
        how="left",
    )

    # Deseasonalisasi: kurangi rata-rata bulan-ke-bulan agar korelasi tidak
    # sekadar menangkap pola musim hujan.
    monthly["events_month_mean"] = monthly.groupby("month")["total"].transform("mean")
    monthly["temp_month_mean"] = monthly.groupby("month")["mean_t2m_all"].transform("mean")
    monthly["events_resid"] = monthly["total"] - monthly["events_month_mean"]
    monthly["temp_resid"] = monthly["mean_t2m_all"] - monthly["temp_month_mean"]

    valid = monthly.dropna(subset=["mean_t2m_all"]).copy()
    raw_pearson = float(valid["total"].corr(valid["mean_t2m_all"]))
    raw_spearman = float(valid["total"].corr(valid["mean_t2m_all"], method="spearman"))
    resid_pearson = float(valid["events_resid"].corr(valid["temp_resid"]))
    resid_spearman = float(valid["events_resid"].corr(valid["temp_resid"], method="spearman"))

    monsoon_share = float(
        district_seasonality_pdf["monsoon_events"].sum()
        / district_seasonality_pdf["events"].sum()
        * 100.0
    )
    peak_month_row = by_month_pdf.sort_values("event_count", ascending=False).iloc[0]
    peak_year_row = by_year_pdf.sort_values("total", ascending=False).iloc[0]
    event_t2m_anomaly_mean = float(temperature_monthly_pdf["t2m_anomaly"].dropna().mean())

    temperature_association = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "variable": "t2m (suhu udara 2 m)",
        "unit": "derajat Celsius",
        "monthly_series": "2011-05 s.d. 2019-12",
        "months_with_temperature": int(len(valid)),
        "correlations": {
            "raw_pearson": round(raw_pearson, 4),
            "raw_spearman": round(raw_spearman, 4),
            "deseasonalized_pearson": round(resid_pearson, 4),
            "deseasonalized_spearman": round(resid_spearman, 4),
        },
        "event_t2m_anomaly_mean_c": round(event_t2m_anomaly_mean, 4),
        "monsoon_share_pct": round(monsoon_share, 2),
        "interpretation": (
            "Asosiasi, bukan kausalitas. Korelasi mentah didominasi musim; "
            "korelasi deseasonalisasi mengukur sisa hubungan setelah pola bulanan dikeluarkan."
        ),
        "limitations": [
            "Curah hujan tidak dapat dipakai karena semua kolom rainfall bernilai nol.",
            "Baris negatif memakai district='No Event', sehingga tidak ada baseline per district.",
            "Suhu adalah nilai per baris observasi cuaca yang duplikatif, bukan suhu kejadian tunggal.",
        ],
    }
    (ANALYTICS_DIR / "temperature_association.json").write_text(
        json.dumps(temperature_association, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(f"wrote={ANALYTICS_DIR / 'temperature_association.json'}")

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
        "monsoon_share_pct": round(monsoon_share, 2),
        "peak_month": int(peak_month_row["month"]),
        "peak_month_events": int(peak_month_row["event_count"]),
        "peak_year": int(peak_year_row.name),
        "peak_year_events": int(peak_year_row["total"]),
        "temperature_correlation": temperature_association["correlations"],
    }
    (ANALYTICS_DIR / "summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(f"wrote={ANALYTICS_DIR / 'summary.json'}")

    # --- Figure 1: komposisi tipe -------------------------------------------
    by_type_pdf = by_type.toPandas().sort_values("event_count", ascending=False)
    total_events = int(by_type_pdf["event_count"].sum())
    fig, ax = plt.subplots(figsize=(7.4, 4.7))
    colors = [
        vs.LANDSLIDE_COLOR if event_type == "Landslide" else vs.FLOOD_COLOR
        for event_type in by_type_pdf["event_type"]
    ]
    bars = ax.bar(
        by_type_pdf["event_type"],
        by_type_pdf["event_count"],
        color=colors,
        width=0.55,
    )
    for bar, value in zip(bars, by_type_pdf["event_count"]):
        share = value / total_events * 100.0
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            value + 22,
            f"{int(value):,}\n({share:.1f}%)",
            ha="center",
            va="bottom",
            fontsize=8.5,
        )
    ax.set_ylim(0, max(by_type_pdf["event_count"]) * 1.18)
    ax.set_title("Landslide dan Flood hampir berimbang: 54% vs 46%", fontsize=11.5)
    ax.set_xlabel("Tipe event")
    ax.set_ylabel("Jumlah event unik")
    vs.style_axis(ax)
    vs.add_source_note(fig, f"Total {total_events:,} event unik 2011-2019.")
    fig.tight_layout(rect=(0, 0.035, 1, 1))
    vs.save_figure(fig, FIGURES_DIR / "events_by_type.png", dpi=150)

    # --- Figure 2: event per tahun + pembanding -----------------------------
    by_year_pdf = by_year.toPandas().set_index("year")
    complete_years = by_year_pdf.loc[2012:2018, "total"]
    mean_complete = float(complete_years.mean())

    fig, ax = plt.subplots(figsize=(9.6, 5.1))
    by_year_pdf[["landslide", "flood"]].plot(
        kind="bar",
        stacked=True,
        ax=ax,
        color=[vs.LANDSLIDE_COLOR, vs.FLOOD_COLOR],
        width=0.68,
    )
    ax.axvspan(-0.5, 0.5, color=vs.PARTIAL_FILL, zorder=0)
    ax.axvspan(7.5, 8.5, color=vs.PARTIAL_FILL, zorder=0)
    ax.axhline(mean_complete, color=vs.BASELINE_COLOR, linestyle="--", linewidth=1.1)
    ax.annotate(
        f"2019: {int(by_year_pdf.loc[2019, 'total'])}",
        (8, int(by_year_pdf.loc[2019, "total"])),
        xytext=(-42, 10),
        textcoords="offset points",
        fontsize=7.8,
        bbox={"facecolor": "white", "alpha": 0.8, "edgecolor": "none", "pad": 0.8},
    )
    ax.annotate(
        f"2015: {int(by_year_pdf.loc[2015, 'total'])}",
        (4, int(by_year_pdf.loc[2015, "total"])),
        xytext=(-8, 18),
        textcoords="offset points",
        fontsize=7.8,
        bbox={"facecolor": "white", "alpha": 0.8, "edgecolor": "none", "pad": 0.8},
    )
    ax.set_ylim(0, int(by_year_pdf["total"].max()) * 1.2)
    ax.set_title("2019 tertinggi dan 2015 terendah; tahun parsial diarsir", fontsize=11.5)
    ax.set_xlabel("Tahun")
    ax.set_ylabel("Jumlah event unik")
    handles = [
        Patch(facecolor=vs.LANDSLIDE_COLOR, label="Landslide"),
        Patch(facecolor=vs.FLOOD_COLOR, label="Flood"),
        Line2D(
            [0],
            [0],
            color=vs.BASELINE_COLOR,
            linestyle="--",
            linewidth=1.1,
            label=f"Rata-rata 2012-2018 ({mean_complete:.0f})",
        ),
    ]
    ax.legend(handles=handles, loc="upper left", fontsize=8)
    ax.tick_params(axis="x", rotation=0)
    vs.style_axis(ax)
    vs.add_source_note(
        fig,
        "2011 dan 2019 parsial. Garis putus-putus = rata-rata tahun lengkap 2012-2018.",
    )
    fig.tight_layout(rect=(0, 0.035, 1, 1))
    vs.save_figure(fig, FIGURES_DIR / "events_by_year.png", dpi=150)

    # --- Figure 3: pola bulanan + perbandingan 2019 ------------------------
    baseline_month = (
        by_year_month_pdf[by_year_month_pdf["year"].between(2012, 2018)]
        .groupby("month")["total"]
        .mean()
        .reindex(vs.MONTHS, fill_value=0.0)
    )
    y2019 = (
        by_year_month_pdf[by_year_month_pdf["year"] == 2019]
        .set_index("month")["total"]
        .reindex(vs.MONTHS, fill_value=0)
    )

    fig, (ax_total, ax_compare) = plt.subplots(
        1, 2, figsize=(12.6, 4.9), gridspec_kw={"width_ratios": [1.12, 1]}
    )
    ax_total.bar(
        by_month_pdf["month"],
        by_month_pdf["event_count"],
        color=vs.LANDSLIDE_COLOR,
        width=0.7,
    )
    ax_total.set_xticks(vs.MONTHS, vs.MONTH_LABELS)
    ax_total.set_title("Total 2011-2019", fontsize=10)
    ax_total.set_xlabel("Bulan")
    ax_total.set_ylabel("Jumlah event unik")
    peak_month = int(by_month_pdf.loc[by_month_pdf["event_count"].idxmax(), "month"])
    peak_value = int(by_month_pdf["event_count"].max())
    ax_total.set_ylim(0, peak_value * 1.24)
    ax_total.annotate(
        f"{vs.MONTH_LABELS[peak_month - 1]}: {peak_value} "
        f"({peak_value / total_events * 100:.1f}%)",
        (peak_month, peak_value),
        xytext=(-38, 10),
        textcoords="offset points",
        fontsize=7.8,
        bbox={"facecolor": "white", "alpha": 0.8, "edgecolor": "none", "pad": 0.8},
    )
    vs.style_axis(ax_total)

    ax_compare.plot(
        vs.MONTHS,
        baseline_month.values,
        marker="o",
        linestyle="--",
        color=vs.BASELINE_COLOR,
        label="Rata-rata 2012-2018",
    )
    ax_compare.plot(
        vs.MONTHS,
        y2019.values,
        marker="o",
        color=vs.FLOOD_COLOR,
        label="2019",
    )
    ax_compare.set_xticks(vs.MONTHS, vs.MONTH_LABELS)
    ax_compare.set_title("2019 mengikuti musim yang sama, dengan puncak lebih tinggi", fontsize=10)
    ax_compare.set_xlabel("Bulan")
    ax_compare.set_ylabel("Jumlah event unik")
    ax_compare.legend(fontsize=8, loc="upper left")
    vs.style_axis(ax_compare)
    fig.suptitle(
        f"Event memuncak Juni-September; {monsoon_share:.0f}% terjadi pada musim tersebut",
        fontsize=12.5,
    )
    vs.add_source_note(fig, "Panel kanan membandingkan 2019 dengan rata-rata tahun lengkap.")
    fig.tight_layout(rect=(0, 0.035, 1, 0.94))
    vs.save_figure(fig, FIGURES_DIR / "events_by_month.png", dpi=150)

    # --- Figure 4: district teratas ----------------------------------------
    top_districts = by_district.limit(15).toPandas().sort_values("total")
    top3_share = top_districts.tail(3)["total"].sum() / total_events * 100.0
    fig, ax = plt.subplots(figsize=(8.8, 6.3))
    bars = ax.barh(
        top_districts["district"].str.title(),
        top_districts["total"],
        color=vs.LANDSLIDE_COLOR,
    )
    for bar, value in zip(bars, top_districts["total"]):
        ax.text(
            value + 0.7,
            bar.get_y() + bar.get_height() / 2,
            str(int(value)),
            va="center",
            fontsize=7.5,
        )
    ax.set_xlim(0, int(top_districts["total"].max()) * 1.12)
    ax.set_title(
        f"Tiga district teratas menyumbang {top3_share:.0f}% event", fontsize=11.5
    )
    ax.set_xlabel("Jumlah event unik")
    ax.set_ylabel("District")
    vs.style_axis(ax, grid_axis="x")
    vs.add_source_note(fig, "Komposisi district, bukan tingkat risiko.")
    fig.tight_layout(rect=(0, 0.035, 1, 1))
    vs.save_figure(fig, FIGURES_DIR / "top_districts.png", dpi=150)

    # --- Figure 5: asosiasi suhu (diagnostik, non-kausal) ------------------
    fig, (ax_scatter, ax_profile) = plt.subplots(
        1, 2, figsize=(12.2, 4.9), gridspec_kw={"width_ratios": [1.1, 1]}
    )
    scatter = ax_scatter.scatter(
        valid["temp_resid"],
        valid["events_resid"],
        c=valid["month"],
        cmap="twilight",
        s=24,
        alpha=0.85,
        edgecolors="white",
        linewidths=0.4,
    )
    if len(valid) > 2 and valid["temp_resid"].nunique() > 1:
        coefficient = np.polyfit(valid["temp_resid"], valid["events_resid"], 1)
        xs = np.linspace(valid["temp_resid"].min(), valid["temp_resid"].max(), 60)
        ax_scatter.plot(xs, np.polyval(coefficient, xs), color=vs.ACCENT_COLOR, linewidth=1.5)
    ax_scatter.axhline(0, color="#aaaaaa", linewidth=0.8)
    ax_scatter.axvline(0, color="#aaaaaa", linewidth=0.8)
    ax_scatter.set_xlabel("Anomali suhu bulanan (°C, deseasonalized)")
    ax_scatter.set_ylabel("Anomali jumlah event")
    ax_scatter.set_title(
        f"Setelah musim dikeluarkan: r = {resid_pearson:.2f}", fontsize=10
    )
    vs.style_axis(ax_scatter, grid_axis="both", alpha=0.18)
    colorbar = fig.colorbar(scatter, ax=ax_scatter, fraction=0.04, pad=0.02)
    colorbar.set_ticks(vs.MONTHS)
    colorbar.set_ticklabels(vs.MONTH_LABELS)
    colorbar.ax.tick_params(labelsize=6.5)
    colorbar.set_label("Bulan", fontsize=7.5)

    profile_all = temperature_monthly_pdf.groupby("month")["mean_t2m_all"].mean()
    profile_event = temperature_monthly_pdf.groupby("month")["mean_t2m_event"].mean()
    ax_profile.plot(
        vs.MONTHS,
        profile_all.reindex(vs.MONTHS).values,
        marker="o",
        linestyle="--",
        color=vs.BASELINE_COLOR,
        label="Baseline semua baris",
    )
    ax_profile.plot(
        vs.MONTHS,
        profile_event.reindex(vs.MONTHS).values,
        marker="o",
        color=vs.FLOOD_COLOR,
        label="Bulan dengan event",
    )
    ax_profile.set_xticks(vs.MONTHS, vs.MONTH_LABELS)
    ax_profile.set_xlabel("Bulan")
    ax_profile.set_ylabel("Rata-rata suhu (°C)")
    ax_profile.set_title("Suhu bulanan: baseline vs bulan event", fontsize=10)
    ax_profile.legend(fontsize=8, loc="upper left")
    vs.style_axis(ax_profile)
    fig.suptitle(
        "Suhu tidak menjelaskan variasi event setelah musim dikeluarkan",
        fontsize=12.5,
    )
    vs.add_source_note(
        fig,
        "Asosiasi, bukan kausalitas. Curah hujan tidak dipakai karena seluruhnya nol.",
    )
    fig.tight_layout(rect=(0, 0.035, 1, 0.94))
    vs.save_figure(fig, FIGURES_DIR / "temperature_vs_events.png", dpi=150)

    print(json.dumps(summary, indent=2, ensure_ascii=False))
    spark.stop()


if __name__ == "__main__":
    main()
