# Audit Kualitas Data

## Ringkasan

| Pemeriksaan | Hasil |
|---|---|
| Baris data | 210.197 |
| Kolom | 12 |
| Sel kosong / baris malformed | Tidak ditemukan |
| Rentang tanggal | 1982-01-01 sampai 2019-12-31 |
| District pada baris positif | 77 |
| Baris `No Event` | 169.481 |
| Baris `Landslide` | 21.164 |
| Baris `Flood` | 19.552 |
| Baris `event_occurred=1` | 40.716 |
| Grain unik `(date,district)` | 2.281 |
| Grain unik `(date,district,event_type)` | 2.365 |
| Event Landslide unik | 1.276 |
| Event Flood unik | 1.089 |
| District-hari dengan kedua tipe | 84 |
| Baris identik di seluruh data | 3.888 |
| Baris positif unik penuh | 36.842 |

## Temuan Penting

1. **Baris mentah bukan jumlah event.** Satu event dapat muncul puluhan kali. Contoh: `2017-08-11/morang` memiliki 299 baris dan 97 baris unik.
2. **Baris negatif tidak memiliki district.** Seluruh 169.481 baris `No Event` memakai `district="No Event"`, sehingga tidak dapat dipakai untuk analitik per district.
3. **Rentang waktu tidak simetris.** Baris positif hanya 2011-05-13 sampai 2019-12-12, sedangkan baris negatif mencakup 1982 sampai 2019. Tren 1982-2010 tidak dapat dihitung dari data positif.
4. **Curah hujan tidak dapat dipakai, suhu tersedia.** `precipitation` dan seluruh `rainfall_*` bernilai 0,0 pada semua baris, sehingga tidak ada dasar untuk analisis pengaruh hujan. Sebaliknya, kolom `t2m` dan `temp_7day_avg` terisi (rata-rata sekitar 21,8 °C pada baris positif) dan dipakai secara terbatas untuk diagnostik asosiatif suhu-event, bukan kausalitas.
5. **Tidak ada koordinat.** Dataset tidak memiliki latitude/longitude; peta titik tidak boleh dibuat tanpa data eksternal.
6. **Duplikasi harus ditangani sebelum analitik.** Deduplikasi memakai `(event_date, district, event_type)`, dengan `raw_row_count` sebagai metadata asal.

## Pemenuhan Kriteria Atribut

Kriteria tugas meminta minimal 5 atribut. Dataset memiliki **12 atribut**:

| # | Kolom | Tipe | Status |
|---:|---|---|---|
| 1 | `T2M` | numerik | Bervariasi (4.081 nilai unik) |
| 2 | `precipitation` | numerik | Konstan nol |
| 3 | `date` | tanggal | Bervariasi (13.879 tanggal unik) |
| 4 | `district` | kategorikal | Bervariasi (78 nilai, 77 district + `No Event`) |
| 5 | `event_type` | kategorikal | Bervariasi (3 nilai) |
| 6 | `event_occurred` | biner | Bervariasi (0/1) |
| 7 | `landslide_occurred` | biner | Bervariasi (0/1) |
| 8 | `flood_occurred` | biner | Bervariasi (0/1) |
| 9 | `rainfall_3day_sum` | numerik | Konstan nol |
| 10 | `rainfall_7day_sum` | numerik | Konstan nol |
| 11 | `rainfall_30day_sum` | numerik | Konstan nol |
| 12 | `temp_7day_avg` | numerik | Bervariasi (50.292 nilai unik) |

Dari 12 atribut, **8 bervariasi** dan 4 konstan nol. Jumlah atribut tetap 12 meskipun 4 di antaranya tidak informatif; kriteria minimal 5 atribut terpenuhi dengan margin lebar. Kolom curah hujan tetap dipertahankan sebagai bukti audit bahwa sumber memang tidak menyediakan nilai hujan, bukan dihapus agar terlihat lebih rapi.

Tabel dataset juga memenuhi kriteria format: **tabular/semi-terstruktur** (CSV dengan header, satu baris per observasi, tipe kolom konsisten).

## Batas Analitik

Analitik yang dapat dipertanggungjawabkan:

- Distribusi jumlah event unik per tipe.
- Jumlah event unik per tahun dan bulan pada 2011-2019.
- Jumlah dan komposisi event per district pada baris positif.
- Konsentrasi musiman per district (share Juni-September, bulan puncak).
- Asosiasi suhu-event secara non-kausal (korelasi mentah dan deseasonalisasi).
- Forecast deret waktu ilustratif dengan baseline musiman dan backtest.
- Audit duplikasi, label, dan cakupan data.
- Demonstrasi metadata dan snapshot Iceberg.

Analitik yang tidak boleh dilakukan tanpa data tambahan:

- Tingkat risiko atau kerentanan per district.
- Klaim kausalitas cuaca terhadap bencana.
- Tren bencana 1982-2010.
- Perbandingan laju antarwilayah yang tidak memperhitungkan cakupan dan pelaporan.
