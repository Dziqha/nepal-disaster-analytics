# Pipeline Big Data HDFS–Spark–Iceberg untuk Analitik Bencana Longsor dan Banjir Nepal dengan Simulasi Volume 100×

**LAPORAN EKSPERIMEN**

Mata Kuliah [[Nama Mata Kuliah]]  ·  Kelas [[Kelas]]  ·  Dosen [[Nama Dosen]]

## Anggota

| No | Nama | NIM |
|---:|---|---|
| 1 | [[Nama Anggota 1]] | [[NIM]] |
| 2 | [[Nama Anggota 2]] | [[NIM]] |
| 3 | [[Nama Anggota 3]] | [[NIM]] |
| 4 | [[Nama Anggota 4]] | [[NIM]] |
| 5 | [[Nama Anggota 5]] | [[NIM]] |

**[[Program Studi]]**  
**[[Fakultas]]**  
**[[Nama Universitas]]**  

Desember 2026


## 1. Judul Eksperimen dan Pembagian Peran

Eksperimen ini membangun dan menguji sebuah pipeline big data sederhana namun lengkap: berkas CSV bencana Nepal dimasukkan ke HDFS, dibaca oleh Spark, disimpan sebagai tabel Apache Iceberg berformat Parquet, lalu dianalisis hingga menghasilkan angka agregat, peta, dan dashboard. Bagian pengujian utama adalah **simulasi volume 100×**: dataset yang sama direplikasi hingga 21.019.700 baris untuk melihat apakah kesimpulan analitik tetap sama.

Judul yang dipakai dalam laporan ini:

> **Pipeline Big Data HDFS–Spark–Iceberg untuk Analitik Bencana Longsor dan Banjir Nepal dengan Simulasi Volume 100×**

Pekerjaan dibagi ke dalam lima peran. Setiap peran disertai bukti berkas di repositori, sehingga kontribusi dapat ditelusuri, bukan hanya dinyatakan.

**Tabel 1. Pembagian peran anggota dan bukti kontribusi**

| Peran | Nama (NIM) | Tanggung jawab | Bukti di repositori |
| --- | --- | --- | --- |
| Koordinator eksperimen | [[Nama Anggota 1]] | Merancang variabel eksperimen, menyusun jadwal, menjaga agar setiap klaim sesuai bukti. | `docs/demo-script.md`, `docs/presentation.md` |
| Data engineer | [[Nama Anggota 2]] | Menyiapkan HDFS, unggah data, skema Iceberg, dan generator simulasi volume. | `jobs/ingest_raw.py`, `jobs/generate_volume.py`, `sql/` |
| Analis data | [[Nama Anggota 3]] | Deduplikasi, agregasi, diagnostik musiman dan suhu, serta forecast ilustratif. | `jobs/build_curated.py`, `run_analytics.py`, `run_forecast.py` |
| Visualisasi dan dashboard | [[Nama Anggota 4]] | Peta choropleth 77 district, 19 figure analitik, dan dashboard Plotly satu berkas. | `jobs/make_district_map.py`, `make_advanced_figures.py`, `make_interactive_dashboard.py` |
| Dokumentasi dan demo | [[Nama Anggota 5]] | Menyusun laporan, mengumpulkan bukti eksekusi, dan menyiapkan demo satu perintah. | `docs/`, `scripts/15_collect_evidence.sh`, `scripts/22_demo.sh` |


## 2. Latar Belakang

Nepal terletak di jalur Himalaya dengan relief sangat curam dan diterpa musim monsun yang berlangsung sekitar Juni hingga September. Kombinasi lereng terjal, batuan lapuk, dan hujan berintensitas tinggi menjadikan longsor ancaman yang berulang setiap tahun. Studi terhadap kejadian 2011–2020 mencatat bahwa 93,26% longsor di Nepal terjadi pada musim hujan [1], sejalan dengan pola jangka panjang yang dilaporkan Petley dkk. [2]. Pola musiman inilah yang membuat bencana di Nepal menumpuk pada bulan-bulan yang sama setiap tahun, sehingga data historisnya menantang untuk dianalisis.

