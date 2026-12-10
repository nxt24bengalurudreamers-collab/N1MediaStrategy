variable "project" {
  description = "Prefix for every resource name."
  type        = string
  default     = "media-engine"
}

variable "env" {
  description = "Environment name. Must equal the GitHub Environment name (dev or demo)."
  type        = string

  validation {
    condition     = contains(["dev", "demo"], var.env)
    error_message = "env must be dev or demo. prod is out of V1 scope (10_cloud_deployment_plan.md section 3)."
  }
}

variable "aws_region" {
  description = "AWS region for every resource (Q-009)."
  type        = string
}

variable "github_repository" {
  description = "GitHub repository as owner/name. Used in the OIDC trust condition."
  type        = string

  validation {
    condition     = can(regex("^[^/]+/[^/]+$", var.github_repository))
    error_message = "Use owner/name, for example owner/repo."
  }
}

variable "create_oidc_provider" {
  description = "Create the GitHub OIDC provider in this account. Set false when it already exists."
  type        = bool
  default     = true
}

variable "create_ecr" {
  description = "Create the image repositories. Only one environment per account should set true; demo shares dev's images."
  type        = bool
  default     = true
}

variable "domain_name" {
  description = "Public host name, for example media-dev.example.com. The team points a DNS CNAME at the ALB output alb_dns_name."
  type        = string
}

variable "certificate_arn" {
  description = "ACM certificate ARN in aws_region that covers domain_name."
  type        = string
}

variable "vpc_cidr" {
  description = "VPC CIDR block. Two public and two private /24 subnets are carved from it."
  type        = string
  default     = "10.20.0.0/16"
}

variable "single_nat_gateway" {
  description = "One NAT gateway (cheaper, fine for dev and demo) or one per availability zone."
  type        = bool
  default     = true
}

variable "container_port" {
  description = "Port the four containers listen on (06_config_env_vars.md uses 8000)."
  type        = number
  default     = 8000
}

variable "service_cpu" {
  description = "Fargate CPU units per task (1024 = 1 vCPU)."
  type        = number
  default     = 512
}

variable "service_memory" {
  description = "Fargate memory in MiB per task."
  type        = number
  default     = 1024
}

variable "desired_count" {
  description = "Tasks per service. dev 1, demo 2 (10_cloud_deployment_plan.md section 2)."
  type        = number
  default     = 1
}

variable "db_instance_class" {
  description = "RDS instance class."
  type        = string
  default     = "db.t4g.micro"
}

variable "db_allocated_storage" {
  description = "RDS storage in GiB."
  type        = number
  default     = 20
}

variable "db_deletion_protection" {
  description = "Protect the database from deletion. Keep true for demo."
  type        = bool
  default     = true
}

variable "log_retention_days" {
  description = "CloudWatch log retention."
  type        = number
  default     = 30
}

variable "placeholder_image" {
  description = "Image used only until the first real deploy. The pipeline replaces it and Terraform ignores the change."
  type        = string
  default     = "public.ecr.aws/docker/library/python:3.12-slim"
}

variable "placeholder_command" {
  description = "Command for the placeholder image so it listens on container_port. Empty list = no command. The deploy script removes it from service tasks."
  type        = list(string)
  default     = ["python", "-m", "http.server", "8000"]
}

variable "auth_mode" {
  description = "AUTH_MODE for the API containers. stub is allowed only in dev."
  type        = string
  default     = "stub"

  validation {
    condition     = contains(["stub", "oidc"], var.auth_mode)
    error_message = "auth_mode must be stub or oidc."
  }
}

variable "oidc_issuer_url" {
  description = "OIDC issuer for sign-in (OIDC_ISSUER_URL). Needed when auth_mode is oidc."
  type        = string
  default     = ""
}

variable "oidc_audience" {
  description = "OIDC client id (OIDC_AUDIENCE). Needed when auth_mode is oidc."
  type        = string
  default     = ""
}

variable "llm_provider" {
  description = "LLM_PROVIDER. mock is allowed in dev only (D-013)."
  type        = string
  default     = "mock"

  validation {
    condition     = contains(["mock", "dentsu_gpt", "bedrock", "azure_openai"], var.llm_provider)
    error_message = "llm_provider must be mock, dentsu_gpt, bedrock or azure_openai."
  }
}

variable "terraform_policy_arn" {
  description = "Policy attached to the Terraform role used by infra.yml. AdministratorAccess for V1; narrow it with the security team (Q-050)."
  type        = string
  default     = "arn:aws:iam::aws:policy/AdministratorAccess"
}

check "demo_guardrails" {
  assert {
    condition     = var.env != "demo" || (var.auth_mode == "oidc" && var.llm_provider != "mock")
    error_message = "demo needs AUTH_MODE=oidc and an approved LLM provider (06_config_env_vars.md section 8; D-013, D-016)."
  }
}

check "oidc_settings" {
  assert {
    condition     = var.auth_mode != "oidc" || (var.oidc_issuer_url != "" && var.oidc_audience != "")
    error_message = "auth_mode oidc needs oidc_issuer_url and oidc_audience."
  }
}
