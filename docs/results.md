# Hasil Analitik

## Ringkasan

Pipeline berhasil menjalankan HDFS multi-node, Spark 3.5.9, Iceberg 1.10.2, dan Parquet. Tabel `iceberg.nepal.raw_events` menyimpan seluruh 210.197 baris mentah, sedangkan `iceberg.nepal.curated_events` menyimpan 2.365 event unik pada grain `(event_date, district, event_type)`.

| Indikator | Nilai |
|---|---:|
| Baris mentah | 210.197 |
| Baris positif mentah | 40.716 |
| Baris mentah unik | 206.309 |
| Duplikasi baris mentah | 3.888 |
| Baris positif unik | 36.842 |
| Duplikasi baris positif | 3.874 |
| Event curated | 2.365 |
| Event Landslide | 1.276 |
| Event Flood | 1.089 |
| District dengan event positif | 77 |

## Kualitas dan Deduplikasi

Satu kejadian dapat direpresentasikan oleh banyak baris karena setiap baris membawa observasi cuaca. Karena itu, hitungan baris mentah tidak boleh disebut sebagai jumlah kejadian.

- `raw_events` mempertahankan seluruh baris untuk audit.
- `curated_events` memakai filter `event_occurred = 1`, lalu agregasi `MAX` untuk flag tipe dan `COUNT(*)` sebagai `raw_row_count`.
- Jumlah `raw_row_count` pada tabel curated sama dengan 40.716 baris positif mentah.
- Tidak ada duplikasi kunci `(event_date, district, event_type)` pada tabel curated.
- `precipitation` dan seluruh kolom `rainfall_*` bernilai nol pada semua baris; kolom tersebut tidak dipakai untuk analitik.

## Komposisi Event

| Tipe | Event | Persentase |
|---|---:|---:|
| Landslide | 1.276 | 53,95% |
| Flood | 1.089 | 46,05% |
| Total | 2.365 | 100% |

![Event per tipe](../output/figures/events_by_type.png)

## Event per Tahun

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

2011 dan 2019 adalah tahun parsial: data positif dimulai 2011-05-13 dan berakhir 2019-12-12. Angka tahunan tidak boleh dipakai sebagai klaim tren jangka panjang.

![Event per tahun](../output/figures/events_by_year.png)

## Pola Bulanan

| Bulan | Event |
|---:|---:|
| Januari | 6 |
| Februari | 11 |
| Maret | 14 |
| April | 32 |
| Mei | 75 |
| Juni | 298 |
| Juli | 895 |
| Agustus | 650 |
| September | 332 |
| Oktober | 39 |
| November | 4 |
| Desember | 9 |

Event terkonsentrasi pada Juni-September, dengan puncak Juli. Ini adalah pola deskriptif pada dataset, bukan bukti kausalitas cuaca.

![Event per bulan](../output/figures/events_by_month.png)

## District dengan Event Terbanyak

| District | Landslide | Flood | Total |
|---|---:|---:|---:|
| sankhuwasabha | 57 | 17 | 74 |
| baglung | 56 | 11 | 67 |
| nuwakot | 51 | 13 | 64 |
| sindhupalchok | 41 | 21 | 62 |
| jhapa | 1 | 55 | 56 |
| kaski | 26 | 30 | 56 |
| taplejung | 43 | 7 | 50 |
| kathmandu | 19 | 28 | 47 |
| morang | 2 | 44 | 46 |
| ilam | 33 | 12 | 45 |

Komposisi district berbeda: Jhapa dan Morang didominasi Flood, sedangkan Sankhuwasabha, Baglung, dan Taplejung didominasi Landslide. Ini tidak dapat ditafsirkan sebagai tingkat risiko tanpa data paparan, populasi, dan kerentanan.

![District teratas](../output/figures/top_districts.png)

## Peta District

Peta berikut memakai 77 polygon district dari LocalBoundaries/Open Knowledge Nepal. Seluruh 77 district pada data event berhasil dicocokkan setelah normalisasi nama. Validasi join, checksum, dan jumlah event ada di `output/analytics/district_map_validation.json`.

![Peta event per district](../output/figures/district_event_map.png)

