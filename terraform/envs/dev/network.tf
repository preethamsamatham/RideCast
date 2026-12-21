# RC-20: what a Dataproc cluster needs that outlives the cluster (D-013).
# The cluster itself is created and deleted by scripts/dataproc_cluster.sh.

resource "google_project_service" "this" {
  for_each = toset([
    "compute.googleapis.com",
    "dataproc.googleapis.com",
  ])

  project            = var.project_id
  service            = each.value
  disable_on_destroy = false # never switch an API off on destroy
}

resource "google_compute_network" "rc" {
  project                 = var.project_id
  name                    = "rc-vpc"
  auto_create_subnetworks = false # custom mode: we create the subnets

  depends_on = [google_project_service.this]
}

resource "google_compute_subnetwork" "dataproc" {
  project                  = var.project_id
  name                     = "rc-dataproc-${var.region}"
  region                   = var.region
  network                  = google_compute_network.rc.id
  ip_cidr_range            = "10.10.0.0/24"
  private_ip_google_access = true # internal-IP-only VMs reach GCS and BigQuery
}

resource "google_compute_firewall" "dataproc_internal" {
  project   = var.project_id
  name      = "rc-allow-dataproc-internal"
  network   = google_compute_network.rc.id
  direction = "INGRESS"

  allow {
    protocol = "tcp"
  }
  allow {
    protocol = "udp"
  }
  allow {
    protocol = "icmp"
  }

  # Only VMs running as rc-dataproc, and only from each other.
  source_service_accounts = [module.iam.emails["dataproc"]]
  target_service_accounts = [module.iam.emails["dataproc"]]
}
