terraform {
  backend "gcs" {
    bucket = "ridecast-dev-tfstate"
    prefix = "ridecast/dev"
  }
}