Peta kedua memisahkan komposisi Landslide dan Flood. Perbedaan warna menunjukkan jumlah event unik pada dataset, bukan tingkat risiko atau kerentanan.

![Peta Landslide dan Flood per district](../output/figures/district_event_map_by_type.png)

Batas district berasal dari LocalBoundaries yang diturunkan dari batas local level. Sumber: Open Knowledge Nepal, *LocalBoundaries of Nepal*, CC BY 4.0, https://localboundries.oknp.org, diakses 2026-10-27.

## Heatmap Tahun-Bulan

Heatmap memperlihatkan konsentrasi event pada Juni-September. Puncak bulanan tetap Juli (895 event), dengan Juli 2019 sebagai sel tertinggi (240 event). Sel kosong berarti tidak ada event pada bulan tersebut, bukan nilai yang hilang.

![Heatmap tahun-bulan](../output/figures/year_month_heatmap.png)

## District per Tahun dan Pareto

Dua puluh district teratas menyumbang 974 dari 2.365 event, atau 41,2%. Sisanya tersebar pada 57 district lain. Heatmap district-tahun membantu melihat bahwa kontribusi district berubah antar tahun; Sankhuwasabha, misalnya, memiliki 29 event pada 2019.

![Heatmap district-tahun](../output/figures/district_year_heatmap.png)

![Pareto district](../output/figures/district_pareto.png)

Kurva Pareto bersifat deskriptif dan tidak menunjukkan prioritas risiko. District dengan event banyak belum tentu memiliki risiko lebih tinggi tanpa data paparan dan kerentanan.

## Landslide vs Flood per District

Scatter membandingkan jumlah event Landslide dan Flood pada setiap district. Sebanyak 50 district didominasi Landslide, 26 didominasi Flood, dan 1 district memiliki jumlah sama. Tujuh district tidak memiliki event Landslide pada dataset ini.

![Scatter Landslide-Flood](../output/figures/landslide_flood_scatter.png)

Jhapa adalah contoh ekstrem komposisi Flood (55 Flood, 1 Landslide), sedangkan Sankhuwasabha didominasi Landslide (57 Landslide, 17 Flood). Perbedaan ini adalah komposisi event historis, bukan tingkat bahaya.

## Seri Peta Tahunan dan Provinsi

Seri peta tahunan memakai skala warna yang sama untuk membandingkan pola antar tahun. Tahun 2015 mencatat event paling sedikit (64 event, 40 district aktif), sedangkan 2019 mencatat event terbanyak (459 event, 73 district aktif); kedua tahun tetap harus dibaca dengan catatan periode parsial.

![Peta district per tahun](../output/figures/district_event_map_by_year.png)

Peta provinsi mengagregasi event district ke tujuh provinsi: Koshi 525, Bagmati 518, Gandaki 388, Lumbini 323, Karnali 235, Sudurpashchim 207, dan Madhesh 169. Totalnya tetap 2.365 event. Batas provinsi berasal dari sumber LocalBoundaries yang sama (CC BY 4.0).

![Peta event per provinsi](../output/figures/province_event_map.png)

## Dominasi dan Share Landslide

Peta dominasi membagi district menjadi tiga kategori: 50 district dominan Landslide, 26 dominan Flood, dan 1 seri. Peta share menempatkan komposisi Landslide pada skala 0-100%; warna merah menunjukkan komposisi Flood yang lebih besar dan biru menunjukkan Landslide yang lebih besar.

![Peta tipe event dominan](../output/figures/district_dominant_type_map.png)

![Peta share Landslide](../output/figures/district_landslide_share_map.png)

Pola visual memperlihatkan kecenderungan Flood dominan di banyak district selatan (Terai) dan Landslide dominan di district utara. Ini adalah pola dataset, bukan generalisasi risiko seluruh Nepal.

## District Aktif per Tahun

Jumlah district yang memiliki setidaknya satu event berkisar 40-73 per tahun. Nilai terendah terjadi pada 2015 (40 district, 64 event), sedangkan nilai tertinggi pada 2019 (73 district, 459 event). Data 2011 dan 2019 bersifat parsial.

![District aktif per tahun](../output/figures/active_districts_by_year.png)

## Diagnostik: Konsentrasi Musiman per District

