# Panduan Live Demo

Dokumen ini adalah skrip demo untuk bagian **B. Demonstrasi Eksperimen**. Semua perintah sudah diuji pada mesin ini dan angka di bawah adalah hasil nyata, bukan perkiraan.

Cara tercepat: **satu perintah** menjalankan seluruh alur dan menulis ringkasan otomatis.

```bash
./scripts/22_demo.sh --start --open
```

Durasi terukur: **±38 detik** untuk seluruh bukti. Dengan jeda presentasi (`PAUSE_SECONDS=2` bawaan), total ±60 detik menunggu; sisanya Anda bicara.

---

## Persiapan Sebelum Masuk Ruangan

Lakukan 10 menit sebelum demo. Jangan lakukan ini di depan audiens.

```bash
# Nyalakan cluster bila belum jalan (terukur 44 detik)
./scripts/05_start_cluster.sh

# Latihan sekali, tanpa menampilkan apa pun ke audiens
./scripts/22_demo.sh --fast

# Buka dashboard di tab browser terpisah
xdg-open output/figures/interactive_dashboard.html
```

Ceklis cepat sebelum mulai:

- [ ] Cluster nyala: `podman ps --filter name=nepal-` → 4 container `Up`
- [ ] Dashboard terbuka dan bisa diklik
- [ ] `output/analytics/volume_benchmark.json` ada
- [ ] Satu terminal besar, font diperbesar (Ctrl+Shift+= beberapa kali)
- [ ] Direktori kerja di root proyek

Jika cluster mati karena reboot, cukup `./scripts/05_start_cluster.sh` atau pakai `--start` pada script demo. **Jangan** jalankan `04_format_hdfs.sh` — data hilang total dan demo butuh 15 menit ulang.

---

## Perintah Tunggal

```bash
./scripts/22_demo.sh --start
```

Ketujuh bagian muncul berurutan dalam satu layar:

| # | Bagian | Isi |
|---|---|---|
| 1 | Data masuk | 12 kolom, 210.197 baris, 15,78 MB |
| 2 | Data di HDFS | `Live_repl=2`, 2 DataNode, `HEALTHY` |
| 3 | Tiga tingkat grain | 210.197 → 40.716 → **2.365** |
| 4 | Iceberg | 3 tabel, snapshot, warehouse |
| 5 | Simulasi 100x | 1x/10x/100x, partisi `scale=`, dedup 2.365 |
| 6 | Benchmark | baris, CSV, Parquet, ingest per skala |
| 7 | Temuan + kesimpulan | 4 temuan dan kesimpulan akhir |

Setelah selesai, ringkasan tertulis otomatis ke:

- `output/demo_summary.md`
- `output/evidence/demo_summary.md`

File itulah yang bisa Anda buka di layar sebagai "log hasil temuan dan kesimpulan".

Opsi lain:

```bash
./scripts/22_demo.sh            # cluster harus sudah hidup
./scripts/22_demo.sh --start    # nyalakan cluster dulu bila mati
./scripts/22_demo.sh --open     # buka dashboard di akhir
./scripts/22_demo.sh --fast     # tanpa jeda antar bagian
```

Script ini **hanya membaca**. Tidak ada data yang diubah atau dihapus.

---

## Naskah yang Diucapkan

Script menampilkan angka; Anda menjelaskan. Berikut kalimat per bagian.

### Pembuka (15 detik)

> "Dataset 210 ribu baris kejadian longsor dan banjir Nepal, 12 atribut, 1982 sampai 2019. Saya akan tunjukkan pipeline-nya bekerja, lalu bukti bahwa kesimpulannya tetap benar saat data diperbesar 100 kali."

### Bagian 1 — Data masuk (20 detik)

> "Formatnya tabular, satu baris satu observasi. Perhatikan `precipitation` dan tiga kolom `rainfall_*` bernilai nol. Itu kondisi sumber asli, saya biarkan sebagai temuan audit, tidak saya hapus supaya terlihat bersih."

### Bagian 2 — HDFS (30 detik)

> "File ada di HDFS, bukan di laptop. `Live_repl=2` berarti setiap blok punya dua salinan di dua DataNode berbeda. Kalau satu DataNode mati, data tetap terbaca."

### Bagian 3 — Tiga tingkat grain (60 detik) ← bagian terpenting

> "Ini inti eksperimennya. Tabel mentah 210.197 baris. Setelah difilter hanya kejadian positif, tinggal 40.716. Setelah deduplikasi pada grain tanggal, district, dan tipe, tinggal 2.365 kejadian nyata."
>
> "Artinya rata-rata satu kejadian tercatat 17 kali. Kalau saya memakai baris mentah, setiap angka analitik saya membengkak 17 kali lipat. Ini alasan tahap curated ada."

### Bagian 4 — Iceberg (25 detik)

> "Setiap penulisan menghasilkan snapshot. Datanya bisa diaudit dan di-rollback. Ini yang membedakan Iceberg dari kumpulan CSV."

