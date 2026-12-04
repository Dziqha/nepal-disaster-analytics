# Panduan Reset Total + Fresh Run + Simulasi 100x

Dokumen ini adalah runbook manual. Semua perintah dijalankan dari root proyek.
Tidak ada satu pun langkah yang dijalankan otomatis oleh dokumen ini.

## Prasyarat

- Podman dan `podman-compose` terpasang.
- `Nepal Landslide and Flood Historical Data.csv` ada di root proyek.
- Runtime berada di filesystem btrfs/ext4/xfs (bukan NTFS).
- Ruang kosong minimal 8 GB (100x butuh ~4 GB termasuk replica HDFS).

Cek cepat:

```bash
./scripts/00_check_env.sh
```

## Fase 1 - Reset total (termasuk HDFS)

```bash
./scripts/06_stop_cluster.sh
podman-compose -f compose.yaml down
podman ps -a --filter name=nepal- --format '{{.Names}}'
rm -rf ~/.local/share/nepal-bigdata
rm -f output/analytics/* output/evidence/* output/logs/*
./scripts/01_prepare_runtime.sh
./scripts/04_format_hdfs.sh
```

Catatan penting:

- `podman-compose down` dipakai, bukan hanya `stop`, karena `stop` menyisakan
  container. Reset total butuh container benar-benar dihapus.
- `rm -rf` harus menghapus **seluruh** `~/.local/share/nepal-bigdata`. Kalau
  hanya sebagian, `04_format_hdfs.sh` akan berhenti karena direktori NameNode
  tidak kosong tetapi tidak punya `VERSION`.
- `04_format_hdfs.sh` hanya dijalankan sekali. Script menolak format ulang.
- Figure di `output/figures/` tidak dihapus karena di-commit ke Git.

## Fase 2 - Fresh run pipeline normal

```bash
./scripts/02_prepare_data.sh
./scripts/run_all.sh
```

`run_all.sh` sekarang memeriksa keberadaan image dan berhenti dengan pesan jelas
jika image belum dibangun. Image saat ini sudah ada, jadi tidak perlu build ulang.

Target verifikasi setelah selesai:

| Pemeriksaan | Nilai benar |
|---|---|
| `raw_events` | 210.197 |
| `curated_events` | 2.365 |
| Tes pipeline | 14 + 2 tes volume (skip jika belum ada artefak) |

## Fase 3 - Simulasi volume 100x

Pilihan A, sekaligus dengan pipeline:

```bash
./scripts/run_all.sh --with-volume
```

Pilihan B, terpisah setelah pipeline normal selesai:

```bash
./scripts/21_benchmark_volume.sh
```

Pilihan C, skala tertentu saja:

```bash
./scripts/21_benchmark_volume.sh 10 100
```

Yang terjadi pada tiap skala:

1. `jobs/generate_volume.py` menulis `data/raw/volume/nepal_disaster_<N>x.csv`
   dengan kolom tambahan `replica_id`. Nilai 12 kolom asli tidak diubah.
2. File di-upload ke `hdfs:///data/raw/volume/`.
3. `jobs/ingest_volume.py` menulis ke tabel terpisah
   `iceberg.nepal.raw_events_volume` dan memvalidasi
   `rows == 210197 x scale` serta jumlah `replica_id` unik.
4. CSV lokal dan HDFS dihapus setelah ingest (kecuali `KEEP_VOLUME_CSV=1`).
5. `jobs/benchmark_volume.py` mengukur waktu query dan membuktikan dedup tetap
   2.365 event, lalu menulis `output/analytics/volume_benchmark.json`.

Tabel asli `raw_events` dan `curated_events` tidak pernah disentuh.

### Penting: cara membaca hasil benchmark

Jangan pakai waktu query agregasi sebagai bukti skalabilitas. Pada dataset ini
replika 100x **identik**, sehingga Parquet + zstd memampatkannya hampir sempurna:
partisi 100x hanya ~47 MB untuk 21 juta baris. Akibatnya waktu scan 1x dan 100x
hampir sama, dan itu bisa disalahartikan sebagai "tidak ada pertumbuhan".

Bukti pertumbuhan yang jujur ada di kolom berikut pada `volume_benchmark.json`:

