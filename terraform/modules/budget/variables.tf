variable "billing_account" {
  type        = string
  description = "Billing account ID that owns the budget"
}

variable "project_number" {
  type        = string
  description = "Numeric project number the budget watches"
}

variable "amount_usd" {
  type        = number
  description = "Monthly budget in USD"
}

variable "display_name" {
  type    = string
  default = "ridecast-monthly"
}

variable "alert_thresholds" {
  type        = list(number)
  default     = [0.5, 0.9, 1.0]
  description = "Actual-spend alert points as fractions of the budget"
}