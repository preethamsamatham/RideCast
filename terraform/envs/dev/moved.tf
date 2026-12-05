moved {
  from = google_billing_budget.ridecast
  to   = module.budget.google_billing_budget.this
}
moved {
  from = google_service_usage_consumer_quota_override.bq_daily_bytes
  to   = module.bigquery.google_service_usage_consumer_quota_override.daily_query_bytes
}