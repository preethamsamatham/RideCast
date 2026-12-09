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

  location                   = var.bq_location
  delete_contents_on_destroy = true

  datasets = {
    raw = {
      description = "Trips and weather loaded from GCS as received. Written by load jobs, read by dbt staging only."
    }
    staging = {
      description                   = "dbt staging models: renamed, typed, deduplicated. Tables expire after 7 days in dev."
      default_table_expiration_days = 7
    }
    marts = {
      description = "dbt facts and dimensions for analysts, BI and ML. The only dataset analysts can read."
    }
    ai = {
      description = "BigQuery ML models, embeddings and prediction outputs."
    }
    ops = {
      description = "Pipeline metadata: load audits, file checks, query cost, LLM and eval logs."
    }
  }
}

module "storage" {
  source = "../../modules/storage"

  project_id = var.project_id
  location   = var.region
}

module "iam" {
  source = "../../modules/iam"

  project_id         = var.project_id
  bucket_names       = module.storage.bucket_names
  dataset_ids        = module.bigquery.dataset_ids
  impersonator_email = var.impersonator_email

  service_accounts = {
    ingest   = "Downloads TLC files and writes them to the landing bucket"
    dataproc = "Runs Spark cleaning jobs: reads landing/raw, writes curated and BigQuery raw"
    composer = "Runs Airflow DAGs that trigger ingest, Dataproc and dbt"
    dbt      = "Builds dbt models: reads raw, writes staging and marts"
  }

}

output "project_number" {
  value = data.google_project.this.number
}

output "bucket_names" {
  value = module.storage.bucket_names
}