# Dataproc (Managed Service for Apache Spark) runs

## RC-20: ephemeral cluster with a Spot secondary worker

How to run (Git Bash, from the repo root):
```
bash scripts/dataproc_cluster.sh create
CLUSTER=<name it printed>
gcloud dataproc jobs submit pyspark gs://ridecast-dev-code/spark/jobs/clean_trips.py --cluster="$CLUSTER" --region=us-central1 --project=ridecast-dev -- --trip-type yellow --month 2024-01 --input gs://ridecast-dev-raw/yellow/2024-01/yellow_tripdata_2024-01.parquet --output gs://ridecast-dev-curated/yellow --zones gs://ridecast-dev-code/reference/taxi_zone_lookup.csv --run-id rc20-cluster-2024-01 --bq-project ridecast-dev
```
The cluster deletes itself 10 minutes after its last job (`--max-idle`), or 2 hours after creation (`--max-age`). Copy inputs and upload the job BEFORE `create`.

### Cluster shape
| Node | Count | Machine | vCPU / RAM | Disk | Pricing |
|---|---:|---|---|---|---|
| Master | 1 | e2-standard-2 | 2 / 8 GB | 50 GB pd-standard | on-demand |
| Primary workers | 2 | e2-standard-2 | 2 / 8 GB each | 50 GB each | on-demand |
| Secondary worker | 1 | e2-standard-2 | 2 / 8 GB | 50 GB | **Spot** |
| Total | 4 | | 8 vCPU / 32 GB | 200 GB | |

- Image 4.0-debian13 (created as 4.0.2-debian13): Spark 4.2.0, Python 3.13.18 at /opt/conda/default/bin/python, google-cloud-bigquery preinstalled (checked with scripts/check_python_env.py).
- Sized to the project's E2 quota in us-central1: E2_CPUS = 8 (free trial; quota increases not allowed).
- Network: rc-vpc / rc-dataproc-us-central1 (10.10.0.0/24, Private Google Access), internal IPs only, firewall rc-allow-dataproc-internal (rc-dataproc to rc-dataproc only). Terraform: terraform/envs/dev/network.tf.

### Run: 2024-01 (Dec 21 2026)
| Metric | Value |
|---|---|
| Cluster | rc-clean-20261221-1337, us-central1-f |
| Cluster created | 13:37:34 CT |
| Job (gcloud) | RUNNING 13:46:38 -> DONE 13:49:00 CT = 2 min 22 s |
| Spark app (History Server) | 2.1 min |
| rows_in / rows_out / rejected | 2,964,624 / 2,927,057 / 37,567 (identical to the local WSL run, RC-19) |
| YARN usage | 233 vcore-seconds, 764,726 MB-seconds |
| Executors | 2 (1 core each): one on primary worker w-1, one on the Spot worker (ran 10 of 16 tasks); w-0 unused |
| Cluster deleted | ~13:59 CT, by max-idle (nobody deleted it) |

### What the Spark UI showed
- 10 Spark jobs for 4 actions in the code: one action can start several jobs (schema read, broadcast of the zone table, shuffle stages).
- Most stages had 1 or 2 tasks: a 47.6 MiB Parquet file is only 1-2 input splits (default max 128 MB per split), so at most 2 of 6 worker cores were busy. One 2024 month is too small to need a cluster; RC-21 (Serverless) and RC-22 (a ~20M-row FHV month) build on this.
- groupBy("dq_rule").count() shuffled 970 bytes: map-side partial aggregation sends ~7 (rule, count) rows per task, not the rows themselves.
- The cached DataFrame read as 372.3 MiB (in memory) vs 47.6 MiB of compressed Parquet, about 8x.
- Spark event logs are in gs://ridecast-dev-temp/<cluster-uuid>/spark-job-history, so they outlive the cluster (until temp's 7-day rule).

### Estimated cost of the run
Cluster lifetime: 13:37:34 to ~13:59 = ~22 minutes = 0.37 h.

| Item | Formula | Cost |
|---|---|---|
| Dataproc fee | 8 vCPU x 0.37 h x $0.010 | $0.030 |
| 3 on-demand e2-standard-2 | 3 x 0.37 h x $0.06701142 | $0.074 |
| 1 Spot e2-standard-2 | 1 x 0.37 h x $0.040212 | $0.015 |
| 200 GiB pd-standard | 200 GiB x 0.37 h x $0.000054795 per GiB-hour | $0.004 |
| **Total** | | **~$0.12** |

Prices (us-central1, checked Dec 21 2026):
- Dataproc fee: https://cloud.google.com/products/managed-service-for-apache-spark/pricing (per vCPU-hour, billed per second, 1-minute minimum).
- e2-standard-2 on-demand: https://cloud.google.com/products/compute/pricing/general-purpose (E2 standard machine types, Default column).
- e2-standard-2 Spot: https://cloud.google.com/spot-vms/pricing (about 40% off on-demand; Spot prices can change up to once a day).
- pd-standard: https://cloud.google.com/compute/disks-image-pricing (Standard provisioned space; the first 30 GiB-month per account is free).
- Debian OS license: $0. The billing report is the source of truth (check it 1-2 days later).

Note: ~9 of the 22 minutes were the cluster waiting idle for max-idle. For a 2-minute job, idle time and startup (~4 min) cost more than the job itself.
