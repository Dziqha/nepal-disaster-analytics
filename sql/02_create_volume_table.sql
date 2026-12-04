-- Tabel khusus simulasi volume. Sengaja DIPISAH dari raw_events/curated_events
-- agar data asli (210.197 baris) dan angka analitik di docs/results.md tetap sah.
--
-- `replica_id` menandai salinan ke-berapa sebuah baris berasal. Nilai 12 kolom
-- asli tidak diubah, sehingga dedup grain (event_date, district, event_type)
-- tetap menghasilkan 2.365 event pada skala berapa pun.
--
-- PENTING: partisi memakai `scale` DAN `years(event_date)`. Tanpa `scale`,
-- ingest 10x akan menimpa partisi tahun yang sama milik 1x, sehingga benchmark
-- hanya menyisakan skala terakhir.

CREATE TABLE IF NOT EXISTS nepal.raw_events_volume (
  t2m DOUBLE,
  precipitation DOUBLE,
  event_date DATE,
  district STRING,
  event_type STRING,
  event_occurred INT,
  landslide_occurred INT,
  flood_occurred INT,
  rainfall_3day_sum DOUBLE,
  rainfall_7day_sum DOUBLE,
  rainfall_30day_sum DOUBLE,
  temp_7day_avg DOUBLE,
  replica_id INT,
  scale INT,
  source_file STRING,
  ingested_at TIMESTAMP
)
USING iceberg
PARTITIONED BY (scale, years(event_date))
TBLPROPERTIES (
  'format-version' = '2',
  'write.format.default' = 'parquet'
);
