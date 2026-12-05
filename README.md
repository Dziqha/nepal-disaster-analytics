# Nepal Disaster Analytics dengan HDFS, Spark, dan Apache Iceberg

Proyek Big Data untuk mengolah *Nepal Landslide and Flood Historical Data* menggunakan HDFS multi-node, Apache Spark, Apache Iceberg, dan Parquet. Hasil akhir berupa tabel Iceberg, analitik deskriptif-spasial-diagnostik, forecast ilustratif, peta choropleth district/provinsi, dashboard interaktif Plotly, dashboard kualitas data, dan bukti eksekusi.

## Arsitektur

- **HDFS**: 1 NameNode + 2 DataNode dalam container Podman, replication factor 2.
- **Spark**: PySpark 3.5.9 di container terpisah, mode `local[4]`.
- **Iceberg**: Hadoop catalog `iceberg`, database `nepal`, warehouse `hdfs://namenode:9000/warehouse`.
- **Parquet**: format file data untuk tabel Iceberg.
- **Penyimpanan runtime**: `$HOME/.local/share/nepal-bigdata` (btrfs), bukan direktori proyek yang berada di NTFS.

Iceberg adalah *table format*, bukan pengganti HDFS. HDFS menyimpan data, Spark melakukan komputasi, Iceberg mengelola tabel dan metadata, dan Parquet menyimpan file kolumnar di dalam tabel.

Nama katalog `iceberg` sengaja dibedakan dari nama database `nepal`. Jika keduanya sama, Spark dapat membaca `nepal.raw_events` sebagai katalog `nepal` dengan namespace kosong dan menghasilkan error `Can not create a Path from an empty string`.

## Prasyarat

- Linux dengan Podman dan `podman-compose`.
- Python 3 dan `curl` untuk script pemeriksaan serta unduhan GeoJSON.
- Akun Kaggle atau akses ke halaman dataset untuk mengunduh CSV.
- Koneksi internet satu kali untuk mengunduh dataset dan batas district/provinsi.
- Ruang kosong minimal 10 GB untuk image, volume HDFS, dan output.
- Dataset CSV tidak disertakan di repository; lihat bagian Sumber Dataset.
- Dataset asli diletakkan di root proyek dan tidak boleh diubah.

## Eksekusi Satu Perintah

Letakkan `Nepal Landslide and Flood Historical Data.csv` di root proyek, lalu jalankan dari root proyek:

```bash
./scripts/run_all.sh
```

Wrapper akan menyiapkan salinan data, menyalakan cluster bila perlu, menjalankan seluruh pipeline sampai peta, figure lanjutan, dan bukti, lalu membiarkan cluster tetap hidup. Gunakan `--stop` untuk menghentikan cluster setelah selesai:

```bash
./scripts/run_all.sh --stop
```

Wrapper tidak pernah menjalankan `04_format_hdfs.sh`. Jika NameNode belum diformat, wrapper berhenti dan meminta format satu kali.

Untuk ikut menjalankan simulasi volume 1x/10x/100x (menambah ~2-3 menit dan ~60 MB di HDFS):

```bash
./scripts/run_all.sh --with-volume
```

Simulasi volume memakai tabel terpisah `raw_events_volume` dan tidak mengubah angka analitik. Detail ada di `docs/volume-scaling.md`.

## Urutan Manual

Persiapan awal dan pembuatan image:

```bash
./scripts/00_check_env.sh
./scripts/01_prepare_runtime.sh
./scripts/02_prepare_data.sh
./scripts/03_build_images.sh
./scripts/04_format_hdfs.sh
```

Pipeline utama:

