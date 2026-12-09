output "emails" {
  description = "Service account emails, keyed by short name"
  value       = { for k, sa in google_service_account.this : k => sa.email }
}