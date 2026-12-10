terraform {
  required_version = ">= 1.10.0" # 1.10 is needed for S3 native state locking (use_lockfile)

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.80"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.6"
    }
  }

  # Bucket, key and region come from envs/<env>.backend.hcl (terraform init -backend-config=...)
  backend "s3" {}
}

provider "aws" {
  region = var.aws_region

  default_tags {
    tags = {
      project     = var.project
      environment = var.env
      managed_by  = "terraform"
    }
  }
}
