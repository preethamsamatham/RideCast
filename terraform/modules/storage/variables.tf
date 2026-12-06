variable "project_id" {
  type        = string
  description = "GCP project the buckets live in"
}

variable "location" {
  type        = string
  description = "Bucket location for every data lake bucket"
}

variable "temp_delete_after_days" {
  type        = number
  default     = 7
  description = "Delete objects in the temp bucket after this many days"

  validation {
    condition     = var.temp_delete_after_days >= 1
    error_message = "temp_delete_after_days must be at least 1."
  }
}

variable "landing_delete_after_days" {
  type        = number
  default     = 30
  description = "Delete objects in the landing bucket after this many days"

  validation {
    condition     = var.landing_delete_after_days >= 7
    error_message = "landing_delete_after_days must be at least 7."
  }
}

variable "raw_cold_after_days" {
  type        = number
  default     = 30
  description = "Move objects in the raw bucket to a colder class after this many days"

  validation {
    condition     = var.raw_cold_after_days >= 7
    error_message = "raw_cold_after_days must be at least 7."
  }
}

variable "raw_cold_storage_class" {
  type        = string
  default     = "NEARLINE"
  description = "Storage class raw objects move to after raw_cold_after_days"

  validation {
    condition     = contains(["NEARLINE", "COLDLINE", "ARCHIVE"], var.raw_cold_storage_class)
    error_message = "raw_cold_storage_class must be NEARLINE, COLDLINE or ARCHIVE."
  }
}