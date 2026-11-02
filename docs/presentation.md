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

## Slide 3 - Arsitektur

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

## Slide 4 - Dataset dan Kualitas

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

## Slide 5 - Pipeline

1. Upload CSV ke HDFS dan verifikasi checksum.
2. Buat database dan tabel Iceberg.
3. `ingest_raw.py`: baca CSV HDFS, parsing tanggal, tambah metadata, tulis `raw_events`.
4. `build_curated.py`: filter event positif, agregasi grain unik, tulis `curated_events`.
5. `run_analytics.py`: agregasi, CSV, JSON, dan figur.
6. `make_district_map.py`: join 77 district dengan GeoJSON, validasi, dan render peta.
7. `make_advanced_figures.py`: render 10 figure lanjutan dan validasi join district/provinsi.
8. `pytest`: validasi jumlah, duplikasi, tipe, rentang tanggal, dan snapshot.

## Slide 6 - Desain Tabel Iceberg

**raw_events**

- 12 kolom asli + `event_date`, `source_file`, `ingested_at`.
- Menyimpan 210.197 baris untuk audit.

**curated_events**

- Grain `(event_date, district, event_type)`.
- Kolom: `landslide_occurred`, `flood_occurred`, `raw_row_count`, `ingested_at`.
- Menyimpan 2.365 event unik.

Keduanya memakai `format-version=2`, Parquet, dan partisi `years(event_date)`.

## Slide 7 - Hasil Komposisi dan Tahun

- Landslide: 1.276 event (53,96%).
- Flood: 1.089 event (46,04%).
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

## Slide 8 - Pola Bulanan dan District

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

## Slide 9 - Peta District

![Peta event per district](../output/figures/district_event_map.png)

- 77/77 district berhasil dicocokkan dengan batas LocalBoundaries.
- Warna menunjukkan jumlah event unik 2011-2019, bukan risiko.
- Peta pendukung memisahkan Landslide dan Flood.
- Sumber batas: Open Knowledge Nepal, LocalBoundaries, CC BY 4.0.

Catatan: dataset tidak memiliki koordinat kejadian, sehingga peta titik tidak dibuat.

## Slide 10 - Figure Lanjutan: Waktu dan District

![Heatmap tahun-bulan](../output/figures/year_month_heatmap.png)

![Pareto district](../output/figures/district_pareto.png)

- Heatmap tahun-bulan: puncak Juli 2019 sebanyak 240 event.
- Pareto: 20 district teratas menyumbang 974 event (41,2%).
- Scatter: 50 district dominan Landslide, 26 dominan Flood, 1 seri.
- Seri peta tahunan memakai skala warna yang sama.
- 2011 dan 2019 adalah tahun parsial.

## Slide 11 - Figure Lanjutan: Provinsi dan Kualitas

![Peta provinsi](../output/figures/province_event_map.png)

![Dashboard kualitas](../output/figures/data_quality_dashboard.png)

- Tujuh provinsi berhasil dicocokkan; total tetap 2.365 event.
- Koshi 525 dan Bagmati 518; Madhesh 169.
- 210.197 baris mentah, 36.842 baris positif unik, 2.365 event curated.
- 77/77 district memiliki event; curah hujan seluruhnya nol.
- Figure lain: dominasi, share Landslide, dan district aktif.

## Slide 12 - Validasi dan Bukti

- `hdfs fsck /warehouse/nepal`: HEALTHY, 100% minimally replicated, replication 2.
- `SHOW TABLES IN iceberg.nepal`: `raw_events`, `curated_events`.
- Snapshot Iceberg tersedia untuk kedua tabel.
- Peta dan figure lanjutan memakai 77/77 district, 7/7 provinsi, dan total 2.365 event.
- 10 pengujian pipeline lulus.
- Bukti: `output/evidence/`, `output/analytics/`, `output/figures/`.

## Slide 13 - Batasan dan Kesimpulan

**Kesimpulan**

- Pipeline HDFS-Spark-Iceberg-Parquet berhasil dijalankan.
- Data mentah dan data curated dipisahkan secara jelas.
- Analitik menunjukkan komposisi tipe, pola waktu, dan district.
- Peta choropleth district/provinsi dan 10 figure lanjutan berhasil dibuat.

**Batasan**

- Tidak ada klaim risiko, kerentanan, atau kausalitas cuaca.
- Tidak ada tren 1982-2010 karena data positif mulai 2011.
- Tidak ada peta titik karena tidak ada koordinat.
- Batas district dan provinsi berasal dari LocalBoundaries yang diturunkan dari local level, bukan survei resmi.
- Multi-node adalah multi-container pada satu host.

## Slide 14 - Demo dan Penutup

Demo satu perintah:

```bash
./scripts/run_all.sh
```

Opsional, hentikan cluster setelah selesai:

```bash
./scripts/run_all.sh --stop
```

Terima kasih.
