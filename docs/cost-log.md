# Cost log

On-demand price: $6.25 per TiB scanned (first 1 TiB/month free). Estimates from dry runs (console or `bq query --dry_run`), so they cost $0.

| Date | Story | Query | Bytes (dry run) | On-demand cost | Lesson |
|---|---|---|---|---|---|
| 2026-12-07 | RC-6 | `SELECT *` from tlc_yellow_trips_2022 | 6.97 GB | ~$0.04 | Baseline: every column, every row |
| 2026-12-07 | RC-6 | 2 columns (pickup_datetime, total_amount) | 829.85 MB | ~$0.005 | Columnar: 8.4× fewer bytes |
| 2026-12-07 | RC-6 | `SELECT *` ... `LIMIT 10` | 6.97 GB | ~$0.04 | LIMIT doesn't reduce bytes scanned |