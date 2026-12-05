# Laporan Eksperimen (Word)

Dokumen yang diminta tugas: `docs/laporan-eksperimen.docx`. Sumber teksnya
`docs/laporan-eksperimen.md`, keduanya dihasilkan dari satu skrip.

## Membangun ulang

```bash
python3 -m venv .venv
.venv/bin/pip install python-docx
.venv/bin/python scripts/23_build_report_docx.py
```

Prasyarat lain: `dot` (Graphviz) untuk dua diagram arsitektur. Keduanya
ditulis ulang setiap kali skrip dijalankan:

- `output/figures/architecture_testbed.png` (+ `.dot`)
- `output/figures/architecture_dataflow.png` (+ `.dot`)

## Prinsip: angka tidak diketik manual

Skrip membaca:

| Sumber | Dipakai untuk |
|---|---|
| `output/analytics/summary.json` | 210.197 baris, 40.716 positif, 2.365 event, 91,97%, komposisi tipe, korelasi suhu |
| `output/analytics/volume_benchmark.json` | tabel 1×/10×/100×, waktu ingest, rasio pertumbuhan |
| `output/analytics/volume_generation.json` | total 23.331.867 baris tabel volume |
| `env.sh` | versi Hadoop/Spark/Iceberg, checksum dataset, ukuran CSV |
| `compose.yaml` | daftar container, image, port |
| `/proc/cpuinfo`, `/proc/meminfo`, `lsblk`, `podman --version` | spesifikasi host |

Konsekuensinya: kalau pipeline dijalankan ulang dan angkanya berubah, laporan
ikut berubah. Tidak ada risiko laporan memuat angka dari run lama. Karena itu
`output/analytics/` wajib ada sebelum skrip dijalankan; kalau tidak, skrip
berhenti dengan pesan yang jelas.

## Struktur dokumen

| Bagian | Isi |
|---|---|
| Halaman judul | judul, mata kuliah, tabel anggota, institusi |
| Daftar isi | field Word; klik kanan → Update Field bila kosong |
| 1 | Judul eksperimen dan tabel pembagian peran (5 peran + bukti berkas) |
| 2 | Latar belakang bersitasi IEEE + 3 pertanyaan penelitian |
| 3 | Data: profil dataset, 12 atribut, jejak deduplikasi, simulasi volume |
| 4 | Arsitektur: 2 diagram, tabel host/storage/container/tuning, batasan |
| 5 | Variabel eksperimen, hipotesis H1–H3, ancaman validitas |
| 6 | Ringkasan hasil, verifikasi hipotesis, kesimpulan |
| — | Daftar pustaka IEEE, 12 entri, urut kemunculan |

Format: A4, margin 4-3-4-3 cm, Times New Roman 12 pt, spasi 1,5. Halaman judul
tanpa nomor; penomoran mulai dari daftar isi.

## Placeholder yang harus diisi

Cari dengan `Ctrl+F` di Word; semuanya ditandai **highlight kuning**:

- `[[Nama Mata Kuliah]]`, `[[Kelas]]`, `[[Nama Dosen]]`
- `[[Nama Anggota 1]]` … `[[Nama Anggota 5]]`, `[[NIM]]`
- `[[Program Studi]]`, `[[Fakultas]]`, `[[Nama Universitas]]`

Mengubahnya di skrip lebih aman daripada di Word, karena menjalankan ulang
skrip akan menimpa hasil edit manual. Ubah `meta` di `build_content()`.

## Verifikasi

```bash
./scripts/14_run_tests.sh
```

Dua tes menjaga laporan:

- `test_report_docx_artifact` — angka inti, empat container, 12 entri pustaka
  benar-benar ada di dalam `.docx`.
- `test_report_citations_ordered` — sitasi urut 1..n sesuai kemunculan dan
  setiap nomor yang dikutip terdaftar di daftar pustaka.

## Batasan yang dinyatakan terbuka

Laporan menyebutkan sendiri bahwa:

- klaster adalah multi-container pada **satu host**, bukan multi-mesin;
- tidak ada NameNode HA dan tidak ada YARN;
- waktu kueri **tidak** dipakai sebagai bukti skalabilitas, karena replika
  identik dikompresi hampir sempurna oleh Parquet + zstd;
- dataset Kaggle tidak punya artikel ilmiah resmi, sehingga tidak diklaim
  identik dengan basis data longsor mana pun.
