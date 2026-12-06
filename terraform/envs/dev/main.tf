terraform {
  required_version = ">= 1.9"
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 6.0"
    }
    google-beta = {
      source  = "hashicorp/google-beta"
      version = "~> 6.0"
    }
  }
}

provider "google" {
  project               = var.project_id
  region                = var.region
  billing_project       = var.project_id
  user_project_override = true

  default_labels = {
    project = "ridecast"
    env     = var.env
    owner   = var.owner
  }
}

provider "google-beta" {
  project               = var.project_id
  region                = var.region
  billing_project       = var.project_id
  user_project_override = true

  default_labels = {
    project = "ridecast"
    env     = var.env
    owner   = var.owner
  }
}

data "google_project" "this" {}

module "budget" {
  source = "../../modules/budget"

  billing_account = var.billing_account
  project_number  = data.google_project.this.number
  amount_usd      = var.budget_usd
}

module "bigquery" {
  source = "../../modules/bigquery"

  project_id      = var.project_id
  daily_query_mib = var.bq_daily_query_mib
}

module "storage" {
  source = "../../modules/storage"

  project_id = var.project_id
  location   = var.region
}

output "project_number" {
  value = data.google_project.this.number
}

output "bucket_names" {
  value = module.storage.bucket_names
}