# Artifact Registry, upload bucket, Cloud SQL (PostgreSQL 16, private IP) and secret containers.

# One repository for all four images, named by the project. Images are <registry>/<container>:<sha>.
resource "google_artifact_registry_repository" "images" {
  count         = var.create_registry ? 1 : 0
  location      = var.region
  repository_id = var.project
  format        = "DOCKER"
  description   = "Container images for ${var.project}. Tags are commit SHAs."
  depends_on    = [google_project_service.apis]
}

resource "google_storage_bucket" "uploads" {
  name                        = "${var.project_id}-${local.name}-uploads"
  location                    = var.region
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  force_destroy               = false

  versioning {
    enabled = true
  }
}

# The password is generated here and written only into the DATABASE_URL secret. It lives in the
# encrypted, access-restricted remote state (D-027).
resource "random_password" "db" {
  length  = 32
  special = false
}

resource "google_sql_database_instance" "this" {
  name                = "${local.name}-pg"
  region              = var.region
  database_version    = "POSTGRES_16"
  deletion_protection = var.db_deletion_protection

  settings {
    tier              = var.db_tier
    availability_type = "ZONAL"
    disk_autoresize   = true

    backup_configuration {
      enabled                        = true
      point_in_time_recovery_enabled = true
    }

    ip_configuration {
      ipv4_enabled    = false
      private_network = google_compute_network.this.id
    }
  }

  depends_on = [google_service_networking_connection.private_services]
}

resource "google_sql_database" "app" {
  name     = "media_engine_v1"
  instance = google_sql_database_instance.this.name
}

resource "google_sql_user" "app" {
  name     = "media_admin"
  instance = google_sql_database_instance.this.name
  password = random_password.db.result
}

resource "google_secret_manager_secret" "database_url" {
  secret_id = "${local.name}-database-url"

  replication {
    auto {}
  }

  depends_on = [google_project_service.apis]
}

resource "google_secret_manager_secret_version" "database_url" {
  secret      = google_secret_manager_secret.database_url.id
  secret_data = "postgresql+psycopg://${google_sql_user.app.name}:${random_password.db.result}@${google_sql_database_instance.this.private_ip_address}:5432/${google_sql_database.app.name}"
}

# Values for these two are set once by the team outside git (runbooks/rotate-secret.md).
resource "google_secret_manager_secret" "llm_api_key" {
  secret_id = "${local.name}-llm-api-key"

  replication {
    auto {}
  }

  depends_on = [google_project_service.apis]
}

resource "google_secret_manager_secret" "oidc_client_secret" {
  secret_id = "${local.name}-oidc-client-secret"

  replication {
    auto {}
  }

  depends_on = [google_project_service.apis]
}
