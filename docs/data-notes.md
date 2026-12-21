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

## NYC TLC yellow, older eras (RC-9, RC-18)

- Same source pattern as above; landing path gs://ridecast-dev-landing/incoming/yellow/<YYYY-MM>/. Uploaded Dec 14 with ingest/download_tlc.py. Used as era fixtures for spark/jobs/clean_trips.py.

| Month | Size (bytes) | Rows | Notes |
|---|---:|---:|---|
| 2010-01 | 515,402,953 | 14,863,778 | 18 columns, snake_case, lat/lon instead of zone IDs, codes as text |
| 2015-06 | 171,760,764 | 12,324,936 | published file already has PULocationID/DOLocationID |
| 2019-01 | 110,439,634 | not counted yet | passenger_count is double |

### 2010-01 profile (local pyspark, Dec 14)
- vendor_id: VTS 7,448,983; CMT 6,571,159; DDS 843,636.
- payment_type (mixed case, one with a trailing space): CAS 5,621,301; Cre 4,532,676; Cas 4,424,339; CRE 242,607; "No " 35,258; Dis 7,597. Cleaned with upper(trim()) before decoding (D-011).
- rate_code is "1" for every row. Treat 2010 ratecode_id as unreliable, not as "all standard-rate trips".
- Timestamps are strings in yyyy-MM-dd HH:mm:ss, parsed with try_cast to TimestampNTZ.

### Cleaning results (clean_trips.py, Dec 17)
| Month | rows_in | rows_out | dropped | Why dropped |
|---|---:|---:|---:|---|
| 2024-01 | 2,964,624 | 2,964,606 | 18 | pickup date outside January (same 18 as RC-9) |
| 2015-06 | 12,324,936 | 12,324,936 | 0 | no stray dates in this month |
- Re-running 2024-01 gave the same rows_out (dynamic partition overwrite, no duplicates).

### Data quality results (clean_trips.py, RC-19, Dec 19)
Rows rejected BY each rule (first rule wins, so each row counts once). Same runs are in BigQuery `ops.dq_results`.

| Rule | 2024-01 | 2015-06 |
|---|---:|---:|
| null_pickup_ts | 0 | 0 |
| outside_month | 18 | 0 |
| dropoff_before_pickup | 56 | 123 |
| duration_over_24h | 16 | 17 |
| negative_fare | 37,446 | 4,432 |
| distance_over_200mi | 31 | 89 |
| **rejected** | **37,567** | **4,661** |
| rows_in | 2,964,624 | 12,324,936 |
| rows_out (good) | 2,927,057 | 12,320,275 |

- RC-18's "Cleaning results" above only checked the month, which is why it showed 18 and 0 dropped. RC-19's rules also catch bad times, fares and distances.
- Negative fares in 2024-01 by payment_type (all 37,448 negative fares, before rule order): 4 dispute 21,406 (57%), 2 cash 8,208 (22%), 3 no charge 5,740 (15%), 0 flex fare 2,066 (6%), 1 card 28. Mostly adjustment records reversing an earlier charge, not rides (GUESS: not matched to the original trips).
- Negative fares are 1.26% of 2024-01 but 0.04% of 2015-06. GUESS: the way disputes and refunds are recorded changed between eras.
- outside_month rows in 2024-01 are New Year's Eve pickups between 23:39 and 23:56 on 2023-12-31 that ended up in the January file.
- Example worth a look later: -$31.50, 0.01 mi, 44 s, cash. Looks like a cancelled or voided trip.
