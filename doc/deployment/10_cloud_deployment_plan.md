# 10 — Cloud Deployment Plan

Status: **Accepted for the deployment area** (2026-12-10, I-37). Written for a team that is not cloud-expert (I-11). The cloud is **AWS or Google Cloud, chosen per environment** (D-025; CSV Q-049). The folder for all deployment assets is `deployment/` (D-026). Pipeline design: `11_build_and_deploy_pipeline.md`. Account, region and services: CSV Q-009, Q-010, Q-045.

## 1. What we deploy

| Unit | Runtime | Image source | Public? |
|---|---|---|---|
| `frontend_svc` | Static files behind the load balancer (served by a small container, nginx) | `frontend_svc/Dockerfile` | Yes, through ALB |
| `platform_svc` | Container | `platform_svc/Dockerfile` | Via ALB path `/api/platform/*` |
| `strategy_svc` | Container | `strategy_svc/Dockerfile` | Via ALB path `/api/strategy/*` |
| `optimization_svc` | Container | `optimization_svc/Dockerfile` | Via ALB path `/api/optimization/*` |
| Database | PostgreSQL 16 managed | — | No (private subnet) |
| Object storage | S3 bucket `media-engine-uploads-<env>` | — | No (private, presigned access only) |

Each container is built once, tagged with the git commit, and promoted from `dev` to `demo` unchanged. Only environment variables change between environments.

## 2. Target AWS layout (proposed)

```
Region: <to confirm>      VPC (2 AZ): public subnets (ALB), private subnets (ECS tasks, RDS)

Internet → ALB (HTTPS, ACM certificate)
   listener rules: /api/platform/* → TG platform
                   /api/strategy/* → TG strategy
                   /api/optimization/* → TG optimization
                   default → TG frontend
ECS cluster (Fargate) → 4 services (1 task each in dev; 2 in demo)
   each task: image from ECR, env from SSM Parameter Store / Secrets Manager
RDS PostgreSQL (single instance in dev; Multi-AZ in prod) → database media_engine_v1, schemas platform/strategy/optimization
S3 bucket (versioning on, encryption on, block public access on)
Secrets Manager: DB credentials, LLM key, OIDC client secret
CloudWatch Logs (one log group per service), metrics and alarms
ECR (one repository per service)
IAM roles: task execution role, task role (S3 and secrets only for its service)
```

Service-to-service calls go through internal service discovery names (for example `platform.media-engine.local`) or the ALB. Decide one in the AI and platform brainstorm (see `04_system_architecture.md` section 8). Default: ALB path calls for simplicity.

## 3. Environments

| Env | Purpose | Data | LLM | Auth | Infra |
|---|---|---|---|---|---|
| `local` | Developer machine | Pack files | `mock` or approved dev key | `stub` | Docker Compose in `deployement/` (Postgres, MinIO, four services, frontend) |
| `dev` | Team integration in cloud | Pack files only | Approved dev key | `stub` or dev OIDC | Single-AZ, small sizes |
| `demo` | Validation with users and SMEs | Pack files; no client data | Approved key | OIDC if available | Same as dev with two tasks per service |
| `prod` | Not in scope for V1 | — | — | OIDC | Multi-AZ, backups, WAF (to design in V2) |

Start-up refuses `stub` auth and `mock` LLM in `prod` (see `06_config_env_vars.md`).

## 4. Repository layout for deployment

```
deployment/                     (D-026; the contract name deployement/ is retired)
  README.md                     how to run local, dev, demo (steps for non-experts)
  docker-compose.local.yml      local stack: postgres, minio, 4 services, frontend (Phase 2)
  env/                          variable names only (no secrets), Phase 2
  infra/
    aws/                        Terraform root for AWS: one root, envs/<env>.tfvars and .backend.hcl (D-027)
    gcp/                        Terraform root for Google Cloud, same layout
  pipelines/                    build, test, push, migrate, deploy, smoke scripts (called by the workflows)
  scripts/                      helper scripts (smoke payload; pack checks and seed in Phase 2)
  runbooks/                     first apply, deploy and roll back, rotate secret

Workflows live in `.github/workflows/` (ci, deploy-dev, deploy-demo, infra). See `11_...` section 3.
```

