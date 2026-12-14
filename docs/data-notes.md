# Data notes

## NYC TLC yellow taxi, 2024 (RC-8)

- Source: https://d37ci6vzurychx.cloudfront.net/trip-data/yellow_tripdata_<YYYY-MM>.parquet (link pattern read from the TLC Trip Record Data page)
- Landing path: gs://ridecast-dev-landing/incoming/yellow/<YYYY-MM>/yellow_tripdata_<YYYY-MM>.parquet
- Loaded: 2026-12-10 by ingest/download_tlc.py running as rc-ingest. Row counts read from Parquet footers by ingest/profile_landing.py (no full download).

| Month | File | Size (bytes) | Rows | Row groups | Columns |
|---|---|---:|---:|---:|---:|
| 2024-01 | yellow_tripdata_2024-01.parquet | 49,961,641 | 2,964,624 | 3 | 19 |
| 2024-02 | yellow_tripdata_2024-02.parquet | 50,349,284 | 3,007,526 | 3 | 19 |
| 2024-03 | yellow_tripdata_2024-03.parquet | 60,078,280 | 3,582,628 | 4 | 19 |
| 2024-04 | yellow_tripdata_2024-04.parquet | 59,133,625 | 3,514,289 | 4 | 19 |
| 2024-05 | yellow_tripdata_2024-05.parquet | 62,553,128 | 3,723,833 | 4 | 19 |
| 2024-06 | yellow_tripdata_2024-06.parquet | 59,859,922 | 3,539,193 | 4 | 19 |
| 2024-07 | yellow_tripdata_2024-07.parquet | 52,299,432 | 3,076,903 | 3 | 19 |
| 2024-08 | yellow_tripdata_2024-08.parquet | 51,067,350 | 2,979,183 | 3 | 19 |
| 2024-09 | yellow_tripdata_2024-09.parquet | 61,170,186 | 3,633,030 | 4 | 19 |
| 2024-10 | yellow_tripdata_2024-10.parquet | 64,346,071 | 3,833,771 | 4 | 19 |
| 2024-11 | yellow_tripdata_2024-11.parquet | 60,658,709 | 3,646,369 | 4 | 19 |
| 2024-12 | yellow_tripdata_2024-12.parquet | 61,524,085 | 3,668,371 | 4 | 19 |
| **Total** | | 693,001,713 | 41,169,720 | | |

### Observations
- Bytes reconcile: sum of file sizes = `gcloud storage du -s gs://ridecast-dev-landing/incoming/yellow/` = 693,001,713.
- Schema: 19 columns in every 2024 month (no drift within the year). Column casing is inconsistent (`VendorID`, `Airport_fee`, `tpep_pickup_datetime`).
- Timestamps (`tpep_pickup_datetime`, `tpep_dropoff_datetime`) are `timestamp[us]` with no time zone: local New York time. Loading them as BigQuery TIMESTAMP would treat them as UTC.
- Money columns are `double`; cast to NUMERIC before summing revenue.
- Row groups: 3-4 per file, about 1M rows each (unit of parallelism for Spark, Sprint 3).
- Seasonality: Jan, Feb, Jul, Aug are the quietest months; Oct is the busiest.
- A month TLC hasn't published returns HTTP 403 (not 404) from CloudFront: S3 behind CloudFront hides whether a key exists from callers who cannot list the bucket. The script treats 403 and 404 as "not published yet", so a real access block would look the same; a run where every month is skipped should be investigated.