Pemanfaatan big data untuk pengurangan risiko bencana telah diusulkan sebagai arah baru, baik pada tataran kebijakan dan ketahanan [3] maupun pada sektor pertanian yang paling terpapar bencana iklim [4]. Meskipun demikian, manfaat tersebut bergantung pada seberapa rapi kejadian bencana tercatat. Pada dataset yang dipakai dalam eksperimen ini, kerapian itu justru menjadi persoalan utama: dari 210.197 baris observasi hanya 40.716 yang bertanda kejadian, dan setelah dideduplikasi pada grain tanggal–district–tipe hanya tersisa 2.365 kejadian unik. Artinya satu kejadian rata-rata tercatat sekitar 17,2 kali. Angka-angka ini merupakan hasil pengukuran sendiri pada eksperimen, bukan kutipan.

Sebagian besar kajian bencana Nepal berfokus pada pemetaan kerentanan dengan pembelajaran mesin dan data spasial statis [5], [6]. Yang lebih jarang dibahas adalah rekayasa data di belakangnya: bagaimana data mentah yang duplikatif dan volumenya terus bertambah diproses secara reprodusibel, diaudit, dan tetap menghasilkan kesimpulan yang sama. Celah inilah yang diisi oleh eksperimen ini. Alih-alih menambah model prediksi baru, eksperimen menempatkan perhatian pada **pipeline**: penyimpanan terdistribusi, format tabel dengan metadata dan snapshot, serta pengujian idempotensi saat volume data diperbesar.

Ada dua alasan teknis mengapa pendekatan ini relevan. Pertama, sistem berkas terdistribusi seperti HDFS dirancang untuk menahan kegagalan perangkat keras melalui replikasi blok [7], [8]. Kedua, format tabel terbuka seperti Apache Iceberg memisahkan data fisik dari metadata, sehingga penulisan bersifat atomik, dapat dilacak melalui snapshot, dan dapat dibaca oleh beberapa mesin analitik sekaligus [9]. Kombinasi keduanya memungkinkan sebuah pipeline menjelaskan bukan hanya *apa* hasilnya, tetapi juga *dari versi data mana* hasil itu berasal.

Mesin komputasi yang dipakai adalah Apache Spark, yang menyatukan pemrosesan batch dan kueri SQL dalam satu engine dan telah menjadi standar de facto untuk pemrosesan data skala besar [10]. Dengan demikian, pertanyaan penelitian eksperimen ini dirumuskan sebagai berikut.

1. **PP1.** Apakah pipeline HDFS–Spark–Iceberg dapat memproses dataset bencana Nepal dari berkas mentah hingga tabel analitik yang konsisten?
2. **PP2.** Apakah hasil analitik tetap identik ketika volume data diperbesar 100 kali?
3. **PP3.** Bagaimana pertumbuhan jumlah baris, ukuran berkas, dan waktu ingest terhadap pertumbuhan skala tersebut?

Tujuan eksperimen: membangun pipeline tersebut, mengukur perilakunya pada skala 1×, 10×, dan 100×, lalu melaporkan hasilnya secara jujur termasuk bagian yang tidak mendukung dugaan awal. Kontribusi yang ditawarkan ada tiga: (i) pipeline yang dapat direproduksi dengan satu perintah, (ii) bukti idempotensi deduplikasi pada 21.019.700 baris, dan (iii) kumpulan bukti eksekusi yang tersimpan sebagai artefak, bukan hanya tangkapan layar.


## 3. Data yang Digunakan

Dataset yang dipakai adalah **Nepal Landslide and Flood Historical Data**, sebuah berkas CSV tabular yang memuat observasi harian kondisi cuaca dan penanda kejadian longsor maupun banjir di 77 district Nepal pada rentang 1982–2019 [11]. Berkas asli disalin ke dalam proyek tanpa diubah, dan integritasnya dikunci dengan SHA-256 sebelum dipakai.

**Tabel 2. Profil dataset**

| Aspek | Nilai |
| --- | --- |
| Nama | Nepal Landslide and Flood Historical Data |
| Format | CSV tabular, 1 baris header |
| Jumlah baris | 210.197 baris data |
| Jumlah kolom | 12 kolom |
| Ukuran berkas | 15,8 MB (15.780.256 byte) |
| SHA-256 | `a7d4ac25da906c372f93ce75be57d830bfb2003a7eadfcc4be7d274dd0015b5a` |
| Rentang waktu | 1 Januari 1982 – 31 Desember 2019 |
| Cakupan wilayah | 77 district di Nepal |
| Sumber | Kaggle: anittharu/nepal-landslide-and-flood-historical-data [11] |
| Lisensi batas wilayah | CC BY 4.0, LocalBoundaries / Open Knowledge Nepal [12] |