```bash
./scripts/05_start_cluster.sh
./scripts/08_upload_raw.sh
./scripts/09_verify_hdfs.sh
./scripts/10_create_tables.sh
./scripts/11_ingest_raw.sh
./scripts/12_build_curated.sh
./scripts/13_run_analytics.sh
./scripts/16_download_boundaries.sh
./scripts/17_make_map.sh
./scripts/18_make_advanced_figures.sh
./scripts/19_run_forecast.sh
./scripts/20_make_interactive_dashboard.sh
./scripts/14_run_tests.sh
./scripts/15_collect_evidence.sh
./scripts/23_build_report_docx.py   # laporan Word (butuh .venv + python-docx)
```

Perintah operasional:

```bash
./scripts/22_demo.sh --start --open   # demo satu perintah, menulis output/demo_summary.md
./scripts/07_status.sh
./scripts/06_stop_cluster.sh
```

`04_format_hdfs.sh` hanya boleh dijalankan sekali. Script menolak format ulang jika `VERSION` sudah ada atau direktori NameNode tidak kosong.

## Struktur Direktori

```text
containers/        image dan konfigurasi Hadoop/Spark
data/raw/          salinan dataset (dibuat script; tidak di-commit)
data/external/     metadata sumber dan GeoJSON (GeoJSON diunduh script; tidak di-commit)
docs/              arsitektur, kualitas data, metode analitik, hasil, simulasi volume, materi presentasi, dan laporan Word
jobs/              job PySpark ingestion, curated, analitik, diagnostik, forecast, peta, figure lanjutan, dan dashboard interaktif
scripts/           otomasi pemeriksaan, build, HDFS, pipeline, peta, figure, forecast, dashboard, laporan, dan verifikasi
sql/               DDL Iceberg
tests/             pengujian integritas dan hasil
output/            figur yang di-commit; analitik, bukti, dan log dibuat lokal
```

## Dataset

### Sumber dan Lisensi

- Nama: *Nepal Landslide and Flood Historical Data*
- Sumber: https://www.kaggle.com/datasets/anittharu/nepal-landslide-and-flood-historical-data
- Penulis: Anit Tharu
- Lisensi: halaman Kaggle mencantumkan **CC BY-NC-SA 4.0**, sedangkan deskripsi menyebut CC BY-SA 4.0. Gunakan ketentuan yang lebih ketat sampai statusnya dikonfirmasi.
- File: `Nepal Landslide and Flood Historical Data.csv`
- SHA-256: `a7d4ac25da906c372f93ce75be57d830bfb2003a7eadfcc4be7d274dd0015b5a`
- Dataset CSV tidak disertakan di repository. Unduh dari Kaggle, simpan dengan nama persis seperti di atas di root proyek, lalu verifikasi checksum.
- GeoJSON batas district dan provinsi juga tidak disertakan; `scripts/16_download_boundaries.sh` mengunduh dan memverifikasi checksum.
- Atribusi lengkap ada di `THIRD_PARTY_NOTICES.md`.

Karakteristik data:

- 210.197 baris data, 12 kolom.
- Rentang tanggal 1982-01-01 sampai 2019-12-31.
- Baris positif hanya tersedia 2011-05-13 sampai 2019-12-12.
- 2.365 event unik pada grain `(event_date, district, event_type)`.
- `rainfall_*` dan `precipitation` seluruhnya nol sehingga tidak digunakan; `t2m`/`temp_7day_avg` terisi dan dipakai hanya untuk diagnostik asosiatif non-kausal.
- Peta memakai GeoJSON 77 district dan 7 provinsi dari LocalBoundaries/Open Knowledge Nepal, lisensi CC BY 4.0. Detail sumber dan checksum ada di `data/external/README.md`.
- Detail audit ada di `docs/data-quality.md`.

## Hasil

