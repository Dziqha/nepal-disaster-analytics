import csv
import json
from pathlib import Path

import pytest
from pyspark.sql import SparkSession

RAW_TABLE = "iceberg.nepal.raw_events"
CURATED_TABLE = "iceberg.nepal.curated_events"
ANALYTICS_DIR = Path("/workspace/output/analytics")
FIGURES_DIR = Path("/workspace/output/figures")


def read_csv_rows(name):
    path = ANALYTICS_DIR / name
    assert path.exists(), f"{path} belum ada"
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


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


def test_district_seasonality_totals():
    rows = read_csv_rows("district_seasonality.csv")
    assert len(rows) == 77
    assert sum(int(row["events"]) for row in rows) == 2365

    year_month = read_csv_rows("events_by_year_month.csv")
    monsoon = sum(
        int(row["total"])
        for row in year_month
        if 6 <= int(row["month"]) <= 9
    )
    assert sum(int(row["monsoon_events"]) for row in rows) == monsoon
    assert all(0 <= float(row["monsoon_share_pct"]) <= 100 for row in rows)


def test_temperature_association_artifact():
    path = ANALYTICS_DIR / "temperature_association.json"
    assert path.exists(), f"{path} belum ada"
    payload = json.loads(path.read_text(encoding="utf-8"))
    correlations = payload["correlations"]
    for key in (
        "raw_pearson",
        "raw_spearman",
        "deseasonalized_pearson",
        "deseasonalized_spearman",
    ):
        assert key in correlations
        assert -1.0 <= float(correlations[key]) <= 1.0
    assert payload["months_with_temperature"] > 0
    assert "bukan kausalitas" in payload["interpretation"].lower()


def test_forecast_artifacts():
    rows = read_csv_rows("forecast_monthly.csv")
    forecast_rows = [row for row in rows if row["is_forecast"] == "True"]
    assert len(forecast_rows) == 12
    assert len({(row["year"], row["month"]) for row in forecast_rows}) == 12
    for row in forecast_rows:
        value = float(row["forecast"])
        assert value >= 0
        assert float(row["lower_80"]) <= value <= float(row["upper_80"])
        assert float(row["lower_95"]) <= value <= float(row["upper_95"])

    metrics_path = ANALYTICS_DIR / "forecast_metrics.json"
    assert metrics_path.exists(), f"{metrics_path} belum ada"
    metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
    assert metrics["selection"]["selected_model"] in {
        "seasonal_naive",
        "hw_add_nodamp",
        "hw_add_damp",
    }
    for split in metrics["backtests"]:
        assert "models" in split
        assert split["best_model"] in split["models"]


def test_dashboard_html_artifact():
    path = FIGURES_DIR / "interactive_dashboard.html"
    assert path.exists(), f"{path} belum ada"
    html = path.read_text(encoding="utf-8")
    assert len(html.encode("utf-8")) > 500_000
    assert "Plotly.newPlot" in html
    assert "Nepal Disaster Analytics" in html

    validation_path = ANALYTICS_DIR / "dashboard_validation.json"
    assert validation_path.exists(), f"{validation_path} belum ada"
    validation = json.loads(validation_path.read_text(encoding="utf-8"))
    assert validation["checks"]["district_count"] == 77
    assert validation["checks"]["sum_total"] == 2365


def test_volume_benchmark_artifact():
    """Volume scaling hanya diuji jika benchmark pernah dijalankan."""
    path = ANALYTICS_DIR / "volume_benchmark.json"
    if not path.exists():
        pytest.skip("volume_benchmark.json belum ada; jalankan 21_benchmark_volume.sh")

    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["scales"], "volume_benchmark.json tidak berisi skala"

    base_rows = 210197
    base_positive = 40716
    for entry in payload["scales"]:
        scale = entry["scale"]
        assert entry["rows"] == base_rows * scale, (
            f"skala {scale}: {entry['rows']} baris, seharusnya {base_rows * scale}"
        )
        # Replika utuh: baris positif juga ikut berlipat.
        assert entry["positive_rows"] == base_positive * scale, (
            f"skala {scale}: {entry['positive_rows']} baris positif, "
            f"seharusnya {base_positive * scale}"
        )
        # Bukti inti: dedup tetap 2.365 event pada skala berapa pun.
        assert entry["deduped_events"] == 2365, (
            f"skala {scale}: dedup {entry['deduped_events']} event, seharusnya 2365"
        )
        assert entry["districts"] == 77

    scales = [entry["scale"] for entry in payload["scales"]]
    # Kriteria tugas: bukti harus mencakup baseline dan pembesaran 100x.
    assert scales == sorted(scales), f"skala tidak terurut: {scales}"
    assert scales[0] == 1, f"skala 1x (baseline) hilang; hanya ada {scales}"
    assert 100 in scales, f"skala 100x tidak ada; hanya ada {scales}"


