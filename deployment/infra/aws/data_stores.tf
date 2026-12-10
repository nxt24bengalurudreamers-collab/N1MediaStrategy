# Image repositories, upload bucket, PostgreSQL and secret containers.

data "aws_caller_identity" "current" {}

locals {
  account_id     = data.aws_caller_identity.current.account_id
  image_registry = "${local.account_id}.dkr.ecr.${var.aws_region}.amazonaws.com/${var.project}"
  bucket_name    = "${local.name}-uploads-${local.account_id}"
  db_name        = "media_engine_v1"
  db_user        = "media_admin"

  api_services = toset(["platform", "strategy", "optimization"])
  all_services = toset(["platform", "strategy", "optimization", "frontend"])
}

# One repository per container, named <project>/<container>. Tags are immutable (the SHA never changes).
resource "aws_ecr_repository" "image" {
  for_each             = var.create_ecr ? local.all_services : toset([])
  name                 = "${var.project}/${each.key}"
  image_tag_mutability = "IMMUTABLE"
  force_delete         = false

  image_scanning_configuration {
    scan_on_push = true
  }
}

resource "aws_s3_bucket" "uploads" {
  bucket        = local.bucket_name
  force_destroy = false
}

resource "aws_s3_bucket_versioning" "uploads" {
  bucket = aws_s3_bucket.uploads.id

  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "uploads" {
  bucket = aws_s3_bucket.uploads.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_public_access_block" "uploads" {
  bucket                  = aws_s3_bucket.uploads.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# The password is generated here and written only into the DATABASE_URL secret. It lives in the
# encrypted remote state (see D-027). Rotate by re-applying after changing the generator.
resource "random_password" "db" {
  length  = 32
  special = false
}

resource "aws_db_subnet_group" "this" {
  name       = local.name
  subnet_ids = aws_subnet.private[*].id
}

resource "aws_db_instance" "this" {
  identifier                 = "${local.name}-pg"
  engine                     = "postgres"
  engine_version             = "16"
  instance_class             = var.db_instance_class
  allocated_storage          = var.db_allocated_storage
  storage_encrypted          = true
  db_name                    = local.db_name
  username                   = local.db_user
  password                   = random_password.db.result
  db_subnet_group_name       = aws_db_subnet_group.this.name
  vpc_security_group_ids     = [aws_security_group.db.id]
  publicly_accessible        = false
  multi_az                   = false
  backup_retention_period    = 7
  auto_minor_version_upgrade = true
  deletion_protection        = var.db_deletion_protection
  skip_final_snapshot        = !var.db_deletion_protection
  final_snapshot_identifier  = "${local.name}-final"
}

resource "aws_secretsmanager_secret" "database_url" {
  name                    = "${local.name}/database-url"
  recovery_window_in_days = 7
}

resource "aws_secretsmanager_secret_version" "database_url" {
  secret_id     = aws_secretsmanager_secret.database_url.id
  secret_string = "postgresql+psycopg://${local.db_user}:${random_password.db.result}@${aws_db_instance.this.address}:5432/${local.db_name}"
}

# Values for these two are set once by the team outside git (runbooks/rotate-secret.md).
resource "aws_secretsmanager_secret" "llm_api_key" {
  name                    = "${local.name}/llm-api-key"
  recovery_window_in_days = 7
}

resource "aws_secretsmanager_secret" "oidc_client_secret" {
  name                    = "${local.name}/oidc-client-secret"
  recovery_window_in_days = 7
}
