# Arsitektur Sistem

## Komponen

| Komponen | Peran | Implementasi |
|---|---|---|
| HDFS | Penyimpanan terdistribusi | 1 NameNode, 2 DataNode, replication 2 |
| Apache Spark | Komputasi dan SQL | Spark 3.5.9, PySpark, `local[4]` |
| Apache Iceberg | Table format dan metadata | Runtime 1.10.2, Hadoop catalog |
| Parquet | Format file kolumnar | `write.format.default=parquet` |
| LocalBoundaries | Batas district dan provinsi untuk peta | GeoJSON eksternal, CC BY 4.0 |
| Podman | Isolasi service | Rootless container, network `nepal-net` |

## Alur Data

```text
CSV lokal
  -> /data/raw/nepal_disaster.csv (HDFS)
  -> Spark membaca CSV dari HDFS
  -> iceberg.nepal.raw_events (Iceberg, 210.197 baris)
  -> deduplikasi grain (event_date, district, event_type)
  -> iceberg.nepal.curated_events (Iceberg, 2.365 event)
  -> analitik dan visualisasi
  -> events_by_district.csv + events_by_year_month.csv
  -> events_by_district_year.csv + active_districts_by_year.csv
  -> district_seasonality.csv + temperature_monthly.csv (diagnostik)
  -> forecast_monthly.csv + forecast_metrics.json (prediktif, ilustratif)
  -> GeoJSON batas district dan provinsi
  -> peta choropleth dan 11 figure lanjutan
  -> dashboard interaktif Plotly (satu file HTML)
```

`raw_events` mempertahankan seluruh baris mentah untuk audit. `curated_events` adalah grain event unik dan menjadi dasar analitik. Pemisahan ini mencegah angka baris mentah disalahartikan sebagai jumlah kejadian.

## Jalur Simulasi Volume

Simulasi volume berjalan sebagai jalur terpisah dan tidak menyentuh tabel analitik:

```text
CSV asli (210.197 baris)
  -> generate_volume.py --scale N
  -> data/raw/volume/nepal_disaster_Nx.csv (+ kolom replica_id)
  -> /data/raw/volume/ (HDFS)
  -> iceberg.nepal.raw_events_volume (partisi scale + years(event_date))
  -> benchmark_volume.py (waktu scan, ingest, ukuran, verifikasi dedup)
  -> output/analytics/volume_benchmark.json
```

Tabel `raw_events_volume` sengaja terpisah dari `raw_events` agar `ingest_raw.py` yang mengunci `EXPECTED_ROWS = 210197` tidak pernah gagal dan angka di `docs/results.md` tetap sah. Partisi memakai `scale` **dan** `years(event_date)`; tanpa partisi `scale`, ingest 10x akan menimpa partisi tahun milik 1x. Detail metode dan hasil ada di `docs/volume-scaling.md`.

## Peta dan Figure Lanjutan

Agregasi district, tahun-bulan, district-tahun, dan district aktif dibuat oleh Spark. GeoJSON batas district dan provinsi disimpan di `data/external/` dan tidak diunggah ke HDFS karena hanya dipakai untuk visualisasi. Job `jobs/make_district_map.py` mencocokkan 77 district, memvalidasi jumlah event, lalu membuat peta dengan `matplotlib` tanpa dependensi GeoPandas.

Job `jobs/make_advanced_figures.py` membuat 11 figure lanjutan: heatmap tahun-bulan, heatmap district-tahun, Pareto, scatter Landslide-Flood, seri peta tahunan, peta provinsi, peta dominasi, peta share Landslide, district aktif, konsentrasi musiman per district, dan dashboard kualitas. Job ini memvalidasi 77/77 district, 7/7 provinsi, total 2.365 event pada setiap agregasi, serta menangani polygon provinsi yang memiliki interior ring. Output validasi disimpan di `output/analytics/advanced_figures_validation.json`.

Batas berasal dari LocalBoundaries/Open Knowledge Nepal dengan lisensi CC BY 4.0. Peta dan figure ini deskriptif dan tidak memiliki koordinat titik kejadian, sehingga tidak boleh disebut peta risiko.

## Diagnostik, Forecast, dan Dashboard

`jobs/run_analytics.py` juga menghitung diagnostik non-kausal: musiman per district (`district_seasonality.csv`) dan asosiasi suhu (`temperature_monthly.csv`, `temperature_association.json`). Curah hujan tidak dipakai karena seluruh kolom bernilai nol.

`jobs/run_forecast.py` menjalankan Holt-Winters (statsmodels) dengan baseline seasonal naive, memilih model lewat MAE backtest, lalu menulis `forecast_monthly.csv`, `forecast_metrics.json`, dan `forecast_monthly.png`. Forecast 2020 bersifat ilustratif.

`jobs/make_interactive_dashboard.py` merakit satu file HTML Plotly standalone dari CSV/JSON analitik dan GeoJSON district. Dashboard mengikuti alur Shneiderman (overview → zoom/filter → detail on-demand) dan menyematkan plotly.js inline agar dapat dibuka offline. Output: `output/figures/interactive_dashboard.html` dan `dashboard_validation.json`.

Semua job analitik hanya membaca hasil Spark/Iceberg dan tidak menulis ke HDFS. Metodologi lengkap ada di `docs/analytics-methods.md`.

## Peran Iceberg

Iceberg menyimpan metadata tabel, skema, partisi, snapshot, dan file manifest. Data fisik tetap berupa file Parquet di HDFS. Partisi memakai transform `years(event_date)` sehingga pemilihan partisi tidak bergantung pada nama kolom tambahan.

Hadoop catalog dipakai karena seluruh metadata dan warehouse berada di HDFS. Nama katalog adalah `iceberg`, database `nepal`, dan warehouse root `hdfs://namenode:9000/warehouse`; nama katalog sengaja dibedakan dari nama database agar identifier seperti `nepal.raw_events` tidak dianggap sebagai katalog `nepal`.

Tidak ada database katalog eksternal dan Iceberg tidak memakai Hive Metastore. Spark session catalog dijalankan `in-memory` agar tidak membuat Derby metastore di filesystem NTFS.

## Multi-Node

Ketiga service HDFS berjalan sebagai container terpisah pada network yang sama:

- `namenode` menyimpan metadata dan mengoordinasikan blok.
- `datanode1` dan `datanode2` menyimpan replica blok.
- Replication factor 2 memungkinkan pembuktian dua lokasi replica melalui `hdfs fsck`.

Ini adalah multi-node logis pada satu host. Jika tugas mengharuskan node fisik atau VM terpisah, arsitektur harus dipindahkan ke beberapa mesin dan konfigurasi alamat harus disesuaikan.

## Batasan Desain

- Tidak ada High Availability NameNode.
- Tidak ada YARN atau ResourceManager.
- Spark berjalan lokal di container, bukan cluster Spark multi-worker.
- Fokus proyek adalah integrasi HDFS, Iceberg, Parquet, dan Spark, bukan benchmarking performa.
