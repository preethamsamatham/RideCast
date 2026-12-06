resource "google_storage_bucket" "temp" {
  name                        = "${var.project_id}-temp"
  location                    = var.location
  storage_class               = "STANDARD"
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  force_destroy               = true

  soft_delete_policy {
    retention_duration_seconds = 0
  }

  lifecycle_rule {
    condition {
      age = var.temp_delete_after_days
    }
    action {
      type = "Delete"
    }
  }
}

resource "google_storage_bucket" "landing" {
  name                        = "${var.project_id}-landing"
  location                    = var.location
  storage_class               = "STANDARD"
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  force_destroy               = false

  lifecycle_rule {
    condition {
      age            = var.landing_delete_after_days
      matches_prefix = ["incoming/"]
    }
    action {
      type = "Delete"
    }
  }
}

resource "google_storage_bucket" "raw" {
  name                        = "${var.project_id}-raw"
  location                    = var.location
  storage_class               = "STANDARD"
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  force_destroy               = false

  lifecycle_rule {
    condition {
      age                   = var.raw_cold_after_days
      matches_storage_class = ["STANDARD"]
    }
    action {
      type          = "SetStorageClass"
      storage_class = var.raw_cold_storage_class
    }
  }
  lifecycle {
    prevent_destroy = true
  }
}

resource "google_storage_bucket" "curated" {
  name                        = "${var.project_id}-curated"
  location                    = var.location
  storage_class               = "STANDARD"
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  force_destroy               = false
}

resource "google_storage_bucket" "code" {
  name                        = "${var.project_id}-code"
  location                    = var.location
  storage_class               = "STANDARD"
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  force_destroy               = false

  versioning {
    enabled = true
  }

  lifecycle_rule {
    condition {
      num_newer_versions = 3
    }
    action {
      type = "Delete"

    }
  }
}