### Bagian 5 — Simulasi 100x (60 detik) ← momen paling meyakinkan

> "1x, 10x, dan 100x hidup berdampingan dalam satu tabel, dipisahkan partisi fisik `scale`. Totalnya 23 juta baris."
>
> "Tapi perhatikan baris terakhir: berapa pun skalanya, event uniknya tetap 2.365. Pipeline saya idempoten terhadap volume. Kalau data digandakan 100 kali, kesimpulan saya tidak berubah. Itu yang saya butuhkan dari sistem big data."

### Bagian 6 — Benchmark (45 detik)

> "Yang tumbuh linear adalah jumlah baris, ukuran CSV, dan waktu ingest."
>
> "Waktu query saya justru hampir datar. Saya sengaja tidak mengklaim 'query 100 kali lebih lambat' karena itu tidak terjadi. Sebabnya, replika saya identik, jadi Parquet dengan zstd memampatkan 21 juta baris menjadi 48 MB saja — sekitar 2,3 byte per baris. Saya laporkan apa adanya, termasuk yang tidak mendukung klaim saya."

### Bagian 7 — Temuan (60 detik)

> "Tiga temuan. Pertama, pekerjaan utamanya bukan analitik, tapi deduplikasi: 17,2 baris per kejadian."
>
> "Kedua, musiman sangat kuat: 91,97 persen event terjadi Juni sampai September, puncaknya Juli."
>
> "Ketiga, yang paling saya tekankan: asosiasi suhu menipu kalau tidak deseasonalisasi. Korelasi Pearson mentah 0,44 terlihat kuat, tapi setelah pola musim dikeluarkan tinggal minus 0,16. Artinya hubungan suhu dan event itu sebagian besar hanyalah musim, bukan efek suhu."

### Penutup (15 detik)

> "Kesimpulannya: pipeline HDFS, Spark, dan Iceberg memproses 210.197 baris menjadi 2.365 kejadian unik, tetap konsisten saat diperbesar 100 kali, dan semua klaim punya bukti di folder evidence."

---

## Setelah Script Selesai

Dua hal yang bisa ditunjukkan:

```bash
# Ringkasan temuan + kesimpulan (rapi, siap dibaca di layar)
less output/demo_summary.md

# Dashboard interaktif
xdg-open output/figures/interactive_dashboard.html
```

Di dashboard, cukup tiga interaksi:

1. Tunjuk KPI: 2.365 event, 77 district, 91,97 persen monsoon.
2. Klik **Landslide** → 1.276.
3. Klik **Flood** → 1.089.

Jangan lebih dari tiga klik.

---

## Antisipasi Pertanyaan Penguji

| Pertanyaan | Jawaban singkat |
|---|---|
| "Kenapa replikasi, bukan data asli 100x?" | Data historis tidak bisa ditambah. Replikasi menguji beban sistem, dan justru membuktikan dedup tahan volume. Kejujurannya saya tulis di `docs/volume-scaling.md`. |
| "Kalau query tidak melambat, apa buktinya big data?" | Yang tumbuh: baris 100x, CSV 101x, ingest 4,24x. Query datar karena kompresi — itu bukti efisiensi, bukan kegagalan. |
| "Kenapa 4 kolom curah hujan nol?" | Itu kondisi sumber asli. Saya pertahankan sebagai bukti audit, tidak saya hapus agar terlihat bersih. |
| "Ini cluster asli?" | Multi-container pada satu host: 2 DataNode + 1 NameNode + 1 Spark. Bukan multi-mesin, dan saya sebutkan batas ini di slide. |
| "Forecast-nya akurat?" | Tidak diklaim akurat. Ilustratif, dipilih lewat backtest MAE, dengan baseline pembanding. |
| "Berapa lama pipeline jalan?" | Run penuh termasuk 100x sekitar 5 menit; tanpa volume sekitar 1 menit. Demo ini ±38 detik karena hanya membaca. |

## Rencana Darurat

| Situasi | Tindakan |
|---|---|
| Cluster mati mendadak | `./scripts/22_demo.sh --start` (menyalakan otomatis), atau `./scripts/05_start_cluster.sh` (44 detik). Jangan format ulang. |
| Script demo error | `less output/demo_summary.md` — ringkasan dari run terakhir masih valid. |
| Projector/browser gagal | Buka `output/figures/*.png` — 19 figure tersedia sebagai PNG. |
| Waktu terpotong | Lewati bagian 4 (snapshot); bagian 3 dan 5 wajib ditampilkan. |
| Ditanya hal yang tidak diketahui | "Saya belum mengukur itu" — jangan mengarang. |

## Yang Jangan Dilakukan

- Jangan jalankan `./scripts/run_all.sh` saat demo. Butuh ±5 menit dan berisiko gagal di depan audiens.
- Jangan jalankan `04_format_hdfs.sh`. Data hilang total.
- Jangan mengklaim query 100x lebih lambat. Data tidak mendukung.
- Jangan menyebut "86 kali". Angka yang benar: 17,2 baris per kejadian.
