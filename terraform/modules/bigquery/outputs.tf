output "daily_query_limit_mib" {
  value       = google_service_usage_consumer_quota_override.daily_query_bytes.override_value
  description = "Daily BigQuery scan quota in MiB"
}
output "dataset_ids" {
  value       = { for k, d in google_bigquery_dataset.this : k => d.dataset_id }
  description = "Dataset IDs keyed by layer"
}