Dua belas atribut tersebut tidak semuanya informatif. Delapan atribut bervariasi, sedangkan empat atribut curah hujan bernilai nol pada seluruh baris. Kolom yang konstan tetap dipertahankan sebagai bukti audit: menghapusnya akan menyembunyikan fakta bahwa sumber data memang tidak menyediakan nilai hujan, bukan bahwa pipeline gagal membacanya.

**Tabel 3. Atribut dataset dan status informatifnya**

| Atribut | Tipe | Status | Keterangan |
| --- | --- | --- | --- |
| `T2M` | numerik | bervariasi | Suhu udara 2 m (derajat Celsius) |
| `precipitation` | numerik | **konstan nol** | Tidak informatif pada sumber |
| `date` | tanggal | bervariasi | Tanggal observasi |
| `district` | kategorikal | bervariasi | 77 district; baris negatif memakai `No Event` |
| `event_type` | kategorikal | bervariasi | Landslide, Flood, atau No Event |
| `event_occurred` | biner | bervariasi | 1 bila ada kejadian, 0 bila tidak |
| `landslide_occurred` | biner | bervariasi | Penanda longsor |
| `flood_occurred` | biner | bervariasi | Penanda banjir |
| `rainfall_3day_sum` | numerik | **konstan nol** | Tidak informatif pada sumber |
| `rainfall_7day_sum` | numerik | **konstan nol** | Tidak informatif pada sumber |
| `rainfall_30day_sum` | numerik | **konstan nol** | Tidak informatif pada sumber |
| `tem` | numerik | bervariasi | Suhu rata-rata; duplikat dari `T2M` |

*Delapan atribut bervariasi dan empat konstan nol. Kriteria tugas meminta minimal 5 atribut, sehingga terpenuhi dengan margin lebar.*

Tahap paling menentukan dalam pengolahan data adalah deduplikasi. Tabel berikut menunjukkan penyusutan jumlah baris beserta alasannya.

**Tabel 4. Penyusutan baris dari data mentah hingga kejadian unik**

| Tahap | Baris | Keterangan |
| --- | ---: | --- |
| CSV mentah | 210.197 | Seluruh observasi, termasuk hari tanpa kejadian |
| Baris positif (`event_occurred=1`) | 40.716 | 169.481 baris sisanya adalah `No Event` |
| Kejadian unik (`curated_events`) | 2.365 | Hasil deduplikasi grain (tanggal, district, tipe kejadian) |

*Rasio deduplikasi: 17,2 baris positif per kejadian. Tanpa deduplikasi, setiap angka analitik akan membengkak sebesar rasio tersebut.*

Komposisi kejadian unik cukup seimbang: **1.276 longsor (53,95%)** dan **1.089 banjir (46,05%)**. Sebaran bulanan sangat timpang; puncaknya jatuh pada bulan Juli dan secara agregat 91,97% kejadian terjadi pada Juni–September. Pola ini konsisten dengan temuan literatur bahwa longsor di Nepal didominasi musim hujan [1].

Untuk menguji perilaku pada volume besar, dataset direplikasi secara deterministik. Setiap salinan diberi kolom tambahan `replica_id`, sedangkan dua belas kolom asli tidak diubah satu nilai pun. Metode ini dipilih karena dataset asli adalah data historis yang tidak dapat ditambah kejadiannya; yang bisa diuji adalah beban sistem ketika volume bertambah, bukan jumlah kejadian nyata. Hasilnya dirangkum pada tabel berikut.

**Tabel 5. Hasil simulasi volume pada tiga skala**

| Skala | Baris | Baris positif | CSV | Parquet di HDFS | Ingest | Event unik |
| :---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1× | 210.197 | 40.716 | 16,0 MB | 1,6 MB | 11,4 s | 2.365 |
| 10× | 2.101.970 | 407.160 | 159,9 MB | 6,1 MB | 14,2 s | 2.365 |
| 100× | 21.019.700 | 4.071.600 | 1,62 GB | 48,9 MB | 48,3 s | 2.365 |

