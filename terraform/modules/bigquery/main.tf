resource "google_service_usage_consumer_quota_override" "daily_query_bytes" {
  provider       = google-beta
  project        = var.project_id
  service        = "bigquery.googleapis.com"
  metric         = urlencode("bigquery.googleapis.com/quota/query/usage")
  limit          = urlencode("/d/project")
  override_value = var.daily_query_mib
  force          = true
}