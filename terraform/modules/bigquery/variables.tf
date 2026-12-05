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

