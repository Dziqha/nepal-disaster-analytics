# Materi Presentasi

## Slide 1 - Judul

**Analitik Data Historis Bencana Nepal dengan HDFS, Apache Spark, Apache Iceberg, dan Parquet**

- Nama: [isi nama]
- NIM: [isi NIM]
- Mata kuliah: Big Data
- Tanggal: [isi tanggal]

Catatan: sebutkan bahwa proyek berfokus pada integrasi penyimpanan terdistribusi, table format, dan analitik yang dapat diaudit.

## Slide 2 - Latar Belakang

**Masalah**

- Dataset mencatat landslide dan flood per district per tanggal.
- Data mentah memiliki banyak baris cuaca untuk satu kejadian.
- Diperlukan pipeline yang menyimpan data mentah, membersihkan duplikasi, dan menyajikan analitik yang jujur.

**Pertanyaan**

- Bagaimana komposisi event unik berdasarkan tipe, waktu, dan district?
- Bagaimana membuktikan bahwa data tersimpan terdistribusi dan tabel Iceberg dapat diaudit?

Catatan: hindari klaim risiko atau kausalitas sejak awal.

## Slide 3 - Kerangka Analitik dan Visualisasi

**Tujuh jenis analitik**

- Deskriptif: apa yang terjadi -> komposisi tipe, waktu, district.
- Spasial: di mana -> peta district dan provinsi.
- Diagnostik: mengapa (asosiasi) -> musiman dan suhu, non-kausal.
- Prediktif: apa yang mungkin terjadi -> Holt-Winters ilustratif.
- Preskriptif, real-time, teks: tidak diterapkan karena data tidak mendukung.

**Prinsip visualisasi**

- Cleveland & McGill: panjang/posisi untuk nilai kuantitatif; warna hanya penguat.
- Shneiderman: overview -> zoom/filter -> detail on-demand.
- Storytelling: judul sebagai kesimpulan, anotasi, garis acuan, catatan batas.

Catatan: detail lengkap ada di `docs/analytics-methods.md`.

## Slide 4 - Arsitektur

```text
CSV -> HDFS /data/raw
          |
          v
   Spark 3.5.9 (local[4])
          |
          v
 Iceberg Hadoop catalog "iceberg"
          |
          v
 HDFS /warehouse/nepal (Parquet + metadata)
```

- 1 NameNode + 2 DataNode Podman.
- Replication factor 2.
- Spark membaca CSV dari HDFS, menulis tabel Iceberg, dan menjalankan SQL analitik.
- Iceberg adalah table format; HDFS tetap menjadi penyimpanan fisik.

## Slide 5 - Dataset dan Kualitas

| Pemeriksaan | Hasil |
|---|---:|
| Baris mentah | 210.197 |
| Kolom | 12 |
| Rentang tanggal | 1982-01-01 s.d. 2019-12-31 |
| Baris positif | 2011-05-13 s.d. 2019-12-12 |
| Event unik | 2.365 |
| District dengan event | 77 |
| Baris identik | 3.888 |
| Kolom curah hujan | seluruhnya nol |

Catatan: baris mentah bukan jumlah kejadian. Satu event dapat muncul puluhan kali.

## Slide 6 - Pipeline

1. Upload CSV ke HDFS dan verifikasi checksum.
2. Buat database dan tabel Iceberg.
3. `ingest_raw.py`: baca CSV HDFS, parsing tanggal, tambah metadata, tulis `raw_events`.
4. `build_curated.py`: filter event positif, agregasi grain unik, tulis `curated_events`.
5. `run_analytics.py`: agregasi, CSV, JSON, dan figur.
6. `make_district_map.py`: join 77 district dengan GeoJSON, validasi, dan render peta.
7. `make_advanced_figures.py`: render 11 figure lanjutan dan validasi join district/provinsi.
8. `run_forecast.py`: Holt-Winters + baseline, backtest, dan forecast ilustratif.
9. `make_interactive_dashboard.py`: rakit dashboard Plotly satu file.
10. `generate_volume.py` + `ingest_volume.py` + `benchmark_volume.py` (opsional, `--with-volume`): replikasi 1x/10x/100x ke tabel terpisah.
11. `pytest`: validasi jumlah, duplikasi, tipe, rentang tanggal, diagnostik, forecast, snapshot, dan volume.

## Slide 7 - Desain Tabel Iceberg

**raw_events**

- 12 kolom asli + `event_date`, `source_file`, `ingested_at`.
- Menyimpan 210.197 baris untuk audit.

**curated_events**

- Grain `(event_date, district, event_type)`.
- Kolom: `landslide_occurred`, `flood_occurred`, `raw_row_count`, `ingested_at`.
- Menyimpan 2.365 event unik.

**raw_events_volume** (hanya saat `--with-volume`)

- 12 kolom asli + `replica_id`, `scale`, `source_file`, `ingested_at`.
- Partisi `scale` + `years(event_date)`; menyimpan 1x, 10x, dan 100x sekaligus.
- Terpisah agar tabel analitik tidak berubah.