- 210.197 baris mentah tersimpan di `raw_events`.
- 2.365 event unik tersimpan di `curated_events`: 1.276 Landslide dan 1.089 Flood.
- 77 district memiliki event positif pada 2011-2019.
- Ringkasan, tabel, dan interpretasi ada di `docs/results.md`.
- Metodologi analitik (tujuh jenis analitik dan prinsip visualisasi) ada di `docs/analytics-methods.md`.
- CSV analitik dan `summary.json` dihasilkan di `output/analytics/` (tidak di-commit).
- Diagnostik non-kausal: `district_seasonality.csv`, `temperature_monthly.csv`, dan `temperature_association.json`.
- Forecast ilustratif Holt-Winters: `forecast_monthly.csv`, `forecast_metrics.json`, dan `output/figures/forecast_monthly.png`.
- Peta total ada di `output/figures/district_event_map.png`.
- Peta Landslide/Flood ada di `output/figures/district_event_map_by_type.png`.
- 11 figure lanjutan mencakup heatmap tahun-bulan, heatmap district-tahun, Pareto, scatter, seri peta tahunan, peta provinsi, peta dominasi, peta share, district aktif, konsentrasi musiman, dan dashboard kualitas. Figure di `output/figures/` di-commit untuk dokumentasi.
- Dashboard interaktif Plotly satu file ada di `output/figures/interactive_dashboard.html` (dapat dibuka offline tanpa server).
- Simulasi volume 100x: 21.019.700 baris (1,62 GB CSV), ingest 48,3 s, dan dedup tetap 2.365 event. Metode dan batasan ada di `docs/volume-scaling.md`.
- Validasi join batas dan event dihasilkan di `output/analytics/district_map_validation.json`, `advanced_figures_validation.json`, dan `dashboard_validation.json` (tidak di-commit).
- Bukti HDFS, Iceberg, pytest, peta, figure lanjutan, forecast, dan dashboard dihasilkan di `output/evidence/` (tidak di-commit).
- Materi presentasi ada di `docs/presentation.md` (20 slide).
- Panduan live demo ada di `docs/demo-script.md`; jalankan `./scripts/22_demo.sh --start --open` (satu perintah, ±38 detik, menulis `output/demo_summary.md`).
- Pemilihan dataset dan kesesuaian kriteria ada di `docs/dataset-selection.md`.
- Laporan eksperimen tersedia sebagai `docs/laporan-eksperimen.docx` (Word, A4, Times New Roman 12, spasi 1,5) dan sumber teksnya `docs/laporan-eksperimen.md`. Dibangun dengan `scripts/23_build_report_docx.py`, yang membaca angka langsung dari `output/analytics/*.json` sehingga tidak ada angka yang diketik manual. Cara membangun ulang dan daftar placeholder ada di `docs/report-build.md`.
- Seluruh 19 pengujian pipeline lulus.

## Lisensi dan Atribusi

- Dataset CSV tidak disertakan. Sumber, lisensi, dan checksum ada di bagian Sumber Dataset serta `THIRD_PARTY_NOTICES.md`.
- GeoJSON batas berasal dari Open Knowledge Nepal, *LocalBoundaries of Nepal*, CC BY 4.0. Atribusi juga tercantum di footer peta dan `data/external/README.md`.
- Figure di `output/figures/` adalah visualisasi turunan dari dataset dan disertakan untuk dokumentasi akademik. Jangan menggunakannya untuk klaim risiko atau tujuan komersial tanpa memeriksa lisensi dataset.

## Batasan

- Multi-node direalisasikan sebagai tiga container HDFS pada satu laptop, bukan tiga mesin fisik.
- Tidak menggunakan YARN, Hive Metastore, atau cluster Spark terpisah. Spark session catalog berjalan `in-memory`; metadata tabel dikelola Iceberg di HDFS.
- Peta adalah choropleth district dan provinsi, bukan peta titik. Dataset tidak memiliki koordinat kejadian.
- Batas district dan provinsi berasal dari LocalBoundaries yang diturunkan dari batas local level, bukan survei batas resmi.
- Analitik, peta, dan figure lanjutan tidak digunakan untuk klaim risiko, kausalitas, atau tren jangka panjang.
- Seluruh port host diikat ke `127.0.0.1`; cluster hanya untuk penggunaan lokal.
