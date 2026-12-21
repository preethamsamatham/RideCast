# IAM: service accounts and grants (RC-7)

All grants are additive `_iam_member` resources in `terraform/modules/iam`. No basic roles (Owner/Editor/Viewer) on any service account. No keys: humans impersonate, GCP services attach, CI uses WIF (RC-10).

| Service account | Role | Resource | Why |
|---|---|---|---|
| rc-ingest | storage.objectCreator | bucket landing | Upload TLC files |
| rc-ingest | storage.objectViewer | bucket landing | Check if a file exists (idempotent re-runs) |
| rc-dataproc | storage.objectAdmin | bucket landing | Read, then delete after copy to raw |
| rc-dataproc | storage.objectCreator | bucket raw | Add files; no delete, raw is immutable |
| rc-dataproc | storage.objectViewer | bucket raw | Read raw for re-processing |
| rc-dataproc | storage.objectAdmin | bucket curated | Write and rewrite cleaned Parquet |
| rc-dataproc | storage.objectAdmin | bucket temp | Spark and BigQuery connector scratch |
| rc-dataproc | storage.objectViewer | bucket code | Read PySpark job files |
| rc-dataproc | bigquery.dataEditor | dataset raw | Load cleaned trips |
| rc-dataproc | bigquery.jobUser | project | Run load/query jobs (jobs are project-scoped) |
| rc-dataproc | dataproc.worker | project | Dataproc VMs talk to the service (no lower scope) |
| rc-dbt | bigquery.dataViewer | dataset raw | Read sources, never change them |
| rc-dbt | bigquery.dataEditor | dataset staging | Build staging models |
| rc-dbt | bigquery.dataEditor | dataset marts | Build marts |
| rc-dbt | bigquery.jobUser | project | Run queries |
| rc-composer | (none yet) | | composer.worker is broad; added in Sprint 6 with the environment |
| user (impersonator_email) | iam.serviceAccountTokenCreator | service account rc-ingest | Laptop tests run as rc-ingest |
| rc-dataproc | bigquery.dataEditor | dataset ops | Write DQ results to ops.dq_results (RC-19) |

## Verified (Dec 9)
- As rc-ingest: upload to landing succeeded; delete returned 403 `storage.objects.delete` denied.
- Side effect: rc-ingest cannot overwrite objects (overwrite = delete + create), so ingest must skip existing files.


## Known gap (RC-20)
- rc-dataproc's project-level roles/dataproc.worker includes storage.objects.* permissions for every bucket in the project, so the bucket-level grants above are not the real limit on what Dataproc VMs can read or write. The Dataproc docs suggest a custom role with the Worker permissions but narrower storage.objects permissions (https://docs.cloud.google.com/managed-spark/docs/concepts/configuring-clusters/service-accounts). Not fixed yet: a hardening story for Sprint 12 (governance).
