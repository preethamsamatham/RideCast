resource "google_service_account" "this" {
  for_each = var.service_accounts

  project      = var.project_id
  account_id   = "rc-${each.key}"
  display_name = "RideCast ${each.key}"
  description  = each.value
}

locals {
  # Bucket-level grants: who can do what in which bucket
  bucket_grants = [
    { sa = "ingest", bucket = "landing", role = "roles/storage.objectCreator" },
    { sa = "ingest", bucket = "landing", role = "roles/storage.objectViewer" },

    { sa = "dataproc", bucket = "landing", role = "roles/storage.objectAdmin" },
    { sa = "dataproc", bucket = "raw", role = "roles/storage.objectCreator" },
    { sa = "dataproc", bucket = "raw", role = "roles/storage.objectViewer" },
    { sa = "dataproc", bucket = "curated", role = "roles/storage.objectAdmin" },
    { sa = "dataproc", bucket = "temp", role = "roles/storage.objectAdmin" },
    { sa = "dataproc", bucket = "code", role = "roles/storage.objectViewer" },
  ]

  # Dataset-level grants: table read/write inside one dataset
  dataset_grants = [
    { sa = "dataproc", dataset = "raw", role = "roles/bigquery.dataEditor" },
    { sa = "dbt", dataset = "raw", role = "roles/bigquery.dataViewer" },
    { sa = "dataproc", dataset = "ops", role = "roles/bigquery.dataEditor" },
    { sa = "dbt", dataset = "staging", role = "roles/bigquery.dataEditor" },
    { sa = "dbt", dataset = "marts", role = "roles/bigquery.dataEditor" },
  ]

  # Project-level grants: only roles that cannot be granted lower
  project_grants = [
    { sa = "dataproc", role = "roles/dataproc.worker" },
    { sa = "dataproc", role = "roles/bigquery.jobUser" },
    { sa = "dbt", role = "roles/bigquery.jobUser" },
  ]
}

resource "google_storage_bucket_iam_member" "this" {
  for_each = { for g in local.bucket_grants : "${g.sa}-${g.bucket}-${g.role}" => g }

  bucket = var.bucket_names[each.value.bucket]
  role   = each.value.role
  member = google_service_account.this[each.value.sa].member
}

resource "google_bigquery_dataset_iam_member" "this" {
  for_each = { for g in local.dataset_grants : "${g.sa}-${g.dataset}-${g.role}" => g }

  project    = var.project_id
  dataset_id = var.dataset_ids[each.value.dataset]
  role       = each.value.role
  member     = google_service_account.this[each.value.sa].member
}

resource "google_project_iam_member" "this" {
  for_each = { for g in local.project_grants : "${g.sa}-${g.role}" => g }

  project = var.project_id
  role    = each.value.role
  member  = google_service_account.this[each.value.sa].member
}

resource "google_service_account_iam_member" "ingest_impersonation" {
  service_account_id = google_service_account.this["ingest"].name
  role               = "roles/iam.serviceAccountTokenCreator"
  member             = "user:${var.impersonator_email}"
}

