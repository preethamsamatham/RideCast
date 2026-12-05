terraform {
  required_version = ">=1.9"
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~>6.0"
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

}
provider "google-beta" {
  project               = var.project_id
  region                = var.region
  billing_project       = var.project_id
  user_project_override = true
}
data "google_project" "this" {}

# resource "google_billing_budget" "ridecast" {
#   billing_account = var.billing_account
#   display_name    = "ridecast-monthly"

#   budget_filter {
#     projects = ["projects/${data.google_project.this.number}"]
#         credit_types_treatment = "EXCLUDE_ALL_CREDITS"
#   }

#   amount {
#     specified_amount {
#       currency_code = "USD"
#       units         = tostring(var.budget_usd)
#     }
#   }
#     threshold_rules {
#     threshold_percent = 0.5
#   }
#   threshold_rules {
#     threshold_percent = 0.9
#   }
#   threshold_rules {
#     threshold_percent = 1.0
#   }
#   threshold_rules {
#     threshold_percent = 1.0
#     spend_basis       = "FORECASTED_SPEND"
#   }
# }

module "budget" {
  source = "../../modules/budget"

  billing_account = var.billing_account
  project_number  = data.google_project.this.number
  amount_usd      = var.budget_usd
}

# resource "google_service_usage_consumer_quota_override" "bq_daily_bytes" {
#   provider       = google-beta
#   project        = var.project_id
#   service        = "bigquery.googleapis.com"
#   metric         = urlencode("bigquery.googleapis.com/quota/query/usage")
#   limit          = urlencode("/d/project")
#   override_value = var.bq_daily_query_mib
#   force          = true
# }
output "project_number" {
  value = data.google_project.this.number
}


module "bigquery" {
  source = "../../modules/bigquery"

  project_id      = var.project_id
  daily_query_mib = var.bq_daily_query_mib
}