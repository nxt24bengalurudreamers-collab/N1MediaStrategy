# Non-secret values for demo. Shares dev's image repositories (create_ecr = false), so the same tag runs in both.
# demo refuses stub auth and the mock LLM (checks in variables.tf). Set llm_provider to the approved
# provider once Q-007 is answered. Until then the plan fails on purpose.

project           = "media-engine"
env               = "demo"
aws_region        = "REPLACE_WITH_REGION"
github_repository = "nxt24bengalurudreamers-collab/N1MediaStrategy"

domain_name     = "REPLACE_WITH_DEMO_HOST"
certificate_arn = "REPLACE_WITH_ACM_ARN"

create_oidc_provider   = false
create_ecr             = false
desired_count          = 2
db_deletion_protection = true

auth_mode       = "oidc"
oidc_issuer_url = "REPLACE_WITH_ISSUER_URL"
oidc_audience   = "REPLACE_WITH_CLIENT_ID"
llm_provider    = "mock"
