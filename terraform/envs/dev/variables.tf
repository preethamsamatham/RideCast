variable "project_id" {
  type        = string
  description = "GCP project to deploy into"
}

variable "region" {
  type    = string
  default = "us-central1"
}

variable "billing_account" {
  type        = string
  description = "Billing account ID that owns the budget"
}

variable "budget_usd" {
  type    = number
  default = 50
}
variable "bq_daily_query_mib" {
  type        = number
  default     = 512000
  description = "Max BigQuery bytes scanned per day, in MiB (512000 = 500 GiB)"
}

variable "env" {
  type        = string
  description = "Environment name, used in labels and names"
}

variable "owner" {
  type        = string
  description = "Who to ask about these resources; used as a label"
}

variable "bq_location" {
  type        = string
  description = "BigQuery location for all datasets, e.g. US. Cannot be changed after creation."
}

variable "impersonator_email" {
  type        = string
  description = "Human user allowed to impersonate rc-ingest for testing"
}