Analitik diagnostik di proyek ini mencari asosiasi, bukan sebab-akibat. Untuk setiap district dihitung share event Juni-September dan bulan puncaknya (`output/analytics/district_seasonality.csv`). Secara agregat, 2.175 dari 2.365 event (91,97%) terjadi pada Juni-September.

![Konsentrasi musiman per district](../output/figures/district_monsoon_share.png)

Temuan: district dengan event terbanyak juga paling musiman. Kaski, Morang, dan Dang mencapai 100% event pada Juni-September, sedangkan Mustang (73,68%) dan Dolpa (76,92%) paling rendah. Ini pola deskriptif pelaporan, bukan klaim mekanisme.

## Diagnostik: Asosiasi Suhu (Non-Kausal)

Curah hujan tidak dapat dipakai karena seluruh kolom `rainfall_*` dan `precipitation` bernilai nol. Satu-satunya variabel cuaca yang tersedia adalah suhu (`t2m`). Korelasi dihitung dalam dua bentuk untuk memisahkan efek musim.

| Bentuk | Pearson | Spearman |
|---|---:|---:|
| Mentah (raw) | 0,4385 | 0,6998 |
| Deseasonalisasi | -0,1581 | -0,1758 |

Korelasi mentah positif kuat karena suhu dan event sama-sama mengikuti siklus musiman. Setelah pola bulanan dikeluarkan, hubungannya melemah dan berubah tanda. Artinya asosiasi yang terlihat didominasi musim, bukan efek suhu yang berdiri sendiri.

![Suhu dan event](../output/figures/temperature_vs_events.png)

Angka lengkap dan batasan ada di `output/analytics/temperature_association.json`. Ini **asosiasi, bukan kausalitas**: suhu pada dataset adalah observasi cuaca per baris yang duplikatif, tanpa kontrol paparan atau pelaporan.

## Forecast Ilustratif 2020

Prediksi memakai Holt-Winters Exponential Smoothing (statsmodels) dengan baseline seasonal naive, dibandingkan lewat backtest.

| Backtest | seasonal naive MAE | hw_add_nodamp MAE | hw_add_damp MAE |
|---|---:|---:|---:|
| 2018 (test 12 bulan) | 15,92 | 10,00 | 9,03 |
| 2019 (test 11 bulan) | 20,91 | 21,37 | 20,67 |
| Rata-rata | 18,41 | 15,69 | 14,85 |

Model terpilih adalah **hw_add_damp** (tren aditif teredam, musiman aditif) karena rata-rata MAE backtest terendah (14,85). Metrik memakai MAE, RMSE, MASE, dan sMAPE; MAPE tidak dipakai karena seri mengandung bulan bernilai nol.

![Forecast bulanan](../output/figures/forecast_monthly.png)

Forecast 2020 memberikan total ilustratif sekitar 381 event dengan puncak Agustus (~106 event). Angka ini **ilustrasi metode, bukan prakiraan operasional**: seri latih hanya 95 bulan, data bergantung peristiwa pelaporan besar, dan 2019 adalah tahun parsial. Detail di `output/analytics/forecast_metrics.json`.

## Dashboard Interaktif

`output/figures/interactive_dashboard.html` adalah dashboard Plotly satu file (~6,5 MB) yang dapat dibuka langsung tanpa server. Alurnya mengikuti Shneiderman: KPI sebagai overview, filter tipe dan tahun untuk zoom, serta tabel district untuk detail on-demand. Dashboard memuat ringkasan bulanan/tahunan, peta per district, heatmap tahun-bulan, district teratas, forecast, dan tabel detail 20 district.

Dashboard tidak menambah sumber data baru; seluruhnya membaca CSV/JSON di `output/analytics/`. Batas interpretasi dicantumkan di footer: angka adalah komposisi historis, bukan tingkat risiko.

## Dashboard Kualitas Data

Dashboard merangkum perbedaan grain dan kualitas data: 210.197 baris mentah, 40.716 baris positif, 36.842 baris positif unik, dan 2.365 event curated. Duplikasi baris mentah 3.888 dan duplikasi baris positif 3.874; seluruh 4 kolom rainfall bernilai nol. Cakupan district adalah 77/77.