*Tabel volume total berisi 23.331.867 baris dan disimpan terpisah dari tabel analitik agar angka pada dataset asli tetap sah. CSV skala 1× sedikit lebih besar dari berkas asli karena memuat kolom tambahan `replica_id`.*

Perlu ditegaskan bahwa dataset ini berasal dari halaman Kaggle [11] dan **tidak memiliki artikel ilmiah resmi** yang mendeskripsikan metode pembuatannya. Karena itu laporan ini tidak mengklaim bahwa berkas tersebut identik dengan basis data longsor mana pun. Kaitan dengan literatur [1], [2] hanya pada kemiripan cakupan: keduanya membahas kejadian longsor dan banjir di Nepal pada periode yang berdekatan. Keterbatasan ini dicatat agar pembaca tidak menyimpulkan adanya validasi eksternal yang sebenarnya tidak dilakukan.


## 4. Arsitektur Klaster dan Testbed

Klaster dijalankan sebagai empat container Podman pada satu host dengan satu jaringan bridge. Topologi dan alokasi perannya ditunjukkan pada Gambar 1, sedangkan alur data dari berkas mentah hingga tabel analitik ditunjukkan pada Gambar 2.

![Gambar 1](../output/figures/architecture_testbed.png)

**Gambar 1. Topologi klaster: satu NameNode, dua DataNode, dan satu node Spark di dalam jaringan bridge Podman pada host tunggal.**

![Gambar 2](../output/figures/architecture_dataflow.png)

**Gambar 2. Alur data dari CSV sumber hingga tabel `curated_events`, termasuk jalur uji volume yang deduplikasinya tetap menghasilkan jumlah kejadian yang sama.**


### 4.1 Spesifikasi Perangkat Keras dan Host

Seluruh komponen berjalan pada satu komputer. Ini pilihan sadar dengan konsekuensi yang dinyatakan terbuka pada subbagian batasan.

**Tabel 6. Spesifikasi host**

| Komponen | Spesifikasi |
| --- | --- |
| Prosesor | AMD Ryzen 5 5600H with Radeon Graphics (6 inti / 12 thread) |
| Memori | 15 GB |
| Penyimpanan | NVMe SSD 476,9 GB INTEL SSDPEKNU512GZ (partisi proyek 64 GB) |
| Sistem operasi | CachyOS |
| Kernel | 7.3.7-2-cachyos |
| Runtime container | podman version 6.2.1 |
| Jaringan | Podman bridge `nepal-net`, subnet 10.89.0.0/24 |


### 4.2 Teknologi Penyimpanan dan Format Tabel

**Tabel 7. Tumpukan teknologi penyimpanan**

| Lapisan | Teknologi | Peran dalam eksperimen |
| --- | --- | --- |
| Sistem berkas terdistribusi | HDFS 3.3.6 | Menyimpan berkas CSV mentah dan warehouse; replikasi 2 pada dua DataNode |
| Format berkas | Apache Parquet + kompresi zstd | Penyimpanan kolumnar; ukuran pada skala 100× hanya 48,9 MB |
| Format tabel | Apache Iceberg 1.10.2 | Metadata tabel, skema, partisi, dan snapshot untuk audit |
| Katalog | Hadoop catalog | Metadata disimpan di HDFS, tanpa Hive Metastore eksternal |
| Mesin komputasi | Apache Spark 3.5.9 | Membaca CSV, menulis tabel Iceberg, menjalankan kueri SQL |
| Nama katalog | `iceberg` (database `nepal`) | Warehouse: `hdfs://namenode:9000/warehouse` |
| Partisi tabel volume | `scale` + `years(event_date)` | Memisahkan tiap skala dan tahun agar tidak saling menimpa |


### 4.3 Konfigurasi Container dan Jaringan

**Tabel 8. Daftar container, image, peran, dan port**

| Container | Image | Peran | Port (host) |
| --- | --- | --- | :---: |
| `nepal-namenode` | `localhost/nepal-hadoop:3.3.6` | Menyimpan metadata HDFS dan mengoordinasikan blok | 9000 (RPC), 9870 (UI) |
| `nepal-datanode1` | `localhost/nepal-hadoop:3.3.6` | Menyimpan blok data dan replikanya | 9864 (UI) |
| `nepal-datanode2` | `localhost/nepal-hadoop:3.3.6` | Menyimpan blok data dan replikanya | 9865 (UI) |
| `nepal-spark` | `localhost/nepal-spark:3.5.9-iceberg-1.10.2` | Menjalankan job PySpark dan kueri SQL | 4040 (Spark UI) |

