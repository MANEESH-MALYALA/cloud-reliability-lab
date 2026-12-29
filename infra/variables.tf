variable "region" {
  type        = string
  description = "AWS commercial region."
  default     = "ap-south-1"
}

variable "availability_zones" {
  type        = list(string)
  description = "Two distinct Availability Zones in the selected region."
  default     = ["ap-south-1a", "ap-south-1b"]

  validation {
    condition     = length(var.availability_zones) == 2 && length(distinct(var.availability_zones)) == 2
    error_message = "Provide exactly two distinct Availability Zones."
  }
}

variable "image_uri" {
  type        = string
  description = "Existing immutable container image URI (repository@sha256:digest)."

  validation {
    condition     = can(regex("^.+@sha256:[0-9a-f]{64}$", var.image_uri))
    error_message = "Use an immutable sha256 image digest, not a mutable tag."
  }
}

variable "allowed_client_cidr" {
  type        = string
  description = "IPv4 CIDR allowed to access the lab ALB. Prefer your own /32, not the whole internet."

  validation {
    condition     = can(cidrnetmask(var.allowed_client_cidr)) && var.allowed_client_cidr != "0.0.0.0/0"
    error_message = "Provide a valid restricted IPv4 CIDR."
  }
}

variable "desired_count" {
  type        = number
  description = "Lab ECS task count; two tasks demonstrate redundancy."
  default     = 2

  validation {
    condition     = var.desired_count >= 1 && var.desired_count <= 3 && floor(var.desired_count) == var.desired_count
    error_message = "Use an integer from 1 to 3 tasks."
  }
}

variable "alarm_actions" {
  type        = list(string)
  description = "Optional existing SNS topic ARNs for alarm notifications."
  default     = []
}
