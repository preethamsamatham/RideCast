resource "google_service_usage_consumer_quota_override" "daily_query_bytes" {
  provider       = google-beta
  project        = var.project_id
  service        = "bigquery.googleapis.com"
  metric         = urlencode("bigquery.googleapis.com/quota/query/usage")
  limit          = urlencode("/d/project")
  override_value = var.daily_query_mib
  force          = true
}

resource "google_bigquery_dataset" "this" {
  for_each = var.datasets

  project     = var.project_id
  dataset_id  = each.key
  location    = var.location
  description = each.value.description

  delete_contents_on_destroy = var.delete_contents_on_destroy

  labels = {
    layer = each.key
  }

  default_table_expiration_ms = each.value.default_table_expiration_days == null ? null : each.value.default_table_expiration_days * 86400000
}