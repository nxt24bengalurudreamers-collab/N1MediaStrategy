# Remote state for dev. The bucket is created once by hand (runbooks/first-apply.md, Q-045).
bucket       = "REPLACE_WITH_STATE_BUCKET"
key          = "dev/terraform.tfstate"
region       = "REPLACE_WITH_REGION"
encrypt      = true
use_lockfile = true
