# Metode Analitik dan Prinsip Visualisasi

Dokumen ini memetakan penguatan analitik pada proyek ke kerangka **tujuh jenis analitik** dan ke **prinsip desain visual** yang dipakai untuk seluruh figure dan dashboard. Tujuannya agar setiap output punya dasar metodologis yang eksplisit dan tidak melampaui bukti yang tersedia.

## Peta Tujuh Jenis Analitik

| # | Jenis analitik | Pertanyaan inti | Status di proyek | Artefak |
|---|---|---|---|---|
| 1 | Deskriptif | Apa yang terjadi? | Diterapkan | `events_by_type/year/month/district.csv`, `events_by_*` PNG |
| 2 | Spasial | Di mana? | Diterapkan | `district_event_map*.png`, `province_event_map.png`, choropleth dashboard |
| 3 | Diagnostik | Mengapa? (asosiasi, bukan kausal) | Diterapkan terbatas | `district_seasonality.csv`, `temperature_monthly.csv`, `temperature_association.json`, `district_monsoon_share.png`, `temperature_vs_events.png` |
| 4 | Prediktif | Apa yang mungkin terjadi? | Ilustratif | `forecast_monthly.csv`, `forecast_metrics.json`, `forecast_monthly.png` |
| 5 | Preskriptif | Tindakan apa yang sebaiknya diambil? | Tidak diterapkan | — |
| 6 | Real-time | Apa yang terjadi sekarang? | Tidak diterapkan | — |
| 7 | Teks / naratif | Apa yang dikatakan data tak terstruktur? | Tidak diterapkan | — |

Status sengaja dibedakan antara **diterapkan**, **diterapkan terbatas**, **ilustratif**, dan **tidak diterapkan** agar tidak ada klaim kemampuan yang tidak didukung data.

### 1. Deskriptif
Agregasi Spark SQL menghitung komposisi tipe, distribusi tahunan dan bulanan, serta peringkat district. Semua angka bersumber dari `iceberg.nepal.curated_events` pada grain unik `(event_date, district, event_type)`, bukan dari baris mentah.

### 2. Spasial
Join 77 district dan 7 provinsi dari LocalBoundaries (CC BY 4.0) menghasilkan choropleth. Peta statis (`make_district_map.py`, `make_advanced_figures.py`) dan peta interaktif dengan filter tahun (`make_interactive_dashboard.py`). Dataset tidak memiliki koordinat titik, sehingga peta titik tidak dibuat.

### 3. Diagnostik
Diagnostik di sini berarti menelusuri **asosiasi**, bukan menetapkan sebab-akibat.

- **Musiman per district** (`district_seasonality.csv`): share event Juni-September dan bulan puncak untuk setiap district. Menunjukkan bahwa district dengan event terbanyak juga paling musiman.
- **Asosiasi suhu** (`temperature_association.json`): korelasi Pearson dan Spearman antara suhu bulanan (`t2m`) dan jumlah event, dihitung pada dua bentuk:
  - **mentah**: didominasi siklus musiman yang sama;
  - **deseasonalisasi**: sisa hubungan setelah pola bulanan dikeluarkan.

  Hasil: korelasi mentah positif kuat (Pearson 0,44; Spearman 0,70) tetapi setelah deseasonalisasi menjadi lemah dan negatif (Pearson -0,16; Spearman -0,18). Artinya asosiasi mentah terutama mencerminkan musim, bukan efek suhu yang berdiri sendiri.
- **Curah hujan tidak dipakai** karena seluruh kolom `rainfall_*` dan `precipitation` bernilai nol pada semua baris.

Diagnostik ini **bukan kausalitas**. Tidak ada atribusi mekanisme, tidak ada kontrol terhadap paparan/pelaporan, dan suhu adalah nilai observasi cuaca yang duplikatif (bukan suhu per kejadian tunggal).

### 4. Prediktif
`run_forecast.py` memakai Holt-Winters Exponential Smoothing (statsmodels):

- Model: `hw_add_nodamp` (`trend="add"`, `seasonal="add"`, damped `False`) dan `hw_add_damp` (damped `True`).
- Baseline: **seasonal naive** (nilai bulan yang sama pada tahun sebelumnya).
- Pemilihan model: **MAE backtest terendah**.
- Backtest: train 2012-2017 → test 2018, dan train 2012-2018 → test 2019 (Jan-Nov).
- Train final 2012-01 s.d. 2019-11, forecast 2020 sebagai **ilustrasi**.
- Metrik: MAE, RMSE, MASE, dan sMAPE. **MAPE tidak dipakai** karena seri mengandung bulan bernilai nol.

Forecast dilabeli ilustratif: seri pendek (≤ 95 bulan), data pelaporan bergantung peristiwa besar, dan 2019 adalah tahun parsial dengan lompatan yang tidak stabil.

### 5-7. Preskriptif, Real-time, Teks
Tidak diterapkan. Preskriptif memerlukan data paparan, populasi, dan kerentanan yang tidak tersedia; real-time memerlukan arus data berkelanjutan sedangkan dataset bersifat historis statis; analitik teks memerlukan korpus naratif yang tidak ada (hanya label tipe event).

## Prinsip Visualisasi

### Cleveland & McGill (akurasi encoding)
Urutan akurasi persepsi dipakai untuk memilih bentuk grafik:

- Perbandingan kuantitatif utama memakai **panjang/posisi** (bar dan garis), bukan area atau sudut.
- Warna dipakai sebagai **penguat kategori** (Landslide, Flood, tahun), bukan sebagai satu-satunya pembawa nilai kuantitatif — kecuali pada peta, di mana warna adalah satu-satunya saluran yang tersedia (choropleth), dan nilainya selalu disertai colorbar serta angka pada hover/label.
- Sumbu dimulai dari nol pada bar dan peta agar panjang/warna tetap proporsional.
- Skala warna peta diseragamkan antar tahun pada seri peta tahunan agar perbandingan antar tahun sahih.

### Shneiderman (overview → zoom/filter → detail on-demand)
Dashboard interaktif (`interactive_dashboard.html`) mengikuti alur ini:

1. **Overview**: deret kartu KPI (event unik, tipe, district, share musim, baris mentah).
2. **Zoom dan filter**: tombol tipe pada grafik bulanan, tombol tahun pada choropleth, heatmap tahun-bulan.
3. **Detail on-demand**: tabel 20 district teratas yang dapat diurutkan, plus hover detail (share Juni-September, bulan puncak).

### Storytelling
Setiap figure menyampaikan satu pesan, bukan sekadar menampilkan grafik:

- **Judul sebagai kesimpulan**: misalnya "Event per tahun: 2019 tertinggi, 2015 terendah", "Di mana event terkonsentrasi? Total 2011-2019".
- **Anotasi titik penting**: top-3 district, sel puncak heatmap, bulan puncak, tahun ekstrem.
- **Garis acuan**: rata-rata 2012-2018 (tahun lengkap), rata-rata share musiman, garis keseimbangan scatter.
- **Catatan sumber dan batas**: setiap figure memuat catatan bahwa visualisasi bersifat deskriptif, bukan peta risiko.

## Reproduksibilitas

- Semua agregasi berasal dari Spark SQL; figure dan dashboard hanya membaca CSV/JSON di `output/analytics/`.
- `jobs/viz_style.py` menyatukan palet, label, dan helper gaya agar figure konsisten.
- Setiap job tulis validasi ke `output/analytics/*_validation.json` dan diperiksa `tests/test_pipeline.py`.
- Dependensi di-pin di `containers/spark/Dockerfile`: `numpy==2.1.3`, `statsmodels==0.14.4`, `plotly==5.24.1`.
