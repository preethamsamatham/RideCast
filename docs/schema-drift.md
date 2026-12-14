# Schema drift: NYC TLC yellow taxi, 2010 to 2024 (RC-9)

- Spike, time-boxed to 3 hours, 2026-12-13.
- Method: `python ingest/schema_drift.py` reads only the Parquet footer of one January per era, straight from the TLC CDN over HTTPS with DuckDB (HTTP Range requests, no rows downloaded).
- Months sampled: 2010-01, 2015-01, 2019-01, 2024-01. Types are DuckDB's names for the Parquet types.
- Target = the 2024 name. Anything marked GUESS needs checking against the data in Sprint 3 (RC-18).

## Column map

| Target column (2024) | 2010-01 | 2015-01 | 2019-01 | 2024-01 | Renamed from | Notes |
|---|---|---|---|---|---|---|
| `VendorID` | VARCHAR | BIGINT | BIGINT | INTEGER | `vendor_id` (2010) | 2010 holds text vendor codes, not 1/2. Needs a lookup table (GUESS: `CMT`, `VTS`). |
| `tpep_pickup_datetime` | VARCHAR | TIMESTAMP | TIMESTAMP | TIMESTAMP | `pickup_datetime` (2010) | 2010 is a string, so it must be parsed. All years: no time zone, local New York time. Load as BigQuery DATETIME, not TIMESTAMP. |
| `tpep_dropoff_datetime` | VARCHAR | TIMESTAMP | TIMESTAMP | TIMESTAMP | `dropoff_datetime` (2010) | Same as pickup. |
| `passenger_count` | BIGINT | BIGINT | DOUBLE | BIGINT | - | DOUBLE in 2019 (likely written with NaN for nulls). Cast to INT64. |
| `trip_distance` | DOUBLE | DOUBLE | DOUBLE | DOUBLE | - | Stable. Miles. |
| `RatecodeID` | VARCHAR | BIGINT | DOUBLE | BIGINT | `rate_code` (2010) | Three types in four samples. Cast to INT64, and 2010 needs parsing. |
| `store_and_fwd_flag` | VARCHAR | VARCHAR | VARCHAR | VARCHAR | - | Stable. |
| `PULocationID` | - | BIGINT | BIGINT | INTEGER | none (2010 has `pickup_longitude`/`pickup_latitude`) | 2010 has GPS coordinates, not zones. Deriving a zone needs a point-in-polygon join to the taxi zone shapes. Decision for RC-18. |
| `DOLocationID` | - | BIGINT | BIGINT | INTEGER | none (2010 has `dropoff_longitude`/`dropoff_latitude`) | Same as pickup. |
| `payment_type` | VARCHAR | BIGINT | BIGINT | BIGINT | - | Same name, but 2010 holds text codes and later years hold numeric codes 1-6. Needs a lookup (GUESS: `CASH`, `CRD`...). |
| `fare_amount` | DOUBLE | DOUBLE | DOUBLE | DOUBLE | - | Money as DOUBLE in every year. Cast to NUMERIC in BigQuery. |
| `extra` | - | DOUBLE | DOUBLE | DOUBLE | `surcharge` (2010), GUESS | Check against the TLC data dictionary before relying on it. |
| `mta_tax` | DOUBLE | DOUBLE | DOUBLE | DOUBLE | - | Stable. |
| `tip_amount` | DOUBLE | DOUBLE | DOUBLE | DOUBLE | - | Card tips only, per the TLC dictionary (cash tips not recorded). |
| `tolls_amount` | DOUBLE | DOUBLE | DOUBLE | DOUBLE | - | Stable. |
| `improvement_surcharge` | - | DOUBLE | DOUBLE | DOUBLE | - | Absent in 2010. Fill NULL, not 0. |
| `total_amount` | DOUBLE | DOUBLE | DOUBLE | DOUBLE | - | Stable. |
| `congestion_surcharge` | - | NULL | DOUBLE | DOUBLE | - | 2015 has the column with the Parquet NULL type (no values at all). |
| `Airport_fee` | - | NULL | NULL | DOUBLE | `airport_fee` (2015, 2019) | Case-only rename. NULL type before it existed. |
| *(dropped)* `pickup_longitude`, `pickup_latitude`, `dropoff_longitude`, `dropoff_latitude` | DOUBLE | - | - | - | - | Only in 2010. Used to derive zones, or kept in a separate column. |

## What this means for Sprint 3 (RC-18)

