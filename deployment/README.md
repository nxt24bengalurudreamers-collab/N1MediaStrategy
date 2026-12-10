# Deployment (`deployment/`)

Status: **Accepted design, written, not yet run in a cloud account.** Design: `doc/deployment/10_cloud_deployment_plan.md` and `doc/deployment/11_build_and_deploy_pipeline.md`. Decisions D-010, D-024 to D-027.

Folder name: `deployment/` (D-026). The contract name `deployement/` is retired.

## What is here

| Path | Purpose |
|---|---|
| `infra/aws/` | Terraform for AWS: ECS Fargate, ALB, RDS PostgreSQL, S3, Secrets Manager, ECR, GitHub OIDC roles |
| `infra/gcp/` | Terraform for Google Cloud: Cloud Run, HTTPS load balancer, Cloud SQL, Cloud Storage, Secret Manager, Artifact Registry, Workload Identity Federation |
| `pipelines/` | Shell scripts called by the workflows: `test.sh`, `build_push.sh`, `deploy.sh`, `check_tag.sh`, `smoke.sh`, `lib.sh` |
| `scripts/smoke/` | Request template for the UC-1 smoke run |
| `runbooks/` | Step lists: `first-apply.md`, `rollback.md`, `rotate-secret.md` |
| `env/`, `docker-compose.local.yml` | Local run (Phase 2, not written yet) |

Workflows are in `.github/workflows/`: `ci.yml`, `deploy-dev.yml`, `deploy-demo.yml`, `infra.yml`.

## Rules

1. Secret values never go in git, in these files, or in GitHub. They live in AWS Secrets Manager or Google Secret Manager. Terraform writes only the `database-url` secret value.
2. The same image tag is promoted from dev to demo. Only variables change.
3. The cloud is chosen per GitHub Environment with `CLOUD_PROVIDER` (`aws` or `gcp`).
4. Every change to deployment behaviour is written in `doc/deployment/11_...` first.
5. `*.tfvars` files hold non-secret values only. Fill the `REPLACE_` values before the first plan.

## Before the first run

The pipeline fails closed until the product code exists (Dockerfile per container, `tests/` folder, `migrate` command, pack checks harness, and the UC-2 contract gap G-API-1 closed). See `doc/deployment/11_...` section 13.

Start with `runbooks/first-apply.md`.

## Run locally

Not written yet (Phase 2). The local stack will use `docker-compose.local.yml` in this folder.
