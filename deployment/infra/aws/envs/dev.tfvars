# Non-secret values for dev. No secret goes in this file (I-09; secrets live in Secrets Manager).
# Replace each REPLACE_ value before the first plan. Open items: Q-009 region, Q-045 account.

project           = "media-engine"
env               = "dev"
aws_region        = "REPLACE_WITH_REGION"
github_repository = "nxt24bengalurudreamers-collab/N1MediaStrategy"

domain_name     = "REPLACE_WITH_DEV_HOST"
certificate_arn = "REPLACE_WITH_ACM_ARN"

create_oidc_provider   = true
create_ecr             = true
desired_count          = 1
db_deletion_protection = false

auth_mode    = "stub"
llm_provider = "mock"
