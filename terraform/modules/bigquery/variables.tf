variable "project_id" {
  type        = string
  description = "GCP project to deploy into"
}

variable "daily_query_mib" {
  type        = number
  description = "Max bytes all queries in the project may scan per day, in MiB (512000 = 500 GiB). Queries fail once it is hit."
  validation {
    condition     = var.daily_query_mib > 0
    error_message = "daily_query_mib must be positive."
  }

}

variable "datasets" {
  description = "Datasets to create, keyed by dataset ID"
  type = map(object({
    description                   = string
    default_table_expiration_days = optional(number)
  }))
}

variable "location" {
  type        = string
  description = "BigQuery location for all datasets, e.g. US. Cannot be changed after creation."
}

variable "delete_contents_on_destroy" {
  type        = bool
  default     = false
  description = "terraform destroy also deletes tables inside the dataset. Dev only."
}