1. **Three schema eras, not four.** 2015, 2019 and 2024 are close (same names, mostly numeric types). 2010 is a different schema: different names, strings for timestamps and codes, and coordinates instead of zones. The published 2015 file already has zone IDs. The switch from coordinates to zones in these files is somewhere between 2010-01 and 2015-01, and isn't pinned down yet (`--months` can bisect it).
2. **Rename map plus cast map.** The cleaning job needs an explicit per-era rename map (`vendor_id` to `VendorID`, `rate_code` to `RatecodeID`, `airport_fee` to `Airport_fee`...) and then casts every column to one target type. Don't rely on Spark `mergeSchema`: it fails on DOUBLE vs BIGINT and would treat `airport_fee` and `Airport_fee` as a clash.
3. **Case-insensitive collisions.** BigQuery column names are case-insensitive, and so is Spark by default (`spark.sql.caseSensitive=false`). `airport_fee` and `Airport_fee` are the same column to both. Normalise the case before the union.
4. **NULL-typed columns.** A column that is all NULL in a file is written with the Parquet NULL type. Cast it to the target type explicitly (`CAST(NULL AS DOUBLE)`), or the union and the BigQuery load will fail.
5. **Timestamps.** No time zone in any year. Target is BigQuery DATETIME (local NY time). If we want a UTC TIMESTAMP too, convert explicitly with `America/New_York`.
6. **Money.** DOUBLE in every year. Target NUMERIC.

## Data-quality rules for Sprint 3

Counted on 2024-01 (2,964,624 rows) with `ingest/dq_counts.sql`: one DuckDB scan straight from the TLC CDN. `total_rows` matches docs/data-notes.md, so the zone join did not duplicate rows.

### The three rules RC-18 will enforce

| # | Rule (a row breaks it if...) | DQ dimension | Rows breaking it | % | Action in RC-18 |
|---|---|---|---:|---:|---|
| DQ-1 | `fare_amount < 0` | Validity | 37,448 | 1.26% | Flag. Most are likely voids/refunds. Exclude from revenue metrics, keep the row. |
| DQ-2 | dropoff at or before pickup, or trip longer than 24 h | Consistency | 886 | 0.03% | Reject to the rejects table. Can't be used for trip-time models. |
| DQ-3 | `PULocationID` has no real zone in `taxi_zone_lookup.csv` (264/265 or unknown ID) | Completeness | 12,018 | 0.41% | Flag. Keep for revenue, exclude from the zone demand forecast. |

### Other candidates counted

| Rule | Rows | % | Notes |
|---|---:|---:|---|
| Pickup outside the file's month | 18 | ~0% | Rare, but it would land rows in the wrong partition. Cheap to enforce, so add it in RC-18. |
| `passenger_count` 0 or NULL | 171,627 | 5.79% | Driver-entered field. Too noisy to reject on, so track as a metric only. |
| `trip_distance` 0 or > 100 miles | 60,430 | 2.04% | Includes zero-distance cancels. Needs a business definition before enforcing. |
| `total_amount` != sum of parts (+-$0.01) | 761,838 | 25.70% | **The rule is wrong, not the data.** See below. |
| | Money column NULL (rule F can't be evaluated) | 0 | 0% | Counted separately: pass / fail / not evaluable. A NULL never counts as a pass. 0 in 2024-01, so rule F's count is complete for this month. |

### Why the total check fails 25.7% of rows

Most common differences between `total_amount` and the sum of its parts, by vendor (`dq_debug_f.sql`, not committed):

| VendorID | total - parts | Trips |
|---:|---:|---:|
| 1 | -2.50 | 590,940 |
| 2 | +2.50 | 85,690 |
| 1 | +2.50 | 43,642 |
| 1 | -4.25 | 22,451 |
| 1 | -1.75 | 18,086 |

- -2.50 is the congestion surcharge, -1.75 is the airport fee and -4.25 is both. For Vendor 1 the parts add up to more than the total by exactly those fees, so Vendor 1 most likely **already includes them in `extra`**. Adding the separate columns counts them twice. GUESS: confirm in RC-18 by checking that `extra` >= `congestion_surcharge` on those rows.
- +2.50 means the total holds a congestion fee that no column shows. GUESS: these are rows where `congestion_surcharge` is NULL. Check against the NULL-row count.
- Lesson: when a DQ rule fails a quarter of the rows, investigate the rule before alerting on it. A rule that always fires gets ignored.
- RC-18 version: per-vendor formula, or a check that the difference is one of the known fee amounts.

Spike shortcut: rule DQ-3 uses the lookup CSV from the TLC CDN. In RC-18 the lookup comes from the code bucket.

## Estimate impact

Before the spike, RC-18 assumed one schema plus renames. Now it's three eras with type parsing (2010 strings), two lookup tables (vendor, payment type) and an open decision on coordinates vs zones. Keep RC-18's points, but split the 2010 coordinate-to-zone mapping into its own story if it isn't done in the first day.