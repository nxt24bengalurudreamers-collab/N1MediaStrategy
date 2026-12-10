# Deployment (`deployement/`)

Status: **Planned (Phase 2).** This folder will hold everything needed to run and deploy the four containers. The design is in `doc/deployment/10_cloud_deployment_plan.md`. Folder name kept as given (open item C-03 in `doc/00_project_instructions_log.md`).

## Planned contents

| Path | Purpose |
|---|---|
| `docker-compose.local.yml` | One-command local stack: PostgreSQL, MinIO, the four services and the frontend |
| `env/*.env.example` | Variable names and safe example values for each container (no secrets) |
| `infra/` | Terraform: modules and one folder per environment (`envs/dev`, `envs/demo`) |
| `pipelines/` | Build, test, push and deploy definitions |
| `scripts/` | Helpers: create schemas, seed roles and guardrails, run the pack checks |
| `runbooks/` | Step lists: first deploy, roll back, rotate a secret, data subject request |

## Rules

1. Real values live in local `.env` files (ignored by git) or in the cloud secret store. Never commit them.
2. The same container image is promoted from dev to demo. Only environment variables change.
3. Each change to deployment behaviour is documented in `doc/deployment/10_...` first.

## Local run (planned, Phase 2)

Steps will be written here once the compose file exists. The intent is:

1. Install Docker Desktop.
2. Copy `env/*.env.example` to `*.env` and fill local values (mock LLM is fine for the first run).
3. Run the compose command from this folder.
4. Open the frontend in the browser.
