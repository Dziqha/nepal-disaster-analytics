# Panduan Live Demo

Dokumen ini adalah skrip demo untuk bagian **B. Demonstrasi Eksperimen**. Semua perintah sudah diuji pada mesin ini dan angka di bawah adalah hasil nyata, bukan perkiraan.

Target waktu: **7-8 menit** untuk alur inti, maksimal 10 menit.

## Persiapan Sebelum Masuk Ruangan

Lakukan 10 menit sebelum demo. Jangan lakukan ini di depan audiens.

```bash
# 1. Nyalakan cluster (terukur 44 detik)
./scripts/05_start_cluster.sh

# 2. Pastikan tiga tabel ada
podman exec nepal-spark spark-sql -e "SHOW TABLES IN iceberg.nepal;" 2>/dev/null
# Harus muncul: raw_events, curated_events, raw_events_volume

# 3. Buka dashboard di browser (tab terpisah, sudah siap)
xdg-open output/figures/interactive_dashboard.html

# 4. Siapkan satu terminal besar, font diperbesar (Ctrl+Shift+= beberapa kali)
```

Ceklis cepat sebelum mulai:

- [ ] Cluster nyala: `podman ps --filter name=nepal-` → 4 container `Up`
- [ ] Dashboard terbuka dan bisa diklik
- [ ] `output/analytics/volume_benchmark.json` ada
- [ ] Satu terminal siap, direktori kerja di root proyek

Jika cluster mati karena reboot, cukup `05_start_cluster.sh`. **Jangan** jalankan `04_format_hdfs.sh` — data akan hilang dan demo butuh 15 menit ulang.

---

## Alur Demo

### 0. Pembuka (20 detik)

Katakan:

> "Dataset 210 ribu baris kejadian longsor dan banjir Nepal, 12 atribut, 1982-2019. Saya akan tunjukkan pipeline-nya bekerja, lalu bukti bahwa ia tetap benar saat data diperbesar 100 kali."

### 1. Tunjukkan Data Masuk (45 detik)

```bash
head -3 "Nepal Landslide and Flood Historical Data.csv"
wc -l "Nepal Landslide and Flood Historical Data.csv"
```

Poin yang diucapkan:

- 12 kolom, format tabular, satu baris per observasi.
- Perhatikan `precipitation` dan `rainfall_*` bernilai 0 — ini temuan audit, bukan kesalahan pipeline.

### 2. Tunjukkan Data di HDFS (45 detik)

```bash
podman exec nepal-namenode hdfs dfs -ls -h /data/raw
podman exec nepal-namenode hdfs dfs -ls -h /warehouse/nepal
```

Poin:

- File CSV ada di HDFS, bukan di laptop.
- Ada dua DataNode; replication factor 2.

Bukti paling kuat untuk "ini benar-benar terdistribusi":

```bash
podman exec nepal-namenode hdfs fsck /data/raw/nepal_disaster.csv -files -blocks -locations
```

Tunjukkan baris berisi dua alamat DataNode untuk blok yang sama.

### 3. Tunjukkan Tabel Iceberg (60 detik)

```bash
podman exec nepal-spark spark-sql -e "SHOW TABLES IN iceberg.nepal;" 2>/dev/null
```

Lalu tunjukkan tiga tingkat grain — ini inti cerita eksperimen:

```bash
podman exec nepal-spark spark-sql -e "
SELECT 'baris mentah' AS tahap, COUNT(*) AS jumlah FROM iceberg.nepal.raw_events
UNION ALL
SELECT 'baris positif', COUNT(*) FROM iceberg.nepal.raw_events WHERE event_occurred=1
UNION ALL
SELECT 'event unik', COUNT(*) FROM iceberg.nepal.curated_events;
" 2>/dev/null
```

Angka yang muncul (sudah diverifikasi):

| Tahap | Jumlah |
|---|---:|
| Baris mentah | 210.197 |
| Baris positif | 40.716 |
| Event unik | 2.365 |

