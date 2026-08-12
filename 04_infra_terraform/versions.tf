terraform {
  required_version = ">= 1.5.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }

  # No backend configured on purpose - see the README in this folder for
  # what a real backend/provider block would need. Wiring one up here would
  # just be a stand-in that points nowhere.
}