Keempat container berada pada jaringan bridge yang sama sehingga dapat saling merujuk dengan nama layanan; Spark membaca HDFS melalui `hdfs://namenode:9000`. Faktor replikasi ditetapkan 2, artinya setiap blok disimpan pada dua DataNode berbeda. Nilai ini sengaja dipilih agar keberadaan dua replika dapat dibuktikan langsung melalui `hdfs fsck`, yang melaporkan `Live_repl=2` untuk setiap blok.


### 4.4 Konfigurasi Parameter Eksekusi

**Tabel 9. Parameter eksekusi Spark pada dua jalur**

| Parameter | Pipeline analitik | Job simulasi volume |
| --- | :---: | :---: |
| Master | `local[4]` | `local[8]` |
| Driver memory | 2 GB | 3 GB |
| Executor memory | 2 GB | 3 GB |
| `spark.sql.shuffle.partitions` | 8 | 32 |
| Adaptive query execution | aktif | aktif |
| `spark.sql.catalogImplementation` | `in-memory` | `in-memory` |

*Jalur volume memakai sumber daya lebih besar karena harus menulis hingga 21.019.700 baris dalam satu job.*


### 4.5 Batasan Arsitektur

Beberapa batasan perlu dinyatakan agar arsitektur tidak ditafsirkan melebihi kemampuannya.

- Klaster bersifat **multi-node logis pada satu host fisik**, bukan beberapa mesin atau mesin virtual terpisah. Bukti yang sah adalah keberadaan dua replika blok pada dua container DataNode, bukan ketahanan terhadap kegagalan satu mesin.
- Tidak ada NameNode High Availability. Bila container NameNode mati, klaster tidak dapat melayani permintaan sampai dinyalakan kembali.
- Tidak ada YARN atau ResourceManager. Spark berjalan dengan master lokal di dalam container, sehingga alokasi sumber daya tidak dikelola oleh pengelola klaster.
- Fokus eksperimen adalah integrasi dan konsistensi hasil, **bukan** benchmark kinerja. Karena itu angka waktu tidak boleh dipakai untuk membandingkan kinerja perangkat keras lain.


## 5. Variabel Eksperimen

Eksperimen ini memperlakukan skala volume sebagai variabel bebas utama, dengan integritas hasil analitik sebagai variabel terikat yang paling penting. Definisi operasional setiap variabel beserta sumber angkanya dirangkum pada Tabel 10, sehingga setiap nilai dapat ditelusuri kembali ke berkas hasil.

**Tabel 10. Definisi operasional variabel eksperimen**

| Jenis | Variabel | Definisi operasional | Sumber angka |
| --- | --- | --- | --- |
| Independen | Skala volume | Faktor replikasi dataset: 1×, 10×, 100× | `scales[].scale` |
| Independen | Paralelisme Spark | Jumlah thread master lokal: `local[4]` atau `local[8]` | `scripts/21_benchmark_volume.sh` |
| Dependen | Jumlah baris | Baris fisik yang tersimpan pada tabel Iceberg | `scales[].rows` |
| Dependen | Volume berkas | Ukuran CSV sumber dan Parquet hasil di HDFS | `csv_bytes`, `hdfs_bytes` |
| Dependen | Waktu ingest | Detik dari mulai menulis hingga verifikasi jumlah baris | `ingest_seconds` |
| Dependen | Waktu kueri | Detik kueri agregasi dan dedup, setelah warmup | `seconds.*` |
| Dependen | Integritas hasil | Jumlah kejadian unik hasil deduplikasi; harus tetap 2.365 | `deduped_events` |
| Kontrol | Dataset dan kode | SHA-256 dataset tetap; skrip dan konfigurasi tidak diubah | `env.sh`, repositori |
| Kontrol | Replikasi HDFS | Faktor replikasi ditetapkan 2 pada semua skala | `hdfs-site.xml` |
| Pengganggu | Cache dan pemanasan JVM | Dikendalikan dengan satu kueri pemanasan dan best-of-3 | `jobs/benchmark_volume.py` |
| Pengganggu | Kompresi replika | Replika identik memampatkan Parquet; dilaporkan sebagai byte per baris | `hdfs_bytes_per_row` |

