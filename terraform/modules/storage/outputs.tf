output "bucket_names" {
  description = "Data lake bucket names, keyed by zone"
  value = {
    landing = google_storage_bucket.landing.name
    raw     = google_storage_bucket.raw.name
    curated = google_storage_bucket.curated.name
    temp    = google_storage_bucket.temp.name
    code    = google_storage_bucket.code.name
  }
}