# Non-secret values for dev on Google Cloud. No secret goes in this file (I-09).
# Replace each REPLACE_ value before the first plan. Open items: Q-009 region, Q-045 project.

project           = "media-engine"
env               = "dev"
project_id        = "REPLACE_WITH_PROJECT_ID"
region            = "REPLACE_WITH_REGION"
github_repository = "nxt24bengalurudreamers-collab/N1MediaStrategy"

domain_name = "REPLACE_WITH_DEV_HOST"

create_registry        = true
min_instances          = 0
max_instances          = 2
public_lb_access       = true
db_deletion_protection = false

auth_mode    = "stub"
llm_provider = "mock"