Dari definisi tersebut, hipotesis eksperimen dirumuskan sebagai berikut.

- **H1 — Pertumbuhan volume bersifat linear.** Jumlah baris dan ukuran CSV pada skala 100× diperkirakan mendekati 100 kali baseline 1×.
- **H2 — Waktu ingest tumbuh sublinear.** Penambahan baris tidak sebanding dengan penambahan waktu karena biaya tetap (startup JVM, perencanaan kueri) mendominasi pada skala kecil.
- **H3 — Integritas hasil terjaga.** Deduplikasi pada skala apa pun tetap menghasilkan 2.365 kejadian unik.

Satu hal yang sengaja **tidak** dihipotesiskan adalah pertumbuhan waktu kueri secara linear. Replika pada simulasi ini identik, sehingga Parquet dengan zstd memampatkan data berulang hampir sempurna; waktu kueri yang relatif datar adalah konsekuensi yang diperkirakan, bukan kegagalan pengukuran. Karena itu kesimpulan tentang skalabilitas dibangun dari jumlah baris, ukuran berkas, dan waktu ingest, bukan dari waktu kueri.


### 5.1 Rancangan Pengukuran dan Ancaman Validitas

Setiap skala diukur dengan prosedur yang sama: satu kueri pemanasan untuk memuat metadata dan menghangatkan JVM, lalu tiga pengulangan dan nilai terbaik yang dipakai. Pendekatan best-of-3 dipilih karena yang ingin dilaporkan adalah biaya komputasi, bukan variasi yang disebabkan proses lain di host.

Tiga ancaman validitas yang sudah diantisipasi:

- **Efek pemanasan.** Pengukuran pertama selalu lebih lambat karena JVM dan cache belum siap; karena itu dibuang dan tidak masuk perhitungan.
- **Kompresi data berulang.** Replika identik membuat ukuran Parquet tumbuh jauh lebih lambat daripada CSV. Ini dilaporkan terbuka melalui kolom byte per baris agar pembaca tidak salah menafsirkan.
- **Beban host yang bervariasi.** Host yang sama juga menjalankan container lain, sehingga waktu dapat bergeser antar run. Karena itu angka waktu dilaporkan sebagai indikasi, sedangkan angka baris dan ukuran bersifat deterministik dan dapat diverifikasi ulang.


## 6. Ringkasan Hasil dan Kesimpulan

Hasil lengkap eksperimen disajikan pada Tabel 11. Angka pada tabel tersebut dibaca langsung dari berkas hasil pengukuran, bukan diketik ulang.

**Tabel 11. Ringkasan hasil pada tiga skala**

| Skala | Baris | CSV | Parquet | Ingest (relatif) | Kueri (relatif) | Event unik |
| :---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1× | 210.197 | 16,0 MB | 1,6 MB | 11,4 s (1,00×) | 1,00× | 2.365 |
| 10× | 2.101.970 | 159,9 MB | 6,1 MB | 14,2 s (1,25×) | 0,71× | 2.365 |
| 100× | 21.019.700 | 1,62 GB | 48,9 MB | 48,3 s (4,24×) | 1,09× | 2.365 |

*Angka dalam tanda kurung adalah rasio terhadap skala 1×. Kueri relatif dihitung dari jumlah waktu empat kueri benchmark.*

Tiga temuan utama:

- **Deduplikasi adalah pekerjaan terbesar, bukan analitiknya.** 40.716 baris positif hanya mewakili 2.365 kejadian, atau 17,2 baris per kejadian. Tanpa tahap ini, setiap angka analitik akan membengkak sebesar rasio tersebut.
- **Pola musiman sangat kuat.** 91,97% kejadian terjadi pada Juni–September dengan puncak pada bulan Juli, sejalan dengan literatur [1].
- **Asosiasi suhu menipu bila tidak deseasonalisasi.** Korelasi Pearson mentah tercatat 0,44, tetapi setelah pola musim dikeluarkan nilainya menjadi -0,16. Hubungan suhu–kejadian karena itu sebagian besar merupakan efek musim, dan tidak boleh ditafsirkan sebagai kausalitas.

Terhadap ketiga hipotesis: **H1 diterima**, karena pada skala 100× jumlah baris mencapai 21.019.700 atau 100,0 kali baseline dan ukuran CSV 101,18 kali baseline. **H2 diterima**, karena waktu ingest hanya tumbuh 4,24 kali untuk data 100 kali lebih banyak. **H3 diterima**, karena ketiga skala menghasilkan tepat 2.365 kejadian unik setelah deduplikasi.

