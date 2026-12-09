variable "project_id" {
  type        = string
  description = "GCP project the service accounts and role bindings belong to"
}

variable "service_accounts" {
  type        = map(string)
  description = "Service accounts to create: short name => what it is for"
}

variable "bucket_names" {
  type        = map(string)
  description = "Data lake bucket names keyed by zone (landing, raw, curated, temp, code)"
}

variable "dataset_ids" {
  type        = map(string)
  description = "BigQuery dataset IDs keyed by layer (raw, staging, marts, ai, ops)"
}
variable "impersonator_email" { type = string }