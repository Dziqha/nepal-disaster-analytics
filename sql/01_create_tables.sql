CREATE DATABASE IF NOT EXISTS nepal;

CREATE TABLE IF NOT EXISTS nepal.raw_events (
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
  source_file STRING,
  ingested_at TIMESTAMP
)
USING iceberg
PARTITIONED BY (years(event_date))
TBLPROPERTIES (
  'format-version' = '2',
  'write.format.default' = 'parquet'
);

CREATE TABLE IF NOT EXISTS nepal.curated_events (
  event_date DATE,
  district STRING,
  event_type STRING,
  landslide_occurred INT,
  flood_occurred INT,
  raw_row_count BIGINT,
  ingested_at TIMESTAMP
)
USING iceberg
PARTITIONED BY (years(event_date))
TBLPROPERTIES (
  'format-version' = '2',
  'write.format.default' = 'parquet'
);
