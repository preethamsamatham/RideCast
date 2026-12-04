# Decisions

## D-001 Create the GCP project by hand (RC-1)
- Decision: Created ridecast-dev in the console; documented in docs/bootstrap.md.
- Why: Managing a project with google_project needs org/billing-level permissions and a separate bootstrap config. Overkill for one personal project.
- Alternative considered: A bootstrap Terraform config with google_project. Right for a company creating many projects.

## D-002 Monthly budget = $50, alerts at 50/90/100% + forecast (RC-2)
- Decision: google_billing_budget scoped to ridecast-dev, $50/month.
- Why: Low enough that a mistake shows up early, high enough that normal sprint work doesn't trigger constant alerts I'd learn to ignore. The forecast alert warns before the money is spent.
- Alternative considered: $25 (too noisy once Dataproc runs), $100 (alerts too late).
- Revisit: before Sprint 6 (Composer) and Sprint 7 (Looker).

## D-003 Budget excludes credits (RC-2)
- Decision: credit_types_treatment = EXCLUDE_ALL_CREDITS.
- Why: The provider default subtracts credits. With $300 of free-trial credit, net spend stays $0, so the budget would never alert. Excluding credits measures real usage.

## D-004 BigQuery daily scan quota = 500 GiB; budget is alert-only (RC-2)
- Decision: Quota override on bigquery.googleapis.com/quota/query/usage, /d/project = 512,000 MiB. No enforced spend cap.
- Why: A budget only notifies; the quota is a hard stop on the most likely runaway cost (a full scan of billions of taxi rows). 500 GiB/day costs at most ~$3/day on-demand.
- Alternative considered: Enforced spend cap on the budget. Rejected for now because it pauses every service, including pipelines mid-run.
- Note: Uses the google-beta provider; the resource is not in hashicorp/google.

## D-005 Remote state in GCS; state bucket created by a bootstrap config (RC-3)
- Decision: Terraform state for the main config lives in gs://ridecast-dev-tfstate under prefix ridecast/dev (backend.tf). The bucket itself is created by a separate root module, terraform/bootstrap/, which keeps its own state locally (gitignored).
- Bucket settings: us-central1, Standard; object versioning on; lifecycle deletes noncurrent versions once 10 newer exist; uniform bucket-level access; public access prevention enforced; force_destroy = false; prevent_destroy = true.
- Why: Local state can be lost with the laptop, can't be shared with CI or teammates, and has no locking. The GCS backend locks natively (conditional create of default.tflock, HTTP 412 for the loser), so no extra lock table is needed (unlike DynamoDB on AWS). The state bucket can't live in the state it holds, so it needs its own config.
- Alternatives considered:
  - gcloud storage buckets create + terraform import: faster, but settings live only in shell history and are easy to get wrong.
  - Migrate bootstrap's own state into the same bucket (prefix ridecast/bootstrap): no local file, but circular. Losing the bucket loses the record of how to rebuild it.
- Recovery plan:
  - Bad or corrupted main state: restore an older generation of default.tfstate (tested in RC-3: copy #generation over the live object, then plan).
  - Bootstrap local state lost: bucket still exists; re-adopt it with an import block (id = bucket name).
  - Bucket deleted: soft delete keeps it 7 days; after that, re-run bootstrap and import the main resources.
- Note: Versioning is undo, not backup. A real backup would be an independent copy in another project; not worth it for one small state file today.
- Note: State and plan output contain sensitive values (e.g. the billing account in the budget ID), so access is IAM-only and state is never committed.