Choice of Infrastructure as Code: **Terraform** (one language, large community, readable). Alternative: AWS CDK in Python. Decision D-010 in `decision_log.md`.

## 5. Build and release flow (simple)

1. Developer pushes to the main branch.
2. Pipeline runs unit and API tests, then the pack checks against the answer keys (Phase 2 harness).
3. Pipeline builds four images, tags them with the commit, and pushes to ECR.
4. Pipeline runs database migrations (one job per schema) against `dev`.
5. Pipeline updates ECS services in `dev` and runs a smoke test (`/health` on each service, and one UC-1 and one UC-2 run on the pack).
6. A manual approval gate promotes the same tags to `demo`.
7. Rollback: re-deploy the previous image tag; migrations are forward-only, so schema changes are additive in V1.

CI/CD tool to confirm: GitHub Actions (if the repo lives on GitHub) or the company standard (CSV Q-011). Detailed design of this flow, with gates, rollback and Terraform state: `11_build_and_deploy_pipeline.md` (decision D-024, proposal for Gate A).

## 6. Secrets and configuration

- No secret values in git, images, or the frontend bundle.
- Secrets: DB credentials, LLM key, OIDC client secret, object storage keys if not using task roles.
- Non-secret config: SSM Parameter Store, per environment (`/media-engine/<env>/<service>/<NAME>`).
- Env var names are fixed in `06_config_env_vars.md`. Adding one requires a doc change first.
- Rotation: documented in `runbooks/rotate-secret.md`; the services read secrets at start-up, so rotation means a redeploy in V1.

## 7. Observability in the cloud

- Logs: JSON lines to CloudWatch with `service`, `request_id`, `trace_id`, `run_id`, `level`.
- Metrics: request count and latency per route; run duration; LLM latency, tokens and cost per run; guardrail violations per day; approval backlog; pushback rate.
- Alarms (V1, three only): 5xx rate above 2% for 5 minutes; no successful run in 24 hours in demo; database CPU above 80% for 10 minutes.
- Tracing: OpenTelemetry export when `OTEL_EXPORTER_OTLP_ENDPOINT` is set. Off by default in V1.

## 8. Security baseline for the cloud

- ALB with HTTPS only; HTTP redirected.
- Private subnets for tasks and RDS; security groups allow only ALB → tasks, tasks → RDS.
- S3 bucket private, encrypted (KMS or SSE-S3 per company standard), versioned.
- Least-privilege IAM per service.
- Container images scanned on push (ECR scan on push).
- Audit trail: CloudTrail on, logs retained per company policy (CSV Q-022).

## 9. Cost control (V1)

- Dev and demo use the smallest Fargate and RDS sizes, with scale-to-zero at night for dev (a scheduled stop or a manual script in `scripts/`).
- LLM cost cap per run (`RUN_COST_CAP_USD`) and a daily cap at the provider.
- Budget alert in AWS Budgets at a threshold agreed with the product owner (CSV Q-029).

## 10. Step-by-step for the team (first time)

1. Install Docker Desktop and Git.
2. Copy `deployement/env/*.env.example` to `*.env` (kept local, not committed) and fill in local values.
3. Run the local stack from `deployement/README.md` (one command).
4. Open the frontend at `http://localhost:8080`.
5. For cloud: an AWS account admin creates the dev account access; the team runs `infra/envs/dev` plan and apply with the admin present.
6. Push the first images; run the smoke test script.

## 11. Things we explicitly do not do in V1

- Multi-region or disaster recovery.
- Custom networking beyond one VPC.
- Kubernetes (ECS is simpler for this team).
- Writing to ad platforms or any external system from the cloud environment.
- Storing client data outside approved regions.

## 12. Risks and mitigations

| Risk | Mitigation |
|---|---|
| Team cannot get cloud access in time | Local compose run is the fallback for the demo |
| LLM provider not approved for the data | `mock` mode plus pack data only; decision recorded in CSV Q-007 |
| Container start-up fails on missing env | Start-up validation lists missing variables (`06_...`) |
| Database schema drift between services | One migration folder per schema; migrations run in the pipeline before deploy |
| Cost overrun | Scale-to-zero for dev, run cap, budget alert |
