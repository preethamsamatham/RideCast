# Decisions

## D-001 Create the GCP project by hand (RC-1)
- Decision: Created ridecast-dev in the console; documented in docs/bootstrap.md.
- Why: Managing a project with google_project needs org/billing-level permissions and a separate bootstrap config. Overkill for one personal project.
- Alternative considered: A bootstrap Terraform config with google_project. Right for a company creating many projects.

## D-002 Monthly budget = $50, alerts at 50/90/100% + forecast (RC-2)
- Decision: google_billing_budget scoped to ridecast-dev, $50/month.
- Why: Low enough that a mistake shows up early, high enough that normal sprint work doesn't trigger constant alerts I'd learn to ignore. The forecast alert warns before the money is spent.
- Alternative considered: $25 (too noisy once Dataproc runs), $100 (alerts too late).
- Revisit: before Sprint 6 (Composer) and Sprint 7 (Looker).

## D-003 Budget excludes credits (RC-2)
- Decision: credit_types_treatment = EXCLUDE_ALL_CREDITS.
- Why: The provider default subtracts credits. With $300 of free-trial credit, net spend stays $0, so the budget would never alert. Excluding credits measures real usage.

## D-004 BigQuery daily scan quota = 500 GiB; budget is alert-only (RC-2)
- Decision: Quota override on bigquery.googleapis.com/quota/query/usage, /d/project = 512,000 MiB. No enforced spend cap.
- Why: A budget only notifies; the quota is a hard stop on the most likely runaway cost (a full scan of billions of taxi rows). 500 GiB/day costs at most ~$3/day on-demand.
- Alternative considered: Enforced spend cap on the budget. Rejected for now because it pauses every service, including pipelines mid-run.
- Note: Uses the google-beta provider; the resource is not in hashicorp/google.

## D-005 Remote state in GCS; state bucket created by a bootstrap config (RC-3)
- Decision: Terraform state for the main config lives in gs://ridecast-dev-tfstate under prefix ridecast/dev (backend.tf). The bucket itself is created by a separate root module, terraform/bootstrap/, which keeps its own state locally (gitignored).
- Bucket settings: us-central1, Standard; object versioning on; lifecycle deletes noncurrent versions once 10 newer exist; uniform bucket-level access; public access prevention enforced; force_destroy = false; prevent_destroy = true.
- Why: Local state can be lost with the laptop, can't be shared with CI or teammates, and has no locking. The GCS backend locks natively (conditional create of default.tflock, HTTP 412 for the loser), so no extra lock table is needed (unlike DynamoDB on AWS). The state bucket can't live in the state it holds, so it needs its own config.
- Alternatives considered:
  - gcloud storage buckets create + terraform import: faster, but settings live only in shell history and are easy to get wrong.
  - Migrate bootstrap's own state into the same bucket (prefix ridecast/bootstrap): no local file, but circular. Losing the bucket loses the record of how to rebuild it.