Katakan:

> "40.716 baris positif hanya mewakili 2.365 kejadian nyata. Rata-rata satu kejadian tercatat 17 kali. Kalau saya pakai baris mentah, analisis saya membengkak 17 kali lipat. Inilah alasan tahap curated ada."

### 4. Tunjukkan Metadata Iceberg (40 detik)

```bash
podman exec nepal-spark spark-sql -e "
SELECT snapshot_id, operation, committed_at
FROM iceberg.nepal.curated_events.snapshots;" 2>/dev/null
```

Poin: setiap penulisan menghasilkan snapshot, jadi data bisa di-audit dan di-rollback. Ini yang membedakan Iceberg dari CSV biasa.

### 5. Inti Eksperimen: Simulasi 100x (2,5 menit)

**Buka slide 16 dulu**, baru jalankan ini. Jangan menunggu 100x dijalankan live — terlalu lama.

```bash
podman exec nepal-spark spark-sql -e "
SELECT scale, COUNT(*) AS baris
FROM iceberg.nepal.raw_events_volume
GROUP BY scale ORDER BY scale;" 2>/dev/null
```

Lalu bukti bahwa skala tersimpan sebagai partisi fisik:

```bash
podman exec nepal-namenode hdfs dfs -ls /warehouse/nepal/raw_events_volume/data
```

Katakan sambil menunjuk tabel di slide:

> "1x, 10x, 100x hidup berdampingan di satu tabel. 21 juta baris. Tapi setelah dedup, hasilnya tetap 2.365 event."

**Demo dedup secara langsung** — ini momen paling meyakinkan:

```bash
podman exec nepal-spark spark-sql -e "
SELECT scale, COUNT(*) AS baris,
       COUNT(DISTINCT concat_ws('|', event_date, district, event_type)) AS event_unik
FROM iceberg.nepal.raw_events_volume
WHERE event_occurred=1
GROUP BY scale ORDER BY scale;" 2>/dev/null
```

Tunggu hasilnya (sekitar 5-8 detik). Semua baris `event_unik` = **2.365**.

Katakan:

> "21 juta baris, tetap 2.365 kejadian. Pipeline saya idempoten terhadap volume. Kalau saya gandakan data 100 kali, kesimpulan saya tidak berubah — dan itulah yang saya butuhkan dari sistem big data."

### 6. Hasil Eksperimen (1 menit)

```bash
cat output/analytics/volume_benchmark.json
```

Jangan baca seluruh JSON. Cukup tunjuk tabel slide 16 lalu katakan angka kuncinya:

| Skala | Baris | CSV | Parquet | Ingest | Event unik |
|---:|---:|---:|---:|---:|---:|
| 1x | 210.197 | 16 MB | 1,64 MB | 11,4 s | 2.365 |
| 10x | 2.101.970 | 160 MB | 6,10 MB | 14,2 s | 2.365 |
| 100x | 21.019.700 | 1,62 GB | 48,94 MB | 48,3 s | 2.365 |

Lalu jelaskan kejujuran metodologi — **ini yang menaikkan nilai**:

> "Perhatikan waktu query saya hampir datar. Saya sengaja tidak mengklaim 'query 100x lebih lambat' karena itu tidak terjadi. Alasannya: replika saya identik, jadi Parquet+zstd memampatkan 21 juta baris menjadi 48 MB saja — 2,3 byte per baris. Yang tumbuh linear adalah jumlah baris, ukuran CSV, dan waktu ingest. Saya laporkan keduanya, termasuk yang tidak mendukung klaim saya."

### 7. Hasil Analitik (1,5 menit)

**Pindah ke browser**, dashboard sudah terbuka.

Alur yang ditunjukkan (maksimal 3 interaksi, jangan lebih):

1. Angka KPI di atas — tunjukkan 2.365 event, 77 district.
2. Klik filter tipe → **Landslide** → angka berubah jadi 1.276.
3. Klik filter tipe → **Flood** → 1.089.
4. Pindah ke peta, tunjuk 3 district teratas.