![Dashboard kualitas data](../output/figures/data_quality_dashboard.png)

Angka baris mentah tidak boleh disebut jumlah kejadian karena satu event dapat diwakili banyak baris observasi cuaca. Validasi join dan jumlah event untuk seluruh figure lanjutan ada di `output/analytics/advanced_figures_validation.json`.

## Simulasi Volume 100x

Dataset diperbesar lewat replikasi deterministik dengan kolom tambahan `replica_id` (nilai 12 kolom asli tidak diubah). Hasil masuk ke tabel terpisah `iceberg.nepal.raw_events_volume`, sehingga angka analitik pada dokumen ini tetap bersumber dari data asli.

| Skala | Baris | CSV | Parquet HDFS | Waktu ingest | Event unik (dedup) |
|---:|---:|---:|---:|---:|---:|
| 1x | 210.197 | 16,0 MB | 1,6 MB | 11,3 s | 2.365 |
| 10x | 2.101.970 | 160 MB | 6,1 MB | 14,7 s | 2.365 |
| 100x | 21.019.700 | 1,62 GB | 48,94 MB | 48,3 s | 2.365 |

**Kesimpulan:** volume tumbuh 100x secara linear pada jumlah baris, ukuran CSV, dan waktu ingest, sementara hasil analitik tetap identik setelah dedup (2.365 event, 77 district). Ini membuktikan pipeline idempoten dan tahan terhadap pembesaran input.

Waktu query agregasi sengaja tidak dipakai sebagai klaim skalabilitas: karena replika identik, Parquet+zstd memampatkan data hingga 2,3 byte/baris sehingga query 100x hampir sama cepat dengan 1x. Detail metode dan batasan ada di `docs/volume-scaling.md`.

## Bukti Teknis

- HDFS memiliki 2 DataNode hidup dan replication factor 2.
- `hdfs fsck /warehouse/nepal` melaporkan `Status: HEALTHY`, 100% minimally replicated, dan 0 missing/corrupt block.
- Warehouse Iceberg berada di `hdfs://namenode:9000/warehouse/nepal`.
- Tabel memakai `format-version=2`, `write.format.default=parquet`, dan partisi `years(event_date)`.
- Snapshot Iceberg tersedia untuk `raw_events` dan `curated_events`.
- Peta district memakai 77/77 batas yang cocok dan total 2.365 event.
- Figure lanjutan memakai 77/77 district dan 7/7 provinsi; total year-month, district-year, dan province semuanya 2.365 event.
- Diagnostik musiman: `district_seasonality.csv` mencakup 77 district dan total 2.365 event; share Juni-September 91,97%.
- Forecast: Holt-Winters terpilih lewat backtest 2018 dan 2019; artefak di `forecast_monthly.csv` dan `forecast_metrics.json`.
- Dashboard interaktif tervalidasi: 77 district, total 2.365 event; `dashboard_validation.json`.
- Simulasi volume 100x: 21.019.700 baris, 1,62 GB CSV, ingest 48,3 s, dan dedup tetap 2.365 event; `volume_benchmark.json`.
- Seluruh 16 pengujian pipeline lulus.

Bukti rinci ada di `output/evidence/`, termasuk laporan HDFS, daftar tabel, snapshot, checksum, log pytest, log forecast, log dashboard, dan log figure lanjutan.

## Batasan Interpretasi

- Tidak ada analitik risiko, kerentanan, atau kausalitas cuaca.
- Tidak ada klaim tren 1982-2010 karena baris positif hanya tersedia mulai 2011.
- Tidak ada peta titik karena dataset tidak memiliki koordinat.
- Peta memakai batas district dan provinsi dari LocalBoundaries yang diturunkan dari local level, bukan survei batas resmi.
- Figure lanjutan tidak boleh dipakai untuk klaim risiko, kerentanan, atau kausalitas cuaca.
- Diagnostik suhu bersifat asosiatif dan non-kausal; korelasi mentah didominasi musim.
- Forecast 2020 bersifat ilustratif karena seri latih pendek dan pelaporan bergantung peristiwa besar.
- Dashboard interaktif meringkas analitik yang sama dan tidak menambah klaim baru.
- Multi-node adalah multi-container pada satu host, bukan tiga mesin fisik.
