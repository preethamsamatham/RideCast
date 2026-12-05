output "daily_query_limit_mib" {
  value       = google_service_usage_consumer_quota_override.daily_query_bytes.override_value
  description = "Daily BigQuery scan quota in MiB"
}