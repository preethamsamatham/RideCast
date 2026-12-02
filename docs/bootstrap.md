# Bootstrap (manual, one-time)

Everything after this file is created by Terraform. These steps run before Terraform can.

## Project
- Project ID: ridecast-dev (org: samathampreetham-org)
- Created by hand in the console, not with google_project.
- Why: creating projects from Terraform needs org/billing-level permissions and a separate bootstrap config. Overkill for a one-project personal setup.
- Billing: Free Trial ($300 credits, expires 2027-03-03).

## Local tools (Windows, winget)
- Git 2.56.1, Google Cloud SDK 594, Terraform 1.17.2, Python 3.12.10

## Auth
gcloud auth login
gcloud config set project ridecast-dev
gcloud auth application-default login   # ADC, used by the Terraform Google provider

## Bootstrap APIs
gcloud services enable cloudresourcemanager.googleapis.com serviceusage.googleapis.com iam.googleapis.com
- Why by hand: Terraform needs Service Usage + Resource Manager enabled before it can enable any other API (google_project_service).
- All other APIs are enabled in Terraform.