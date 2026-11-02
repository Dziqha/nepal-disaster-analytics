# Data Batas Administratif Nepal

File `nepal_districts.geojson` dan `nepal_provinces.geojson` dipakai untuk visualisasi choropleth. Keduanya bukan bagian dari pipeline HDFS dan tidak menggantikan data utama.

Berkas GeoJSON tidak disertakan di repository. `scripts/16_download_boundaries.sh` mengunduh dan memverifikasi checksum kedua berkas sebelum peta dibuat.

## Sumber

- Nama: LocalBoundaries of Nepal
- Penerbit: Open Knowledge Nepal
- Halaman: https://localboundries.oknp.org/download/
- Lisensi data: Creative Commons Attribution 4.0 International (CC BY 4.0)
- Tanggal akses: 2026-10-27
- Last-Modified server: 2026-07-04

Batas district diturunkan dengan cara menggabungkan batas local level berdasarkan district. Situs menyebutkan bahwa tidak ada sumber district terpisah dengan atribut langsung.

## Berkas District

- URL: https://localboundries.oknp.org/data/district/nepal.geojson
- File: `nepal_districts.geojson`
- Jumlah fitur: 77 district
- Geometri: Polygon
- CRS: EPSG:4326
- Ukuran: 2.351.978 byte
- SHA-256: `2c77e563c9df54270744f2e2b19a69f91dc5ca0ce7800025c0323d8b01c00c2f`
- Properti: `DISTRICT`, `STATE_CODE`, `PR_NAME`

## Berkas Provinsi

- URL: https://localboundries.oknp.org/data/province/nepal.geojson
- File: `nepal_provinces.geojson`
- Jumlah fitur: 7 provinsi
- Geometri: Polygon
- CRS: EPSG:4326
- Ukuran: 6.208.164 byte
- SHA-256: `46d150cc6be4c1df295646a90f7f052afb87d94c9870bf5b99addf297679ab7a`
- Properti: `OBJECTID`, `PROVINCE`, `PR_NAME`

## Atribusi

Open Knowledge Nepal, *LocalBoundaries of Nepal*, CC BY 4.0, https://localboundries.oknp.org, diakses 2026-10-27.

Atribusi tersebut juga dicantumkan pada footer peta dan dokumentasi hasil.

## Normalisasi Nama District

Nama pada GeoJSON tidak selalu sama dengan nama pada dataset. Pemetaan yang dipakai job peta:

| GeoJSON | Dataset |
|---|---|
| CHITAWAN | chitwan |
| DHANUSHA | dhanusa |
| KABHREPALANCHOK | kavrepalanchok |
| MAKAWANPUR | makwanpur |
| NAWALPARASI_E | nawalparasi east |
| NAWALPARASI_W | nawalparasi west |
| RUKUM_E | rukum east |
| RUKUM_W | rukum west |

Semua 77 district harus cocok sebelum peta dibuat. Job akan berhenti jika ada district yang hilang atau berlebih.
