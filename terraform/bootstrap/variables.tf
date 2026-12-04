variable "project_id" {
  type        = string
  description = "GCP project that holds the state bucket"
}

variable "region" {
  type    = string
  default = "us-central1"
}