Ketiganya memakai `format-version=2` dan Parquet; tabel analitik dipartisi
`years(event_date)`, tabel volume dipartisi `scale` + `years(event_date)`.

## Slide 8 - Hasil Komposisi dan Tahun

- Landslide: 1.276 event (53,95%).
- Flood: 1.089 event (46,05%).
- Total: 2.365 event.

| Tahun | Landslide | Flood | Total |
|---:|---:|---:|---:|
| 2011 | 108 | 232 | 340 |
| 2012 | 78 | 35 | 113 |
| 2013 | 88 | 234 | 322 |
| 2014 | 57 | 60 | 117 |
| 2015 | 53 | 11 | 64 |
| 2016 | 171 | 168 | 339 |
| 2017 | 142 | 152 | 294 |
| 2018 | 259 | 58 | 317 |
| 2019 | 320 | 139 | 459 |

Catatan: 2011 dan 2019 parsial.

## Slide 9 - Pola Bulanan dan District

**Bulan**

- Puncak event: Juli 895, Agustus 650, September 332.
- Terendah: November 4, Januari 6.

**District teratas**

- Sankhuwasabha 74 (57 landslide, 17 flood).
- Baglung 67 (56, 11).
- Nuwakot 64 (51, 13).
- Sindhupalchok 62 (41, 21).
- Jhapa 56 (1, 55).
- Kaski 56 (26, 30).

Catatan: ini komposisi deskriptif, bukan tingkat risiko.

## Slide 10 - Peta District

![Peta event per district](../output/figures/district_event_map.png)

- 77/77 district berhasil dicocokkan dengan batas LocalBoundaries.
- Warna menunjukkan jumlah event unik 2011-2019, bukan risiko.
- Peta pendukung memisahkan Landslide dan Flood.
- Sumber batas: Open Knowledge Nepal, LocalBoundaries, CC BY 4.0.

Catatan: dataset tidak memiliki koordinat kejadian, sehingga peta titik tidak dibuat.

## Slide 11 - Figure Lanjutan: Waktu dan District

![Heatmap tahun-bulan](../output/figures/year_month_heatmap.png)

![Pareto district](../output/figures/district_pareto.png)

- Heatmap tahun-bulan: puncak Juli 2019 sebanyak 240 event.
- Pareto: 20 district teratas menyumbang 974 event (41,2%).
- Scatter: 50 district dominan Landslide, 26 dominan Flood, 1 seri.
- Seri peta tahunan memakai skala warna yang sama.
- 2011 dan 2019 adalah tahun parsial.

## Slide 12 - Figure Lanjutan: Provinsi dan Kualitas

![Peta provinsi](../output/figures/province_event_map.png)

![Dashboard kualitas](../output/figures/data_quality_dashboard.png)

- Tujuh provinsi berhasil dicocokkan; total tetap 2.365 event.
- Koshi 525 dan Bagmati 518; Madhesh 169.
- 210.197 baris mentah, 36.842 baris positif unik, 2.365 event curated.
- 77/77 district memiliki event; curah hujan seluruhnya nol.
- Figure lain: dominasi, share Landslide, dan district aktif.

## Slide 13 - Diagnostik: Musiman dan Suhu

![Konsentrasi musiman per district](../output/figures/district_monsoon_share.png)

- 91,97% event terjadi Juni-September; Kaski, Morang, Dang 100%.
- Korelasi suhu mentah: Pearson 0,44 / Spearman 0,70.
- Setelah deseasonalisasi: Pearson -0,16 / Spearman -0,18 (didominasi musim).
- Asosiasi, bukan kausalitas; curah hujan tidak dipakai karena nol.

## Slide 14 - Forecast Ilustratif 2020

![Forecast bulanan](../output/figures/forecast_monthly.png)

- Holt-Winters vs seasonal naive, dipilih lewat MAE backtest.
- Terpilih `hw_add_damp`: rata-rata MAE 14,85 vs 18,41 baseline.
- Forecast 2020: sekitar 381 event, puncak Agustus (~106).
- Metrik MAE/RMSE/MASE/sMAPE; MAPE tidak dipakai karena ada bulan nol.
- Bersifat ilustratif, bukan prakiraan operasional.

## Slide 15 - Dashboard Interaktif

- `output/figures/interactive_dashboard.html`: Plotly satu file, offline, tanpa server.
- Alur Shneiderman: overview (KPI) → filter tipe/tahun → detail tabel.
- Memuat peta per district, heatmap, forecast, dan tabel 20 district.
- Tidak menambah klaim; meringkas analitik dan batas interpretasi yang sama.

## Slide 16 - Simulasi Volume 100x

- Dataset diperbesar lewat replikasi deterministik + kolom `replica_id`; 12 kolom asli tidak diubah.
- Tabel terpisah `iceberg.nepal.raw_events_volume` agar angka analitik asli tetap sah.

