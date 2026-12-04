# Pemilihan Dataset

## Ringkasan

| Aspek | Nilai |
|---|---|
| Nama | Nepal Landslide and Flood Historical Data |
| Format | CSV tabular, 1 header + 210.197 baris |
| Ukuran | 15.780.256 byte (15,0 MiB) |
| SHA-256 | `a7d4ac25da906c372f93ce75be57d830bfb2003a7eadfcc4be7d274dd0015b5a` |
| Kolom | 12 |
| Rentang waktu | 1 Januari 1982 – 31 Desember 2019 |
| Cakupan wilayah | 77 district di Nepal |
| Lisensi batas wilayah | CC BY 4.0 (LocalBoundaries / Open Knowledge Nepal) |
| Simulasi volume | 100x (21.019.700 baris) |

## Alasan Pemilihan

1. **Tabular dan semi-terstruktur.** CSV dengan header, satu baris per observasi, dan tipe kolom konsisten (numerik, tanggal, kategorikal, biner). Sesuai kriteria format tugas.
2. **Jumlah atribut memadai.** 12 atribut, melebihi syarat minimal 5. Delapan atribut bervariasi; empat kolom curah hujan konstan nol dan tetap dipertahankan sebagai bukti audit. Rincian ada di `docs/data-quality.md`.
3. **Cocok untuk pipeline big data.** Ukuran awal 210.197 baris cukup kecil untuk iterasi cepat, tetapi dapat diperbesar hingga 100x (21 juta baris, 1,62 GB) untuk menguji skalabilitas HDFS, Spark, dan Iceberg secara nyata.
4. **Pertanyaan analitik berlapis.** Mendukung analitik deskriptif (komposisi dan tren), spasial (peta choropleth per district/provinsi), diagnostik (musiman dan asosiasi suhu non-kausal), serta prediktif ilustratif (Holt-Winters).
5. **Kualitas data yang menantang namun jujur.** Dataset mengandung duplikasi masif (40.716 baris positif menjadi 2.365 event unik) sehingga menjadi bahan nyata untuk demonstrasi deduplikasi dan audit kualitas, bukan data mainan yang sudah bersih.
6. **Batasan yang jelas.** Tidak ada koordinat titik, tren positif hanya 2011-2019, dan curah hujan seluruhnya nol. Batasan ini didokumentasikan dan tidak ditutupi, sehingga klaim analitik dapat dipertanggungjawabkan.

## Kesesuaian dengan Kriteria Tugas

| # | Kriteria | Status | Bukti |
|---:|---|---|---|
| 1 | Dataset tabular/semi-terstruktur | Terpenuhi | CSV 12 kolom, header konsisten |
| 2 | Minimal 5 atribut | Terpenuhi (12 atribut) | `docs/data-quality.md` |
| 3 | Simulasi volume minimal 100x | Terpenuhi | `docs/volume-scaling.md`, 21.019.700 baris |
| 4 | Pipeline pengolahan terdistribusi | Terpenuhi | HDFS 2 DataNode + Spark + Iceberg |
| 5 | Analitik dan visualisasi | Terpenuhi | 20 figure + dashboard interaktif |
| 6 | Bukti eksekusi | Terpenuhi | `output/evidence/`, 16 tes lulus |

## Status terhadap Daftar Dataset Dosen

> **Bagian ini menunggu konfirmasi.** Isi dengan salah satu:
>
> - **(a)** Dataset tercantum dalam daftar dataset yang dilampirkan dosen; sebutkan nomor urut/padanan namanya.
> - **(b)** Dataset berada di luar daftar tetapi telah mendapat persetujuan; sebutkan tanggal dan bentuk persetujuan.
>
> Selama status ini belum dipastikan, dokumen hanya mengklaim kesesuaian teknis (format, atribut, volume), bukan kesesuaian administratif.

## Sumber dan Lisensi

- Dataset kejadian: Nepal Landslide and Flood Historical Data (berkas lokal, tidak disertakan di repository).
- Batas administrasi: LocalBoundaries / Open Knowledge Nepal, lisensi **CC BY 4.0**.
  - District: `https://localboundries.oknp.org/data/district/nepal.geojson`
  - Provinsi: `https://localboundries.oknp.org/data/province/nepal.geojson`
- Checksum dan ukuran batas wilayah dikunci di `env.sh` dan diverifikasi setiap run.

## Catatan Integritas Data

- Berkas asli tidak diubah. Pipeline menyalin ke `data/raw/nepal_disaster.csv` dan memverifikasi SHA-256 sebelum dipakai.
- Dataset asli dan turunannya tidak di-commit ke Git (lihat `.gitignore`).
- Seluruh angka pada `docs/results.md` berasal dari data asli, bukan dari tabel simulasi volume.
