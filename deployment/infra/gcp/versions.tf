terraform {
  required_version = ">= 1.10.0"

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 6.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.6"
    }
  }

  # Bucket and prefix come from envs/<env>.backend.hcl (terraform init -backend-config=...).
  # GCS locks state automatically.
  backend "gcs" {}
}

provider "google" {
  project = var.project_id
  region  = var.region

  default_labels = {
    project     = var.project
    environment = var.env
    managed_by  = "terraform"
  }
}