def test_volume_generation_metadata():
    """Metadata generator: jumlah baris = baris asli x skala."""
    path = ANALYTICS_DIR / "volume_generation.json"
    if not path.exists():
        pytest.skip("volume_generation.json belum ada; jalankan 21_benchmark_volume.sh")

    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["base_source_sha256"] == (
        "a7d4ac25da906c372f93ce75be57d830bfb2003a7eadfcc4be7d274dd0015b5a"
    )
    for entry in payload["scales"]:
        assert entry["base_rows"] == 210197
        assert entry["rows"] == entry["base_rows"] * entry["scale"]
        assert entry["columns"] == entry["base_columns"] + 1


def test_demo_summary_artifact():
    """Ringkasan demo harus memuat angka inti yang dipakai saat presentasi."""
    path = Path("/workspace/output/demo_summary.md")
    if not path.exists():
        pytest.skip("demo_summary.md belum ada; jalankan 22_demo.sh")

    text = path.read_text(encoding="utf-8")
    for heading in (
        "## 1. Dataset",
        "## 2. Pemrosesan Data",
        "## 4. Temuan",
        "## 5. Kesimpulan",
    ):
        assert heading in text, f"bagian {heading} hilang dari ringkasan demo"

    # Angka inti tidak boleh berubah, dalam format ribuan Indonesia.
    for number in ("210.197", "40.716", "2.365", "17,2"):
        assert number in text, f"angka {number} tidak muncul di ringkasan demo"

    # Bukti dedup: baris positif -> kejadian unik.
    assert "40.716 baris positif" in text
    assert "2.365 kejadian" in text


def test_report_docx_artifact():
    """Laporan Word harus ada dan memuat angka, komponen, serta sitasi inti.

    Dibaca lewat zipfile agar tidak butuh python-docx di dalam container.
    Laporan dibuat di host oleh scripts/23_build_report_docx.py.
    """
    import re
    import zipfile

    path = Path("/workspace/docs/laporan-eksperimen.docx")
    if not path.exists():
        pytest.skip("laporan-eksperimen.docx belum ada; jalankan 23_build_report_docx.py")

    with zipfile.ZipFile(path) as archive:
        xml = archive.read("word/document.xml").decode("utf-8")

    # Buang markup XML supaya pencocokan teks tidak terpotong antar-run.
    text = re.sub(r"<[^>]+>", "", xml)

    for phrase in (
        "HDFS",
        "Apache Iceberg",
        "Faktor replikasi",
        "Simulasi Volume 100×",
        "Variabel Eksperimen",
        "Daftar Pustaka",
    ):
        assert phrase in text, f"frasa '{phrase}' hilang dari laporan"

    # Angka inti dalam format ribuan Indonesia.
    for number in ("210.197", "40.716", "2.365", "21.019.700", "91,97"):
        assert number in text, f"angka {number} tidak muncul di laporan"

    # Empat container testbed harus tercatat.
    for container in ("nepal-namenode", "nepal-datanode1", "nepal-datanode2", "nepal-spark"):
        assert container in text, f"container {container} tidak tercatat di laporan"

    # Dua belas entri pustaka [1]...[12].
    for index in range(1, 13):
        assert f"[{index}]" in text, f"entri pustaka [{index}] hilang"


def test_report_citations_ordered():
    """Sitasi IEEE harus urut sesuai kemunculan pertama dan tanpa nomor bolong."""
    import re
    import zipfile

    path = Path("/workspace/docs/laporan-eksperimen.docx")
    if not path.exists():
        pytest.skip("laporan-eksperimen.docx belum ada; jalankan 23_build_report_docx.py")

    with zipfile.ZipFile(path) as archive:
        xml = archive.read("word/document.xml").decode("utf-8")
    text = re.sub(r"<[^>]+>", "", xml)

    body, _, bibliography = text.partition("Daftar Pustaka")
    cited = re.findall(r"\[(\d+)\]", body)

    # Nomor harus muncul pertama kali secara berurutan: 1, 2, 3, ...
    seen, first_appearance = set(), []
    for number in cited:
        if number not in seen:
            seen.add(number)
            first_appearance.append(int(number))
    assert first_appearance == list(range(1, len(first_appearance) + 1)), (
        f"sitasi tidak urut: {first_appearance}"
    )

    # Setiap nomor yang dikutip harus ada di daftar pustaka, dan sebaliknya.
    listed = {int(n) for n in re.findall(r"\[(\d+)\]", bibliography)}
    assert set(first_appearance) == listed, (
        f"dikutip {sorted(set(first_appearance))} vs terdaftar {sorted(listed)}"
    )
