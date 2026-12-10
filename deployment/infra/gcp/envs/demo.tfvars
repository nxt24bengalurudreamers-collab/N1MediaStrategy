# Non-secret values for demo on Google Cloud. Shares dev's Artifact Registry (create_registry = false),
# so the same tag runs in both. demo refuses stub auth and the mock LLM (checks in variables.tf).
# Set llm_provider to the approved provider once Q-007 is answered. Until then the plan fails on purpose.

project           = "media-engine"
env               = "demo"
project_id        = "REPLACE_WITH_PROJECT_ID"
region            = "REPLACE_WITH_REGION"
github_repository = "nxt24bengalurudreamers-collab/N1MediaStrategy"

domain_name = "REPLACE_WITH_DEMO_HOST"

create_registry        = false
min_instances          = 1
max_instances          = 4
public_lb_access       = true
db_deletion_protection = true

auth_mode       = "oidc"
oidc_issuer_url = "REPLACE_WITH_ISSUER_URL"
oidc_audience   = "REPLACE_WITH_CLIENT_ID"
llm_provider    = "mock"