Katakan:

> "Semua angka di dashboard ini dihitung dari data, tidak ada yang ditulis manual. Saya sengaja memverifikasinya lewat tes otomatis."

### 8. Temuan (1 menit)

Tiga temuan, urut dari yang paling kuat:

1. **Deduplikasi adalah pekerjaan utama, bukan analitiknya.** 40.716 baris positif → 2.365 event, rata-rata 17,2 baris per kejadian. Tanpa dedup, semua angka membengkak 17 kali.

   Sebutkan sekalian jika ditanya: baris mentah total 210.197, tetapi 169.481 di antaranya adalah `No Event` yang tidak bisa dipakai untuk analitik district.
2. **Musiman sangat kuat.** 91,97% event terjadi Juni-September. Ini terlihat di heatmap dan konsentrasi per district.
3. **Asosiasi suhu menipu jika tidak deseasonalisasi.** Korelasi mentah Pearson 0,44 (tampak kuat), tapi setelah musim dikeluarkan tinggal -0,16. Artinya hubungan suhu-event sebagian besar hanyalah musim, bukan efek suhu.

Temuan ketiga adalah yang paling menunjukkan kedalaman analisis — sebutkan dengan percaya diri.

### 9. Penutup (20 detik)

> "Kesimpulannya: pipeline berjalan di HDFS-Spark-Iceberg, menghasilkan 2.365 event unik dari 210 ribu baris, tahan diperbesar 100 kali tanpa mengubah kesimpulan, dan semua klaim punya bukti di folder evidence. Terima kasih."

---

## Antisipasi Pertanyaan Penguji

| Pertanyaan | Jawaban singkat |
|---|---|
| "Kenapa replikasi, bukan data asli 100x?" | Data historis tidak bisa ditambah. Replikasi menguji beban sistem, dan justru membuktikan dedup tahan volume. Kejujurannya saya tulis di `docs/volume-scaling.md`. |
| "Kalau query tidak melambat, apa buktinya big data?" | Yang tumbuh: baris 100x, CSV 101x, ingest 4,24x. Query datar karena kompresi — itu bukti efisiensi, bukan kegagalan. |
| "Kenapa 4 kolom curah hujan nol?" | Itu kondisi sumber asli. Saya pertahankan sebagai bukti audit, tidak saya hapus agar terlihat bersih. |
| "Ini cluster asli?" | Multi-container pada satu host: 2 DataNode + 1 NameNode + 1 Spark. Bukan multi-mesin, dan saya sebutkan batas ini di slide. |
| "Forecast-nya akurat?" | Tidak diklaim akurat. Ilustratif, dipilih lewat backtest MAE, dengan baseline pembanding. |
| "Berapa lama pipeline jalan?" | Run penuh termasuk 100x sekitar 5 menit; tanpa volume sekitar 1 menit. |

## Rencana Darurat

| Situasi | Tindakan |
|---|---|
| Cluster mati mendadak | `./scripts/05_start_cluster.sh` (44 detik). Jangan format ulang. |
| Projector/browser gagal | Buka `output/figures/*.png` — semua figure tersedia sebagai PNG. |
| `spark-sql` lambat/error | Pakai `cat output/analytics/*.json` dan slide. Data sudah terekam. |
| Waktu terpotong | Lewati langkah 4 (snapshot) dan langkah 7 (dashboard cukup 1 klik). |
| Ditanya hal yang tidak diketahui | "Saya belum mengukur itu" — jangan mengarang. |

## Yang Jangan Dilakukan

- Jangan jalankan `./scripts/run_all.sh` saat demo. Butuh ~5 menit dan berisiko gagal di depan audiens.
- Jangan jalankan `04_format_hdfs.sh`. Data hilang total.
- Jangan buka dashboard sebelum cluster siap jika ingin menunjukkan query live.
- Jangan mengklaim query 100x lebih lambat. Datanya tidak mendukung.
