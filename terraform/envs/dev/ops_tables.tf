# RC-19: one row per data quality rule per Spark run, written by clean_trips.py.
resource "google_bigquery_table" "dq_results" {
  project     = var.project_id
  dataset_id  = module.bigquery.dataset_ids["ops"]
  table_id    = "dq_results"
  description = "Rows rejected per DQ rule per clean_trips run (RC-19)."

  deletion_protection = false # dev: let terraform destroy remove it

  schema = jsonencode([
    { name = "run_id", type = "STRING", mode = "REQUIRED", description = "One id per job run" },
    { name = "month", type = "STRING", mode = "REQUIRED", description = "Month processed, YYYY-MM" },
    { name = "rule", type = "STRING", mode = "REQUIRED", description = "DQ rule name from dq_rules()" },
    { name = "rows_checked", type = "INT64", mode = "REQUIRED", description = "All rows in the month's file" },
    { name = "rows_failed", type = "INT64", mode = "REQUIRED", description = "Rows rejected BY this rule (first rule wins)" },
    { name = "loaded_at", type = "TIMESTAMP", mode = "REQUIRED", description = "When the job wrote this row" },
  ])
}