- Recovery plan:
  - Bad or corrupted main state: restore an older generation of default.tfstate (tested in RC-3: copy #generation over the live object, then plan).
  - Bootstrap local state lost: bucket still exists; re-adopt it with an import block (id = bucket name).
  - Bucket deleted: soft delete keeps it 7 days; after that, re-run bootstrap and import the main resources.
- Note: Versioning is undo, not backup. A real backup would be an independent copy in another project; not worth it for one small state file today.
- Note: State and plan output contain sensitive values (e.g. the billing account in the budget ID), so access is IAM-only and state is never committed.


## D-006 One folder per environment, shared modules; not workspaces (RC-4)
- Decision: Each environment is its own root module (terraform/envs/dev, later terraform/envs/prod) with its own backend prefix (ridecast/dev, ridecast/prod) and tfvars file. Reusable code lives in terraform/modules/ (budget, bigquery, storage, iam) and is called from each env folder.
- Why: The folder path tells you which environment a command will change, so prod can't be applied by accident from a dev terminal. Each env can differ on purpose (backend, provider pin, GCP project, sizes) without if-statements in shared code. Adding prod later is a new folder + prod.tfvars, not a copy of every resource.
- Alternative considered: Terraform workspaces (one config, one state per workspace via terraform workspace select). Rejected: the active workspace is invisible state on your laptop, so it is easy to apply to the wrong env; all envs must share one backend and identical code; differences end up as terraform.workspace conditionals.
- Also decided in RC-4:
  - Refactors use moved blocks (envs/dev/moved.tf), not terraform state mv. The move is reviewed in the PR, applied together with the code, and the plan proves 0 to destroy before anything runs. Keep moved blocks until every state using this code has been applied.
  - Modules declare minimum provider versions (>= 6.0); only env roots pin (~> 6.0) and commit .terraform.lock.hcl. Modules never configure providers; they inherit the root's.
  - Env values live in committed envs/dev/dev.tfvars, passed with -var-file. The billing account stays in gitignored terraform.tfvars (auto-loaded).
  - Labels project/env/owner are set once with provider default_labels on both google and google-beta.
- Verified: after the refactor, terraform plan -var-file=dev.tfvars shows No changes; state addresses are module.budget.google_billing_budget.this and module.bigquery.google_service_usage_consumer_quota_override.daily_query_bytes.

## D-007 Data lake buckets: zones, location, lifecycle (RC-5)
- Decision: Five buckets, one per stage, all named <project_id>-<zone>:
  - landing: short-term inbox; files arrive here and are removed after processing.
  - raw: permanent, never-modified copy of validated files (source of truth).
  - curated: Dataproc's cleaned output; can always be rebuilt from raw.
  - temp: scratch space for Spark and BigQuery jobs.
  - code: PySpark jobs and DAG files.
- Location: all buckets in us-central1. BigQuery datasets stay in the US multi-region (RC-6). Per the BigQuery locations doc, a US multi-region dataset can load from or query a us-central1 bucket with no transfer charge, and Dataproc also runs in us-central1, so both readers are free.
- Lifecycle:
  - temp: delete after 7 days; soft delete off (scratch data needs no undo, and soft-deleted bytes are billed). force_destroy = true.
  - landing: delete objects under incoming/ after 30 days (min 7, so a Friday failure still has evidence on Monday). Failed files go to _quarantine/, which the rule never matches. Default 7-day soft delete kept as the undo if the processor deletes before copying.
  - raw: move STANDARD objects to NEARLINE after 30 days. Nearline (30-day minimum, lower retrieval fee than Coldline) fits data we re-read a few times a year when fixing cleaning bugs. lifecycle { prevent_destroy = true } and force_destroy = false.
  - code: object versioning on, so a bad deploy can be rolled back; noncurrent versions deleted once 3 newer exist.
  - All buckets: uniform bucket-level access, public access prevention enforced.
- Path convention:
  - gs://<project>-landing/incoming/<trip_type>/<YYYY-MM>/<file>.parquet (monthly history)
  - gs://<project>-landing/incoming/feed/<trip_type>/dt=<YYYY-MM-DD>/... (daily feed, Sprint 2)
  - gs://<project>-landing/_quarantine/... (failed validation; never auto-deleted; leading underscore so Spark skips it)
- Processing rule: landing -> raw is copy, verify CRC32C, then delete (GCS has no atomic move). A crash leaves a duplicate, never a gap; jobs are idempotent with deterministic paths.
- Alternatives considered:
  - One immutable landing zone, no raw: simpler and less storage, but mixes unvalidated and validated files and makes landing both inbox and archive.
  - Buckets in the US multi-region: Dataproc in us-central1 would pay about $0.02/GiB on every read.
  - Coldline for raw: cheaper storage, but a 90-day minimum and a higher retrieval fee for data we expect to re-read.
- Verified: terraform destroy failed at plan with "Instance cannot be destroyed" on module.storage.google_storage_bucket.raw (nothing deleted); terraform plan afterwards showed No changes.
- Note: prevent_destroy only guards Terraform. Console/gcloud deletes are covered by IAM (RC-7) and soft delete.

## D-008 BigQuery datasets per layer (RC-6)
- Decision: Five datasets, one per layer: raw, staging, marts, ai, ops. All in the US multi-region.
- Why per layer, not per source: access follows layers (analysts get marts, never raw), and dbt maps one-to-one to staging and marts.
- Location: US, so we can join bigquery-public-data (also US) and read our us-central1 buckets with no transfer charge (D-007). Location can't change after creation; moving means a new dataset plus a copy.
- staging: default table expiration 7 days in dev. It applies only to tables created after it's set. No expiration on raw, marts, ai or ops, because an expiry there would delete data silently.
- One google_bigquery_dataset with for_each over a map, keyed by dataset ID. Map keys give stable addresses; a list would shift indexes and recreate datasets.
- delete_contents_on_destroy = true only in the dev root. Module default false.
- Labels: layer per dataset, plus provider default_labels (project, env, owner).
- Alternatives considered: per source (yellow, fhvhv, weather), which mixes clean and raw data under one access level; one dataset with table prefixes, which allows no dataset-level access control.
- Verified: plan 5 to add / 0 change / 0 destroy; bq ls lists all five. Dry runs logged in docs/cost-log.md (SELECT * 6.97 GB; 2 columns 829.85 MB; LIMIT 10 still 6.97 GB).

## D-009 One service account per component, predefined roles at resource level (RC-7)
- Decision: Separate service accounts for ingest, dataproc, composer and dbt. Predefined roles granted on the bucket or dataset; project level only for roles that cannot go lower (bigquery.jobUser, dataproc.worker).
- Additive `_iam_member` everywhere, never `_iam_binding`/`_iam_policy`: those are authoritative and would remove grants made outside this module (or fight other modules on every apply).
- Laptop scripts run by impersonating the service account (Token Creator on that one account), not as my user, so tests prove the designed permissions. No service account keys.
- Alternatives considered: one pipeline account (one leak exposes everything); custom roles (exact, but we maintain permission lists as APIs change); project-level storage roles (dataproc could delete raw).
- Verified: impersonated rc-ingest could upload to landing but got 403 on delete.

## D-010 Ingest: stream to landing, skip by size, never overwrite (RC-8)
- Decision: ingest/download_tlc.py streams each TLC monthly file straight into landing (8 MiB resumable chunks, no local disk) and runs as rc-ingest. Per month: HEAD the source, then upload, skip (object exists with the same size) or mismatch (exists with a different size).
- Mismatch: log ERROR, leave the object, exit 1 so a scheduler marks the run failed. rc-ingest can't overwrite (overwrite = delete + create; no storage.objects.delete, D-009), and a republished source file should be a human decision, not a silent replace.
- Upload uses if_generation_match=0 (create only if absent), so two concurrent runs can't both write; the loser gets 412 and skips. checksum=crc32c rejects corrupted uploads.
- Streaming, not disk: peak Python memory 17.4 MiB for 50-64 MB files (about two chunks), the same for any file size; nothing to clean up on Cloud Run's small disk. Trade-off: a failed upload restarts that month from byte 0.
- Retries: connection errors, timeouts and 5xx retried 3 times with exponential backoff (2, 4, 8 s); 4xx fails immediately. A missing month (403/404) is logged as "not published yet" and skipped.
- Metadata on every object: source_url, downloaded_at (UTC).
- Alternatives considered:
  - Overwrite on mismatch (objectAdmin for rc-ingest): a script bug could then delete data.
  - Upload beside as _v2: no data loss, but downstream sees two files for one month. Upgrade path once ops.load_audit exists (Sprint 2).
  - Download to disk then upload: easier to checksum before upload and to resume, but needs free disk equal to the file.
- Known limitation: size-only skip misses a republished file with the same byte count. Upgrade: compare the source ETag/MD5 with the object's md5_hash.
- Verified: rerun logged skip for all present months; full 2024 = 12 files, 693,001,713 bytes, matches gcloud storage du; 41,169,720 rows from footers (docs/data-notes.md).

## D-011 Spark cleaning job: one target schema for every era (RC-18)
- Decision: spark/jobs/clean_trips.py maps every TLC yellow era (2010, 2015, 2019, 2024) onto one 23-column snake_case schema (TARGET_SCHEMA) through a lookup dict (COLUMN_MAP), not per-year if-chains. A source column missing from the map raises UnmappedColumnError, and so do two source columns that map to one target: fail loudly, same rule as D-010.
- Types:
  - pickup_ts / dropoff_ts are TimestampNTZ (no time zone). The values are New York local time (docs/data-notes.md), and NTZ loads as BigQuery DATETIME; TIMESTAMP would treat them as UTC.
  - Money columns are Decimal(10,2), loaded as BigQuery NUMERIC, so revenue sums are exact.
  - All casts use try_cast. Spark 4 runs in ANSI mode by default, where a bad cast fails the whole job; try_cast turns the bad value into NULL instead (NaN passenger_count, unparseable 2010 timestamp).
- 2010 codes (text in 2010, integers later), matched after upper(trim()):
  - vendor: CMT -> 1, VTS -> 2, DDS -> NULL.
  - payment: CRE -> 1 (card), CAS -> 2 (cash), NO -> 3 (no charge), DIS -> 4 (dispute).
  - Source: TLC yellow data dictionary, https://www.nyc.gov/assets/tlc/downloads/pdf/data_dictionary_trip_records_yellow.pdf. 1 = Creative Mobile Technologies matches CMT by name (strong). 2 is listed as Curb Mobility today; VTS -> 2 is a GUESS based on an older dictionary listing 2 as VeriFone. DDS has no code in the dictionary, so it stays NULL rather than getting an invented number (843,636 of 14,863,778 rows in 2010-01, 5.7%).
  - 2010 surcharge is mapped to extra (GUESS: closest modern column).
- Zones: explicit broadcast() LEFT join to taxi_zone_lookup.csv (265 zones, 12 KiB, gs://ridecast-dev-code/reference/), once for pickup and once for dropoff. LEFT, because 2010 rows have NULL zone IDs and NULL never equals anything in a join: an inner join would drop whole 2010 months. zone_source records which case a row is: zone_id, gps_only (2010 lat/lon) or none.
- Output: Parquet partitioned by pickup_date, written with mode overwrite and spark.sql.sources.partitionOverwriteMode=dynamic, so a run replaces only the date folders it writes. keep_month first drops rows dated outside --month, otherwise a stray 2023-12-31 row would overwrite that day's folder from another month's run. A re-run gives the same count.
- Input: --input is any path. Today it reads local copies of the landing files; production runs (RC-20 cluster, RC-21 Serverless) read the raw bucket (D-007).
- rows_out is counted by reading the output back, not out.count(): it checks what is on disk, so an accidental append would show up as a doubled count.
- Alternatives considered:
  - if-chains per year: every new era edits the logic; the dict is data and is tested per era.
  - Inner zone join: silently loses all GPS-only years.
  - Static overwrite: wipes every month in the output folder. Append: a re-run duplicates the month.
  - Invent a vendor code for DDS: looks complete but is made-up data.
- Verified: 13 pytest tests pass locally in 24 s, no GCP. Real runs (WSL2, Spark 4.2.1): 2024-01 rows_in 2,964,624, rows_out 2,964,606, dropped 18 (matches the RC-9 out-of-month count); a second run gave the same 2,964,606. 2015-06 rows_in 12,324,936, rows_out 12,324,936, dropped 0.

## D-012 Data quality rules: tag, keep, count, then fail (RC-19)
- Decision: clean_trips.py tags every row with the FIRST rule it breaks (dq_rule), keeps rejected rows instead of deleting them, counts rejections per rule in one pass, writes the counts to BigQuery ops.dq_results, and fails the run if any rule rejects more than 5% of the month.
- Rules, checked in this order (dq_rules()):
  1. null_pickup_ts: pickup missing or unparseable (try_cast gave NULL).
  2. outside_month: pickup date not in --month. Replaces RC-18's silent keep_month filter.
  3. dropoff_before_pickup.
  4. duration_over_24h.
  5. negative_fare: fare_amount < 0. In 2024-01, 72% of these are payment_type 4 (dispute) or 3 (no charge): adjustment records, not rides (data: Preetham's groupBy, Dec 19; payment codes from the TLC data dictionary). Not matched to their original trips (GUESS).
  6. distance_over_200mi.
  - NULL in a checked column is not a failure (NULL < 0 is NULL, not true). Edges pass: exactly 24 h, $0.00, exactly 200 mi.
- First rule wins: F.coalesce(F.when(rule1, name1), F.when(rule2, name2), ...). Each row has one label, so rule counts add up to the rejected total. rows_failed means "rejected BY this rule", not "breaks this rule".
- Rejected rows: written with their dq_rule to <output>/_rejected/month=YYYY-MM/, plain overwrite of that month folder (a re-run replaces, does not add). Not partitioned by pickup_date, because outside_month rows carry another month's date and would land in that month's folder. Spark skips folders starting with _ when reading <output> (proven by test_rejected_folder_is_hidden_and_rerun_safe).
- Counts: one tagged.groupBy("dq_rule").count(); only ~7 count rows reach the driver. The tagged DataFrame is cached because three actions use it (count, good write, rejected write), then unpersisted. On 2015-06 the cache spilled to disk locally (MEMORY_AND_DISK), which is expected.
- Threshold: DQ_THRESHOLD = 0.05 per rule (GUESS; worst real rule seen is 1.26%). check_thresholds runs before any write to curated, so a bad month writes nothing and exits 1 (DQThresholdError). The counts are written to BigQuery before the check, so a failed run still records why.
- ops.dq_results (Terraform, terraform/envs/dev/ops_tables.tf): run_id, month, rule, rows_checked, rows_failed, loaded_at, all REQUIRED. No partitioning (about 6 rows per run). rc-dataproc has bigquery.dataEditor on the ops dataset only.
- Writing the results: google-cloud-bigquery load_table_from_json with WRITE_APPEND, from the driver (Option B, chosen by Preetham Dec 19). Batch load jobs are free; streaming inserts are billed (https://cloud.google.com/bigquery/pricing#data_ingestion_pricing). Optional: only with --bq-project.
- Alternatives considered:
  - Drop bad rows: simplest, but no audit trail and nothing to reprocess.
  - One filter().count() per rule: one full scan per rule.
  - spark-bigquery connector (Option A): right tool for large DataFrames, but its README lists Spark 4.0 only (we run 4.2.1 locally) and the results are already six dicts on the driver. Planned for loading curated trips later.
  - Streaming inserts: billed, and rows sit in a buffer before they can be changed.
  - Load what passed even above the threshold: a month with 40% rejected rows is probably a schema problem, not dirty rows.
- Verified: 30 pytest tests pass locally. Real runs (WSL2, Spark 4.2.1, Dec 19) wrote 6 rows each to ops.dq_results: 2024-01 rejected 37,567 of 2,964,624; 2015-06 rejected 4,661 of 12,324,936. Rule counts add up to the rejected total in both.

## D-013 Dataproc runs on an ephemeral cluster created by a script; Terraform owns what outlives it (RC-20)
- Decision: scripts/dataproc_cluster.sh creates a cluster per run and the cluster deletes itself (--max-idle 10m, --max-age 2h). Terraform (terraform/envs/dev/network.tf) owns what outlives every cluster: the Dataproc and Compute APIs, the VPC rc-vpc, the subnet rc-dataproc-us-central1 (10.10.0.0/24, Private Google Access) and the firewall rule rc-allow-dataproc-internal.
- Why not Terraform for the cluster: a cluster that deletes itself leaves Terraform state pointing at nothing, so the next plan wants to recreate it. In Sprint 6 an Airflow operator takes over the script's job. (GUESS, card lean.)
- Shape: 1 master + 2 primary workers + 1 Spot secondary worker, all e2-standard-2 (8 vCPU), 50 GB boot disks. Sized to the E2_CPUS quota of 8 in us-central1 (data: `gcloud compute regions describe`); free-trial accounts can't request quota increases (doc: https://docs.cloud.google.com/free/docs/free-cloud-features). Spot only for secondary workers: they hold no HDFS data, so losing one costs only recomputable tasks.
- Image: 4.0-debian13 = Spark 4.2.0, Python 3.13, the same versions as the local tests (doc: https://docs.cloud.google.com/managed-spark/docs/concepts/versioning/image-release-4.0). Checked on the cluster with scripts/check_python_env.py: google-cloud-bigquery is preinstalled.
- Image 4.0 sets a starter BigLake Iceberg catalog as Spark's default catalog, and cluster creation fails with FAILED_PRECONDITION while biglake.googleapis.com is off. The job reads and writes Parquet by path and uses no catalog, so the script sets spark:spark.sql.defaultCatalog=spark_catalog instead of enabling an API we don't use (doc: the error message's own suggested fix). Revisit if we adopt Iceberg tables.
- Network: our own custom-mode VPC instead of the auto-created default network. Clusters from image 2.2 on get internal IPs only, and VM-to-VM ingress must be allowed by a firewall rule (doc: https://docs.cloud.google.com/managed-spark/docs/concepts/configuring-clusters/network). The default network allows all ports from 10.128.0.0/9 and SSH/RDP from 0.0.0.0/0 (data: `gcloud compute firewall-rules list`); our rule allows traffic only between VMs running as rc-dataproc. gcloud warns that the firewall "would likely not permit" Dataproc traffic, because it only checks IP-range rules; the cluster ran fine.
- Input: the job reads gs://ridecast-dev-raw/yellow/<YYYY-MM>/ (raw = landing path without incoming/, GUESS), copied from landing with `gcloud storage cp` (server-side, checksum-verified), per D-007 and D-011. The job file is read from gs://ridecast-dev-code/spark/jobs/ (versioned bucket).
- Alternatives considered:
  - Terraform google_dataproc_cluster: reviewed and repeatable, but fights self-deletion.
  - One long-running cluster: billed every idle minute.
  - The default network: works, but its rules are far broader than Spark needs and nobody reviews them.
  - All on-demand workers: safer for long shuffles, but costs more; the Spot worker ran 10 of 16 tasks without trouble.
- Verified (Dec 21 2026): 2024-01 on rc-clean-20261221-1337: rows_in 2,964,624, rows_out 2,927,057, rejected 37,567, identical to the local run; job 2 min 22 s; cluster deleted itself by max-idle (gcloud clusters list: 0 items). Details and cost (~$0.12): docs/dataproc.md.