Dengan demikian jawaban atas pertanyaan penelitian adalah: pipeline HDFS–Spark–Iceberg berhasil memproses dataset dari berkas mentah hingga tabel analitik (PP1); hasil analitik tetap identik pada pembesaran 100 kali (PP2); dan pertumbuhan volume terlihat jelas pada jumlah baris, ukuran berkas, serta waktu ingest, sementara waktu kueri relatif datar akibat kompresi replika identik (PP3).

Kesimpulan yang dapat dipertanggungjawabkan: pipeline ini **idempoten terhadap volume** — memperbesar input tidak mengubah kesimpulan analitik. Yang berubah hanyalah beban penyimpanan dan waktu ingest. Seluruh klaim di laporan ini didukung artefak pada `output/evidence/` dan dapat diperiksa ulang dengan menjalankan `./scripts/22_demo.sh`.


## Daftar Pustaka

[1] R. KC, K. Sharma, B. K. Dahal, M. Aryal, and M. Subedi, “Study of the spatial distribution and the temporal trend of landslide disasters that occurred in the Nepal Himalayas from 2011 to 2020,” *Environmental Earth Sciences*, vol. 83, no. 1, art. 42, 2024, doi: 10.1007/s12665-023-11347-7.

[2] D. N. Petley, G. J. Hearn, and A. Hart, “Trends in landslide occurrence in Nepal,” *Natural Hazards*, vol. 43, no. 1, pp. 23–44, 2007, doi: 10.1007/s11069-006-9100-3.

[3] S. Z. S. Abdalla, “Data-driven innovations in disaster risk management: Advancing resilience and sustainability through big data analytics,” *Progress in Disaster Science*, vol. 27, art. 100451, 2025, doi: 10.1016/j.pdisas.2025.100451.

[4] C. Wang, Y. Gao, A. Aziz, and G. A. Ogunmola, “Agricultural disaster risk management and capability assessment using big data analytics,” *Big Data*, vol. 10, no. 3, pp. 246–261, 2022, doi: 10.1089/big.2020.0411.

[5] N. Thapa, K. Uddin, and R. B. Thapa, “Flood and landslide susceptibility assessment and multi hazard interaction mapping using machine learning and GIS for sustainable settlement planning in Nepal,” *Discover Geoscience*, vol. 4, no. 1, 2026, doi: 10.1007/s44288-026-00670-8.

[6] L. Pathak, “A multi-model statistical, machine learning, and deep learning framework for landslide susceptibility in Nepal’s mid-hills,” *Discover Hazards*, vol. 2, no. 1, 2026, doi: 10.1007/s44475-026-00029-0.

[7] S. Ghemawat, H. Gobioff, and S.-T. Leung, “The Google file system,” in *Proc. 19th ACM Symp. Operating Systems Principles (SOSP)*, 2003, pp. 29–43, doi: 10.1145/945445.945450.

[8] K. Shvachko, H. Kuang, S. Radia, and R. Chansler, “The Hadoop Distributed File System,” in *Proc. IEEE 26th Symp. Mass Storage Systems and Technologies (MSST)*, 2010, pp. 1–10, doi: 10.1109/MSST.2010.5496972.

[9] M. Armbrust, A. Ghodsi, R. Xin, and M. Zaharia, “Lakehouse: A new generation of open platforms that unify data warehousing and advanced analytics,” in *Proc. 11th Conf. Innovative Data Systems Research (CIDR)*, 2021.

[10] M. Zaharia *et al.*, “Apache Spark: A unified engine for big data processing,” *Communications of the ACM*, vol. 59, no. 11, pp. 56–65, 2016, doi: 10.1145/2934664.

[11] anittharu, “Nepal Landslide and Flood Historical Data,” Kaggle. Accessed: Dec. 5, 2026. [Online]. Available: https://www.kaggle.com/datasets/anittharu/nepal-landslide-and-flood-historical-data

[12] Open Knowledge Nepal, “LocalBoundaries: District and province boundaries of Nepal,” Accessed: Dec. 5, 2026. [Online]. Available: https://localboundries.oknp.org/. License: CC BY 4.0.