| Skala | Baris | CSV | Parquet | Ingest | Event unik |
|---:|---:|---:|---:|---:|---:|
| 1x | 210.197 | 16 MB | 1,64 MB | 11,4 s | 2.365 |
| 10x | 2.101.970 | 160 MB | 6,10 MB | 14,2 s | 2.365 |
| 100x | 21.019.700 | 1,62 GB | 48,94 MB | 48,3 s | 2.365 |

- Volume dan waktu ingest tumbuh sesuai skala; **hasil analitik tetap identik** setelah dedup.
- Waktu query relatif datar karena replika identik dikompresi sangat baik — bukti efisiensi, bukan kegagalan.
- Detail metode dan batasan: `docs/volume-scaling.md`.

## Slide 17 - Validasi dan Bukti

- `hdfs fsck /warehouse/nepal`: HEALTHY, 100% minimally replicated, replication 2.
- `SHOW TABLES IN iceberg.nepal`: `raw_events`, `curated_events`, `raw_events_volume`.
- Snapshot Iceberg tersedia untuk tabel inti.
- Peta dan figure lanjutan memakai 77/77 district, 7/7 provinsi, dan total 2.365 event.
- Diagnostik: `district_seasonality.csv` 77 district, total 2.365 event.
- Forecast dan dashboard lolos validasi (`forecast_metrics.json`, `dashboard_validation.json`).
- 16 pengujian pipeline lulus.
- Bukti: `output/evidence/`, `output/analytics/`, `output/figures/`.
- Panduan demo terperinci: `docs/demo-script.md`.

## Slide 18 - Batasan dan Kesimpulan

**Kesimpulan**

- Pipeline HDFS-Spark-Iceberg-Parquet berhasil dijalankan.
- Data mentah dan data curated dipisahkan secara jelas.
- Analitik mencakup deskriptif, spasial, diagnostik, dan prediktif ilustratif.
- Peta choropleth, 11 figure lanjutan, dan dashboard interaktif berhasil dibuat.
- Volume tersimulasi hingga 100x (21 juta baris) tanpa mengubah hasil analitik.

**Batasan**

- Tidak ada klaim risiko, kerentanan, atau kausalitas cuaca.
- Diagnostik suhu asosiatif dan non-kausal; forecast bersifat ilustratif.
- Tidak ada tren 1982-2010 karena data positif mulai 2011.
- Tidak ada peta titik karena tidak ada koordinat.
- Batas district dan provinsi berasal dari LocalBoundaries yang diturunkan dari local level, bukan survei resmi.
- Multi-node adalah multi-container pada satu host.
- Replika volume adalah data sintetis; pertumbuhan query teredam kompresi.

## Slide 19 - Demonstrasi Eksperimen

**Jalannya eksperimen (penekanan pada pemrosesan data)**

| Tahap | Proses | Baris | Bukti |
|---|---|---:|---|
| 1 | CSV masuk HDFS, checksum diverifikasi | 210.197 | `hdfs fsck`, `Live_repl=2` |
| 2 | Spark parsing tanggal + metadata → `raw_events` | 210.197 | Iceberg snapshot |
| 3 | Filter `event_occurred=1` | 40.716 | query live |
| 4 | Dedup grain `(event_date, district, event_type)` → `curated_events` | **2.365** | query live |
| 5 | Replikasi 1x/10x/100x → `raw_events_volume` | 23.331.867 | partisi `scale=` |

Inti pemrosesan: **40.716 baris positif = 2.365 kejadian nyata**, rata-rata 17,2 baris per kejadian. Tanpa dedup, setiap angka analitik membengkak 17 kali.

**Hasil eksperimen**

| Skala | Baris | CSV | Parquet | Ingest | Event unik |
|---:|---:|---:|---:|---:|---:|
| 1x | 210.197 | 16 MB | 1,64 MB | 11,4 s | 2.365 |
| 10x | 2.101.970 | 160 MB | 6,10 MB | 14,2 s | 2.365 |
| 100x | 21.019.700 | 1,62 GB | 48,94 MB | 48,3 s | 2.365 |

**Temuan**

1. Dedup adalah pekerjaan utama: 17,2 baris per kejadian.
2. Musiman sangat kuat: 91,97% event terjadi Juni-September.
3. Asosiasi suhu menipu tanpa deseasonalisasi: Pearson mentah 0,44 → -0,16 setelah musim dikeluarkan.

Live demo satu perintah, ±38 detik:

```bash
./scripts/22_demo.sh --start --open
```

Script mencetak tujuh bagian bukti berurutan dan menulis ringkasan temuan + kesimpulan ke `output/demo_summary.md`. Naskah yang diucapkan per bagian ada di `docs/demo-script.md`.

## Slide 20 - Penutup

Satu perintah untuk mereproduksi seluruh pipeline:

```bash
./scripts/run_all.sh --with-volume
```

Terima kasih.
