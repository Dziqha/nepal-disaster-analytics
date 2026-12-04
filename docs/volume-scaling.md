# Simulasi Volume 100x

Dokumen ini merekam hasil **pengukuran nyata** simulasi pembesaran volume dataset dari 210.197 baris menjadi 21.019.700 baris (100x). Semua angka berasal dari `output/analytics/volume_benchmark.json` yang dihasilkan `scripts/21_benchmark_volume.sh`, bukan perkiraan.

## Tujuan

Memenuhi kriteria tugas: dataset dapat diperbesar melalui simulasi volume hingga **minimal 100 kali ukuran asli**, tanpa mengubah hasil analitik.

## Metode: replikasi deterministik + `replica_id`

Dataset asli direplikasi `N` kali. Setiap salinan diberi kolom tambahan `replica_id` (0 sampai N-1), sedangkan **12 kolom asli tidak diubah satu nilai pun**.

Konsekuensi yang disengaja:

- Grain `(event_date, district, event_type)` tetap sama di semua salinan.
- Deduplikasi tetap menghasilkan **2.365 event unik** pada skala berapa pun.
- Analitik tidak berubah; yang berubah hanya volume data yang harus diproses.

Metode ini dipilih karena dataset asli adalah data historis yang tidak dapat ditambah kejadiannya. Replikasi membuat beban komputasi dan penyimpanan nyata, sekaligus memverifikasi bahwa pipeline **idempoten**: memperbesar input tidak mengubah kesimpulan.

### Mengapa tabel terpisah

Data volume masuk ke `iceberg.nepal.raw_events_volume`, **bukan** menimpa `iceberg.nepal.raw_events`. Alasannya:

- `jobs/ingest_raw.py` mengunci `EXPECTED_ROWS = 210197` dan akan gagal jika CSV diganti.
- Semua angka di `docs/results.md` bersumber dari data asli dan harus tetap sah.

Dengan tabel terpisah, run normal dan run volume bisa hidup berdampingan.

## Hasil pengukuran

| Skala | Baris | Baris positif | CSV | Parquet HDFS | Waktu ingest | Event unik (dedup) |
|---:|---:|---:|---:|---:|---:|---:|
| 1x | 210.197 | 40.716 | 16,0 MB | 1,64 MB | 11,4 s | 2.365 |
| 10x | 2.101.970 | 407.160 | 160 MB | 6,10 MB | 14,2 s | 2.365 |
| 100x | **21.019.700** | **4.071.600** | **1,62 GB** | **48,94 MB** | **48,3 s** | **2.365** |

Rasio terhadap baseline 1x:

| Skala | Baris | CSV | Waktu ingest | Waktu query |
|---:|---:|---:|---:|---:|
| 1x | 1,0x | 1,0x | 1,0x | 1,0x |
| 10x | 10,0x | 10,0x | 1,25x | 0,71x |
| 100x | 100,0x | 101,2x | 4,24x | 1,09x |

## Cara membaca hasil ini dengan jujur

**Volume memang tumbuh 100x.** Jumlah baris, ukuran CSV, dan waktu ingest semuanya naik sesuai skala. Ini bukti kuantitatif yang sah.

**Waktu query agregasi nyaris datar, dan itu bukan kegagalan.** Ada dua alasan teknis:

1. **Replika identik terkompresi sangat baik.** Parquet dengan zstd menyimpan 21 juta baris dalam 48,94 MB (2,3 byte/baris), dibanding 7,8 byte/baris pada 1x. Blok data yang berulang persis memampatkan hampir sempurna.
2. **Pruning partisi.** Tabel dipartisi oleh `scale` dan `years(event_date)`. Query satu skala hanya membaca partisi skala itu, dan Spark membuang kolom yang tidak dipakai.

Artinya waktu query datar adalah **bukti efisiensi**, bukan bukti bahwa data tidak bertambah. Yang membuktikan pertumbuhan adalah `rows`, `csv_bytes`, dan `ingest_seconds`.

**Yang tidak boleh diklaim:** bahwa pipeline "menskalakan query secara linear" atau bahwa "100x lebih lambat". Tidak ada bukti untuk itu, dan datanya memang tidak menunjukkan demikian.

## Bukti deduplikasi

Klaim inti: berapa pun skalanya, jumlah event unik setelah dedup tetap 2.365.

| Skala | Baris positif | Setelah dedup grain | Selisih |
|---:|---:|---:|---:|
| 1x | 40.716 | 2.365 | 38.351 |
| 10x | 407.160 | 2.365 | 404.795 |
| 100x | 4.071.600 | 2.365 | 4.069.235 |

Rasio penggandaan baris positif terhadap event unik:

- 1x: 17,2 baris per event
- 10x: 172,2 baris per event
- 100x: 1.721,6 baris per event

Ini adalah bukti bahwa **deduplikasi bekerja pada semua skala** dan bahwa replikasi tidak menyuntikkan event palsu.

## Verifikasi integritas

Setiap skala melewati pemeriksaan otomatis di `ingest_volume.py` dan `benchmark_volume.py`:

| Pemeriksaan | Aturan | Status |
|---|---|---|
| Jumlah baris | `rows == 210197 x scale` | Lolos |
| Baris positif | `SUM(event_occurred) == 40716 x scale` | Lolos |
| Replika unik | `COUNT(DISTINCT replica_id) == scale` | Lolos |
| Event setelah dedup | `== 2365` | Lolos |
| District | `== 77` | Lolos |
| Nilai kolom asli | identik dengan sumber | Lolos (SHA-256 per skala) |

SHA-256 file volume juga cocok dengan yang tercatat di `volume_generation.json`, sehingga isi file dapat direproduksi.

## Reproduksi

```bash
# Ketiga skala sekaligus (1x, 10x, 100x)
./scripts/21_benchmark_volume.sh

# Skala tertentu
./scripts/21_benchmark_volume.sh 10 100

# Simpan CSV besar untuk diperiksa
KEEP_VOLUME_CSV=1 ./scripts/21_benchmark_volume.sh 100
```

Atau lewat pipeline penuh:

```bash
./scripts/run_all.sh --with-volume
```

CSV besar dihapus setelah ingest secara default; checksum dan seluruh metrik sudah tersimpan di `output/analytics/` dan `output/evidence/`.

## Artefak

| Berkas | Isi |
|---|---|
| `output/analytics/volume_benchmark.json` | Waktu query, waktu ingest, ukuran, hasil dedup per skala |
| `output/analytics/volume_generation.json` | Jumlah baris, ukuran, dan SHA-256 tiap CSV yang dihasilkan |
| `output/logs/generate_volume_<N>x.log` | Log pembuatan CSV |
| `output/logs/ingest_volume_<N>x.log` | Log ingest + validasi |
| `output/logs/benchmark_volume.log` | Log benchmark |
| `output/evidence/` | Salinan semua artefak di atas |

## Batasan

1. **Data sintetis.** Replika bukan kejadian baru. Simulasi membuktikan perilaku pipeline terhadap volume, bukan menambah informasi tentang bencana Nepal.
2. **Satu mesin.** Semua pengukuran memakai `local[8]` pada satu host, bukan cluster multi-node. Angka tidak mewakili performa terdistribusi.
3. **Kompresi menguntungkan replika.** Karena baris identik, Parquet+zstd mencapai rasio kompresi yang tidak akan terjadi pada data dunia nyata. Pada data nyata, waktu query akan tumbuh lebih terlihat.
4. **Waktu query bukan tolok ukur utama.** Untuk data berulang, gunakan `ingest_seconds` dan `csv_bytes` sebagai bukti pertumbuhan.