| Metrik | 1x | 10x | 100x |
|---|---:|---:|---:|
| `rows` | 210.197 | 2.101.970 | 21.019.700 |
| `csv_bytes` | 16,0 MB | 160 MB | 1,62 GB |
| `ingest_seconds` | 11,4 s | 14,2 s | 48,3 s |
| `hdfs_bytes` (Parquet) | 1,64 MB | 6,10 MB | 48,94 MB |
| `deduped_events` | 2.365 | 2.365 | 2.365 |

Kesimpulan yang benar: **volume tumbuh 100x secara linear pada data dan waktu
ingest, sementara hasil analitik tetap identik setelah dedup.** Waktu query
datar justru bukti bahwa kompresi + pruning partisi bekerja.

## Fase 4 - Verifikasi hasil

```bash
cat output/analytics/volume_benchmark.json
ls -1 output/evidence/ | grep volume
```

Yang harus terlihat:

- `scales` berisi 1, 10, dan 100.
- Setiap entri punya `deduped_events: 2365`.
- `rows` = 210197 x skala.
- File bukti: `volume_benchmark.json`, `volume_generation.json`, dan log tiap
  skala di `output/evidence/`.

## Fase 5 - Setelah run

1. `docs/volume-scaling.md` sudah terisi dari hasil pengukuran; perbarui angkanya jika run baru menghasilkan nilai berbeda.
2. Lengkapi bagian "Status terhadap Daftar Dataset Dosen" di `docs/dataset-selection.md`.
3. Justifikasi atribut sudah ada di `docs/data-quality.md`.
4. Commit bukti teks dan figure, bukan CSV besar.

## Pemecahan masalah

| Gejala | Penyebab | Tindakan |
|---|---|---|
| `image belum tersedia` | Image belum dibangun | `./scripts/03_build_images.sh` |
| `NameNode belum diformat` | Runtime baru dihapus | `./scripts/04_format_hdfs.sh` |
| `direktori NameNode tidak kosong` | Reset parsial | `rm -rf ~/.local/share/nepal-bigdata` lalu ulangi |
| Job volume OOM | RAM 15 GB, `local[8]` + 3g | Turunkan ke `local[4]` + `driver 2g` di `21_benchmark_volume.sh` |
| `dedup menghasilkan N event` | Data volume tidak konsisten | Hapus tabel volume, generate ulang |
| Hanya satu skala di benchmark | Tabel volume lama tidak dipartisi `scale` | Script mendeteksi otomatis dan membuat ulang tabel; jalankan ulang |
| Disk penuh | CSV 100x tersisa | `rm -rf data/raw/volume` lalu cek `hdfs dfs -rm -r /data/raw/volume` |

## Perkiraan waktu (terukur di mesin ini)

Seluruh angka di bawah adalah hasil pengukuran nyata, bukan perkiraan.

| Langkah | 1x | 10x | 100x |
|---|---:|---:|---:|
| Generate CSV | ~1 s | ~6 s | ~27 s |
| Upload HDFS | <1 s | ~1 s | ~13 s |
| Ingest Iceberg | 11,4 s | 14,2 s | 48,3 s |
| Benchmark query | 1,5 s | 0,9 s | 1,7 s |

Total simulasi 1x+10x+100x sekitar **2-3 menit** pada mesin uji ini (Ryzen 5
5600H, `local[8]`, 3g driver). Ini jauh lebih cepat dari perkiraan awal karena
Spark menangani CSV 1,6 GB dengan baik dan tidak ada shuffle besar.

## Catatan tentang dataset replika

Metode replikasi menghasilkan baris yang **identik** kecuali `replica_id`.
Konsekuensinya:

- Kompresi Parquet sangat efektif (~2,3 byte/baris pada 100x vs 7,8 byte/baris
  pada 1x), karena blok berulang memampatkan jauh lebih baik.
- Waktu query agregasi tidak tumbuh linear, dan itu **normal** untuk data
  sintetis berulang. Jangan mengklaim otherwise.
- Yang membuktikan skala adalah `rows`, `csv_bytes`, dan `ingest_seconds`
  sekaligus tetap `deduped_events == 2365`.
