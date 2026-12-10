# ECS Fargate: cluster, IAM, logs, task definitions (services and migrations), ECS services.
# Terraform owns the infrastructure. The pipeline owns the image: deploy.sh registers new task
# definition revisions, and ignore_changes below stops Terraform from reverting them.

data "aws_iam_policy_document" "ecs_tasks_assume" {
  statement {
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["ecs-tasks.amazonaws.com"]
    }
  }
}

locals {
  secret_arns = [
    aws_secretsmanager_secret.database_url.arn,
    aws_secretsmanager_secret.llm_api_key.arn,
    aws_secretsmanager_secret.oidc_client_secret.arn,
  ]

  # Plain configuration (names from doc/architecture/06_config_env_vars.md).
  base_env = [
    { name = "APP_ENV", value = var.env },
    { name = "LOG_LEVEL", value = "INFO" },
    { name = "AUTH_MODE", value = var.auth_mode },
    { name = "OIDC_ISSUER_URL", value = var.oidc_issuer_url },
    { name = "OIDC_AUDIENCE", value = var.oidc_audience },
    { name = "LLM_PROVIDER", value = var.llm_provider },
    { name = "LLM_API_KEY_REF", value = aws_secretsmanager_secret.llm_api_key.name },
    { name = "OBJECT_STORE_ENDPOINT", value = "https://s3.${var.aws_region}.amazonaws.com" },
    { name = "OBJECT_STORE_BUCKET", value = aws_s3_bucket.uploads.bucket },
    { name = "FRONTEND_PUBLIC_URL", value = "https://${var.domain_name}" },
    { name = "PLATFORM_SVC_BASE_URL", value = "https://${var.domain_name}/api/platform" },
    { name = "STRATEGY_SVC_BASE_URL", value = "https://${var.domain_name}/api/strategy" },
    { name = "OPTIMIZATION_SVC_BASE_URL", value = "https://${var.domain_name}/api/optimization" },
  ]

  # ECS injects secrets from Secrets Manager at start. They are never plain values.
  api_secrets = [
    { name = "DATABASE_URL", valueFrom = aws_secretsmanager_secret.database_url.arn },
  ]

  service_env = {
    for s in local.api_services : s => concat(local.base_env, [
      { name = "DB_SCHEMA", value = s },
      { name = "SERVICE_NAME", value = s },
    ])
  }

  container_base = {
    for s in local.all_services : s => merge(
      {
        name         = s
        image        = var.placeholder_image
        essential    = true
        portMappings = [{ containerPort = var.container_port, protocol = "tcp" }]
        environment  = lookup(local.service_env, s, [])
        secrets      = contains(local.api_services, s) ? local.api_secrets : []
        logConfiguration = {
          logDriver = "awslogs"
          options = {
            "awslogs-group"         = aws_cloudwatch_log_group.service[s].name
            "awslogs-region"        = var.aws_region
            "awslogs-stream-prefix" = "app"
          }
        }
      },
      length(var.placeholder_command) > 0 ? { command = var.placeholder_command } : {}
    )
  }
}

resource "aws_iam_role" "execution" {
  name               = "${local.name}-ecs-execution"
  assume_role_policy = data.aws_iam_policy_document.ecs_tasks_assume.json
}

resource "aws_iam_role_policy_attachment" "execution" {
  role       = aws_iam_role.execution.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy"
}

resource "aws_iam_role_policy" "execution_secrets" {
  name = "read-app-secrets"
  role = aws_iam_role.execution.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["secretsmanager:GetSecretValue"]
      Resource = local.secret_arns
    }]
  })
}

# Task role per API container: only its own needs (upload bucket and the LLM key reference).
resource "aws_iam_role" "task" {
  for_each           = local.api_services
  name               = "${local.name}-${each.key}-task"
  assume_role_policy = data.aws_iam_policy_document.ecs_tasks_assume.json
}

resource "aws_iam_role_policy" "task" {
  for_each = local.api_services
  name     = "app-access"
  role     = aws_iam_role.task[each.key].id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      { Effect = "Allow", Action = ["s3:ListBucket"], Resource = aws_s3_bucket.uploads.arn },
      { Effect = "Allow", Action = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"], Resource = "${aws_s3_bucket.uploads.arn}/*" },
      { Effect = "Allow", Action = ["secretsmanager:GetSecretValue"], Resource = [aws_secretsmanager_secret.llm_api_key.arn] },
    ]
  })
}

resource "aws_cloudwatch_log_group" "service" {
  for_each          = local.all_services
  name              = "/ecs/${local.name}/${each.key}"
  retention_in_days = var.log_retention_days
}

resource "aws_cloudwatch_log_group" "migrate" {
  for_each          = local.api_services
  name              = "/ecs/${local.name}/migrate-${each.key}"
  retention_in_days = var.log_retention_days
}

resource "aws_ecs_cluster" "this" {
  name = local.name

  setting {
    name  = "containerInsights"
    value = "enabled"
  }
}

resource "aws_ecs_task_definition" "service" {
  for_each                 = local.all_services
  family                   = "${local.name}-${each.key}"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = var.service_cpu
  memory                   = var.service_memory
  execution_role_arn       = aws_iam_role.execution.arn
  task_role_arn            = try(aws_iam_role.task[each.key].arn, null)
  container_definitions    = jsonencode([local.container_base[each.key]])
}

# Migration task definitions: same image as the service, command "migrate", no port, no service.
resource "aws_ecs_task_definition" "migrate" {
  for_each                 = local.api_services
  family                   = "${local.name}-migrate-${each.key}"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = 256
  memory                   = 512
  execution_role_arn       = aws_iam_role.execution.arn
  task_role_arn            = aws_iam_role.task[each.key].arn

  container_definitions = jsonencode([merge(local.container_base[each.key], {
    command      = ["migrate"]
    portMappings = []
    logConfiguration = {
      logDriver = "awslogs"
      options = {
        "awslogs-group"         = aws_cloudwatch_log_group.migrate[each.key].name
        "awslogs-region"        = var.aws_region
        "awslogs-stream-prefix" = "migrate"
      }
    }
  })])
}

resource "aws_ecs_service" "service" {
  for_each                          = local.all_services
  name                              = "${local.name}-${each.key}"
  cluster                           = aws_ecs_cluster.this.id
  task_definition                   = aws_ecs_task_definition.service[each.key].arn
  desired_count                     = var.desired_count
  launch_type                       = "FARGATE"
  health_check_grace_period_seconds = 60

  network_configuration {
    subnets          = aws_subnet.private[*].id
    security_groups  = [aws_security_group.service.id]
    assign_public_ip = false
  }

  load_balancer {
    target_group_arn = aws_lb_target_group.service[each.key].arn
    container_name   = each.key
    container_port   = var.container_port
  }

  deployment_circuit_breaker {
    enable   = true
    rollback = true
  }

  lifecycle {
    ignore_changes = [task_definition]
  }

  depends_on = [aws_lb_listener.https, aws_lb_listener_rule.api]
}
