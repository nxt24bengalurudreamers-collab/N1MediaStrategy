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

variable "project_id" {
  description = "GCP project id that hosts this environment (Q-045)."
  type        = string
}

variable "region" {
  description = "GCP region for Cloud Run, Cloud SQL, Artifact Registry and the bucket (Q-009)."
  type        = string
}

variable "github_repository" {
  description = "GitHub repository as owner/name. Used in the Workload Identity Federation condition."
  type        = string

  validation {
    condition     = can(regex("^[^/]+/[^/]+$", var.github_repository))
    error_message = "Use owner/name, for example owner/repo."
  }
}

variable "create_registry" {
  description = "Create the Artifact Registry repository. Only one environment per project should set true; demo shares dev's images."
  type        = bool
  default     = true
}

variable "domain_name" {
  description = "Public host name, for example media-dev.example.com. Google issues the certificate once DNS points at lb_ip_address."
  type        = string
}

variable "subnet_cidr" {
  description = "CIDR for the app subnet (Cloud Run direct VPC egress)."
  type        = string
  default     = "10.30.0.0/24"
}

variable "container_port" {
  description = "Port the four containers listen on (06_config_env_vars.md uses 8000)."
  type        = number
  default     = 8000
}

variable "db_tier" {
  description = "Cloud SQL machine tier."
  type        = string
  default     = "db-f1-micro"
}

variable "db_deletion_protection" {
  description = "Protect the database from deletion. Keep true for demo."
  type        = bool
  default     = true
}

variable "min_instances" {
  description = "Minimum Cloud Run instances per service. 0 in dev (scale to zero), 1 in demo."
  type        = number
  default     = 0
}

variable "max_instances" {
  description = "Maximum Cloud Run instances per service."
  type        = number
  default     = 2
}

variable "public_lb_access" {
  description = "Grant allUsers the invoker role on the services. Access is still only through the load balancer (ingress is restricted). App-level auth is the control (D-016)."
  type        = bool
  default     = true
}

variable "placeholder_image" {
  description = "Image used only until the first real deploy. It listens on $PORT, which Cloud Run sets from container_port. The pipeline replaces it and Terraform ignores the change."
  type        = string
  default     = "us-docker.pkg.dev/cloudrun/container/hello"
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

variable "terraform_project_role" {
  description = "Project role for the Terraform service account used by infra.yml. roles/owner for V1; narrow it with the security team (Q-050)."
  type        = string
  default     = "roles/owner"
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
