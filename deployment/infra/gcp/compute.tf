# Cloud Run: one service per container, one job per schema migration, runtime and deploy identities.
# Terraform owns configuration. The pipeline owns the image: deploy.sh updates the image, and
# lifecycle.ignore_changes stops Terraform from reverting it.

locals {
  # Plain configuration (names from doc/architecture/06_config_env_vars.md).
  base_env = [
    { name = "APP_ENV", value = var.env },
    { name = "LOG_LEVEL", value = "INFO" },
    { name = "AUTH_MODE", value = var.auth_mode },
    { name = "OIDC_ISSUER_URL", value = var.oidc_issuer_url },
    { name = "OIDC_AUDIENCE", value = var.oidc_audience },
    { name = "LLM_PROVIDER", value = var.llm_provider },
    { name = "LLM_API_KEY_REF", value = google_secret_manager_secret.llm_api_key.secret_id },
    { name = "OBJECT_STORE_ENDPOINT", value = "https://storage.googleapis.com" },
    { name = "OBJECT_STORE_BUCKET", value = google_storage_bucket.uploads.name },
    { name = "FRONTEND_PUBLIC_URL", value = "https://${var.domain_name}" },
    { name = "PLATFORM_SVC_BASE_URL", value = "https://${var.domain_name}/api/platform" },
    { name = "STRATEGY_SVC_BASE_URL", value = "https://${var.domain_name}/api/strategy" },
    { name = "OPTIMIZATION_SVC_BASE_URL", value = "https://${var.domain_name}/api/optimization" },
  ]

  # Secret values are read by Cloud Run at start, never stored as plain env values.
  api_secret_env = {
    DATABASE_URL = google_secret_manager_secret.database_url.secret_id
  }

  service_env = {
    for s in local.api_services : s => concat(local.base_env, [
      { name = "DB_SCHEMA", value = s },
      { name = "SERVICE_NAME", value = s },
    ])
  }

  api_secret_ids = [
    google_secret_manager_secret.database_url.secret_id,
    google_secret_manager_secret.llm_api_key.secret_id,
    google_secret_manager_secret.oidc_client_secret.secret_id,
  ]

  api_secret_grants = {
    for pair in setproduct(tolist(local.api_services), local.api_secret_ids) : "${pair[0]}-${pair[1]}" => pair
  }
}

# Runtime identity per container. Least privilege: only what that container reads or writes.
resource "google_service_account" "service" {
  for_each     = local.all_services
  account_id   = substr("${local.name}-${each.key}", 0, 30)
  display_name = "${local.name} ${each.key} runtime"
}

resource "google_secret_manager_secret_iam_member" "api_secret_access" {
  for_each  = local.api_secret_grants
  project   = var.project_id
  secret_id = each.value[1]
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.service[each.value[0]].email}"
}

resource "google_storage_bucket_iam_member" "api_bucket_access" {
  for_each = local.api_services
  bucket   = google_storage_bucket.uploads.name
  role     = "roles/storage.objectUser"
  member   = "serviceAccount:${google_service_account.service[each.key].email}"
}

resource "google_cloud_run_v2_service" "svc" {
  for_each            = local.all_services
  name                = "${local.name}-${each.key}"
  location            = var.region
  ingress             = "INGRESS_TRAFFIC_INTERNAL_LOAD_BALANCER"
  deletion_protection = false

  template {
    service_account = google_service_account.service[each.key].email

    scaling {
      min_instance_count = var.min_instances
      max_instance_count = var.max_instances
    }

    vpc_access {
      network_interfaces {
        network    = google_compute_network.this.id
        subnetwork = google_compute_subnetwork.app.id
      }
      egress = "PRIVATE_RANGES_ONLY"
    }

    containers {
      image = var.placeholder_image

      ports {
        container_port = var.container_port
      }

      resources {
        limits = {
          cpu    = "1"
          memory = "512Mi"
        }
      }

      dynamic "env" {
        for_each = contains(local.api_services, each.key) ? lookup(local.service_env, each.key, []) : []
        content {
          name  = env.value.name
          value = env.value.value
        }
      }

      dynamic "env" {
        for_each = contains(local.api_services, each.key) ? local.api_secret_env : {}
        content {
          name = env.key
          value_source {
            secret_key_ref {
              secret  = env.value
              version = "latest"
            }
          }
        }
      }
    }
  }

  lifecycle {
    ignore_changes = [template[0].containers[0].image]
  }

  depends_on = [google_project_service.apis, google_secret_manager_secret_iam_member.api_secret_access]
}

# Migration jobs: same image as the service, args "migrate", run once per schema by deploy.sh.
resource "google_cloud_run_v2_job" "migrate" {
  for_each            = local.api_services
  name                = "${local.name}-migrate-${each.key}"
  location            = var.region
  deletion_protection = false

  template {
    task_count = 1

    template {
      service_account = google_service_account.service[each.key].email
      max_retries     = 0
      timeout         = "600s"

      vpc_access {
        network_interfaces {
          network    = google_compute_network.this.id
          subnetwork = google_compute_subnetwork.app.id
        }
        egress = "PRIVATE_RANGES_ONLY"
      }

      containers {
        image = var.placeholder_image
        args  = ["migrate"]

        resources {
          limits = {
            cpu    = "1"
            memory = "512Mi"
          }
        }

        dynamic "env" {
          for_each = lookup(local.service_env, each.key, [])
          content {
            name  = env.value.name
            value = env.value.value
          }
        }

        dynamic "env" {
          for_each = local.api_secret_env
          content {
            name = env.key
            value_source {
              secret_key_ref {
                secret  = env.value
                version = "latest"
              }
            }
          }
        }
      }
    }
  }

  lifecycle {
    ignore_changes = [template[0].template[0].containers[0].image]
  }

  depends_on = [google_project_service.apis, google_secret_manager_secret_iam_member.api_secret_access]
}

# Public invoker only on the services. Ingress already limits traffic to the load balancer.
resource "google_cloud_run_v2_service_iam_member" "public" {
  for_each = var.public_lb_access ? local.all_services : toset([])
  project  = var.project_id
  location = var.region
  name     = google_cloud_run_v2_service.svc[each.key].name
  role     = "roles/run.invoker"
  member   = "allUsers"
}

# Deploy identity (GitHub deploy workflows): push images, update services, run migration jobs.
resource "google_service_account" "deployer" {
  account_id   = substr("${local.name}-deployer", 0, 30)
  display_name = "${local.name} GitHub deployer"
}

resource "google_project_iam_member" "deployer" {
  for_each = toset(["roles/run.developer", "roles/artifactregistry.writer"])
  project  = var.project_id
  role     = each.key
  member   = "serviceAccount:${google_service_account.deployer.email}"
}

resource "google_service_account_iam_member" "deployer_act_as_runtime" {
  for_each           = local.all_services
  service_account_id = google_service_account.service[each.key].name
  role               = "roles/iam.serviceAccountUser"
  member             = "serviceAccount:${google_service_account.deployer.email}"
}

# Terraform identity (infra workflow).
resource "google_service_account" "terraform" {
  account_id   = substr("${local.name}-terraform", 0, 30)
  display_name = "${local.name} GitHub Terraform"
}

resource "google_project_iam_member" "terraform" {
  project = var.project_id
  role    = var.terraform_project_role
  member  = "serviceAccount:${google_service_account.terraform.email}"
}
