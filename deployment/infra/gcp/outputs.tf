output "image_registry" {
  description = "IMAGE_REGISTRY for the GitHub Environment. Images are <image_registry>/<container>:<tag>."
  value       = "${var.region}-docker.pkg.dev/${var.project_id}/${var.project}"
}

output "service_url" {
  description = "SERVICE_URL for the GitHub Environment."
  value       = "https://${var.domain_name}"
}

output "lb_ip_address" {
  description = "Target of the DNS A record for domain_name."
  value       = google_compute_global_address.lb.address
}

output "gcp_project_id" {
  description = "GCP_PROJECT_ID for the GitHub Environment."
  value       = var.project_id
}

output "gcp_region" {
  description = "GCP_REGION for the GitHub Environment."
  value       = var.region
}

output "workload_identity_provider" {
  description = "GCP_WORKLOAD_IDENTITY_PROVIDER for the GitHub Environment."
  value       = google_iam_workload_identity_pool_provider.github.name
}

output "deployer_service_account" {
  description = "GCP_DEPLOYER_SA for the GitHub Environment."
  value       = google_service_account.deployer.email
}

output "terraform_service_account" {
  description = "GCP_TERRAFORM_SA for the GitHub Environment."
  value       = google_service_account.terraform.email
}

output "uploads_bucket" {
  description = "Upload bucket name (OBJECT_STORE_BUCKET)."
  value       = google_storage_bucket.uploads.name
}

output "database_private_ip" {
  description = "Cloud SQL private IP. Not a secret; the connection string is in Secret Manager."
  value       = google_sql_database_instance.this.private_ip_address
}
