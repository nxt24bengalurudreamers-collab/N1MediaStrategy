output "image_registry" {
  description = "IMAGE_REGISTRY for the GitHub Environment. Images are <image_registry>/<container>:<tag>."
  value       = local.image_registry
}

output "service_url" {
  description = "SERVICE_URL for the GitHub Environment."
  value       = "https://${var.domain_name}"
}

output "alb_dns_name" {
  description = "Target of the DNS CNAME for domain_name."
  value       = aws_lb.this.dns_name
}

output "ecs_cluster_name" {
  description = "ECS cluster name. The pipeline derives the same name from project and env."
  value       = aws_ecs_cluster.this.name
}

output "deployer_role_arn" {
  description = "AWS_DEPLOYER_ROLE_ARN for the GitHub Environment."
  value       = aws_iam_role.deployer.arn
}

output "terraform_role_arn" {
  description = "AWS_TERRAFORM_ROLE_ARN for the GitHub Environment."
  value       = aws_iam_role.terraform.arn
}

output "uploads_bucket" {
  description = "Upload bucket name (OBJECT_STORE_BUCKET)."
  value       = aws_s3_bucket.uploads.bucket
}

output "database_endpoint" {
  description = "RDS endpoint host. Not a secret; the connection string is in Secrets Manager."
  value       = aws_db_instance.this.address
}
