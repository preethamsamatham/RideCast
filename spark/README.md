# Spark jobs

## clean_trips.py
Conforms one month of NYC TLC yellow trips (any era, 2010 to 2024) to one schema, checks data quality, and writes Parquet.

```
python spark/jobs/clean_trips.py --trip-type yellow --month 2024-01 \
  --input data/yellow/yellow_tripdata_2024-01.parquet \
  --output data/curated/yellow --zones data/taxi_zone_lookup.csv \
  --bq-project ridecast-dev
```

| Flag | Meaning |
|---|---|
| `--trip-type` | `yellow` only for now |
| `--month` | `YYYY-MM` being processed |
| `--input` | that month's Parquet file |
| `--output` | curated folder for this trip type |
| `--zones` | `taxi_zone_lookup.csv` |
| `--run-id` | optional; a random 12-character id by default |
| `--bq-project` | optional; append the DQ counts to `<project>.ops.dq_results` |

Outputs:
- Good rows: `<output>/pickup_date=YYYY-MM-DD/`, dynamic partition overwrite (a re-run replaces only its own days).
- Rejected rows, with the rule that rejected them: `<output>/_rejected/month=YYYY-MM/`. Readers of `<output>` don't see this folder (leading `_`).
- DQ counts: one log line per rule, and one row per rule in `ops.dq_results` when `--bq-project` is set.
- Exit code 1 (`DQThresholdError`) if any rule rejects more than 5% of the month. Nothing is written to curated in that case. Decisions: D-011, D-012.

### Data quality rules
Checked in order; a row is tagged with the first one it breaks, so `rows_failed` = rows rejected BY that rule.

| Rule | 2024-01 | 2015-06 |
|---|---:|---:|
| null_pickup_ts | 0 | 0 |
| outside_month | 18 | 0 |
| dropoff_before_pickup | 56 | 123 |
| duration_over_24h | 16 | 17 |
| negative_fare | 37,446 | 4,432 |
| distance_over_200mi | 31 | 89 |
| **rejected** | **37,567** (1.27%) | **4,661** (0.04%) |
| rows checked | 2,964,624 | 12,324,936 |

Local runs, WSL2, Spark 4.2.1, Dec 19 2026. Notes on these numbers: `docs/data-notes.md`.

## Tests
```
pip install -r spark/requirements-dev.txt
python -m pytest spark/tests -q
```
30 tests, tiny hand-made rows, no GCP.
