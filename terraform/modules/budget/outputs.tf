output "budget_id" {
  value       = google_billing_budget.this.id
  description = "Full budget resource ID"
  sensitive   = true
}