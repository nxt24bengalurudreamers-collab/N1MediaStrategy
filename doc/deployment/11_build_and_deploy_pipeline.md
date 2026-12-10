# 11 — Build and Deploy Pipeline

Status: **Proposal for Gate A.** No Terraform or workflow file is written until the product owner approves this document, `10_cloud_deployment_plan.md` and decision D-024 (I-02, I-26). Flow: `doc/flowDetails/build_deploy_flow.drawio` (diagram) and `doc/flowDetails/build_deploy_flow.md` (step table).

Folder name: the contract uses `deployement/` (C-03 open). On disk the folder currently exists as `deployment/`. Paths below use the contract name until the product owner decides.

## 1. Scope

| In V1 | Not in V1 |
|---|---|
| Tests and image build on every change | Production (`prod`, see `10_...` section 3) |
| Push of four images to ECR, tagged with the git commit | Write-back to ad platforms (D-004) |
| Database migrations per schema, before deploy | Blue/green or canary releases |
| Deploy to `dev` on every push to `main` | Multi-region or disaster recovery |
| Manual promotion of the same image tag to `demo` | Self-hosted runners (see Q-047) |
| Rollback to a previous image tag | Automatic promotion from `dev` to `demo` |
| Terraform plan on pull request; manual apply for `dev` and `demo` | Applying infrastructure on push |

## 2. Principles

1. **Build once, promote the same image.** `dev` and `demo` run identical images. Only environment variables and sizes differ (`10_...` section 1).
2. **Immutable tags.** Image tag = first 12 characters of the git commit SHA. ECR tags are immutable. No `latest` tag.
3. **No long-lived AWS keys.** GitHub Actions assumes an IAM role through OpenID Connect (`id-token: write`). The role trust is limited to this repository and the GitHub Environment named in the job.
4. **Infrastructure is not applied by a push.** Terraform plan runs on pull request; apply needs a manual run and an environment reviewer.
5. **Config by environment variables (I-09).** GitHub Environment variables hold non-secret values. Real secrets stay in AWS Secrets Manager and are read by the ECS task role, never stored in GitHub.
6. **Workflows are thin.** Logic lives in scripts under `deployement/pipelines/` and `deployement/scripts/`. Files under `.github/workflows/` only call those scripts (`.github/workflows/README.md`).
7. **Fail closed.** Any failed gate stops the run. Nothing is promoted past a failed gate.

## 3. Workflow files

| File | Trigger | Runs | Purpose | Human gate |
|---|---|---|---|---|
| `.github/workflows/ci.yml` | `pull_request` on any branch | GitHub-hosted runner | Lint, unit and API tests, build images (no push) | None |
| `.github/workflows/deploy-dev.yml` | `push` to `main` | GitHub-hosted runner | Tests, build, push to ECR, migrate, deploy to `dev`, smoke test | None (automatic) |
| `.github/workflows/deploy-demo.yml` | `workflow_dispatch` with input `image_tag` | GitHub-hosted runner | Migrate, deploy, smoke test on `demo` using an existing tag | GitHub Environment `demo` reviewer |
| `.github/workflows/infra.yml` | `pull_request` touching `deployement/infra/**` (plan); `workflow_dispatch` with `env` and `action=apply` | GitHub-hosted runner | Terraform fmt, validate, plan; apply on request | Environment reviewer for apply |

`infra.yml` is added to the README list in `.github/workflows/README.md` when this design is approved. Its flow diagram is not drawn yet; it follows section 7 and is drawn after approval.

## 4. Deploy steps (dev, and the same steps for demo)

| Step | Action | Writes or calls | Pass condition | Timeout |
|---|---|---|---|---|
| D1 Test | Run unit and API tests for the four containers, then the pack checks against the answer keys (Phase 2 harness) | Runner only | All suites green | 20 min |
| D2 Build | `docker build` for `platform_svc`, `strategy_svc`, `optimization_svc`, `frontend_svc` using each `Dockerfile`; tag with SHA | Runner only | Build exits 0 | 20 min |
| D3 Push | `docker push` to ECR repository per service; ECR scan on push | ECR (4 repositories) | Push exits 0 | 10 min; 2 retries for network errors only |
| D4 Scan gate | Read scan result; fail if any finding is at or above `ECR_SCAN_FAIL_SEVERITY` | ECR API (read) | No finding at or above threshold | 10 min wait for scan |
| D5 Migrate | Run one ECS one-off task per schema (`platform`, `strategy`, `optimization`) with the new image; command `migrate --schema <name>` | ECS `RunTask`; RDS schema DDL (owner: each service's migration folder) | Each task exits 0 | 10 min per task; no automatic retry |
| D6 Deploy | Register a new task definition revision with the image digest pinned; update each ECS service; circuit breaker with rollback on | ECS `RegisterTaskDefinition`, `UpdateService` | Services reach steady state | 15 min |
| D7 Smoke | `GET /api/<svc>/health` on the four services through the ALB; submit one UC-1 and one UC-2 run on the dataset named by `SMOKE_DATASET_ID`; poll the run status | ALB HTTP; service API (`10_...` and `api/09_api_contract.md`) | Health 200 on all four; both runs complete; each result has the four layers (`05_...`, `14_...`) | 10 min; poll every 10 s |
| D8 Record | Write the job summary: tag, image digests, environment, ALB URL, run ids | GitHub job summary | Always runs | — |

Migrations run before the services are updated. A failed migration stops the run, so live services keep the old image and old schema. Migrations are forward-only and additive in V1 (`10_...` section 5).

## 5. Demo promotion

1. A team member starts `deploy-demo.yml` with `image_tag` (the 12-character SHA).
2. The job waits for a reviewer on GitHub Environment `demo` (approval recorded in GitHub deployment history).
3. The job checks two rules before any change: the tag exists in ECR; the tag is the one currently running in `dev` (read from the `dev` ECS task definition). A tag that is not live in `dev` is refused.
4. Steps D5 to D8 run against `demo` (two tasks per service, `10_...` section 3).

Assumption A1: deployment approvals are recorded in GitHub. They are separate from the application `approvals` table, which governs recommendations to ad platforms (`13_hitl_pushback_approval.md`). Q-046 asks the product owner to confirm this.

## 6. Rollback

- Start `deploy-dev.yml` or `deploy-demo.yml` (manual dispatch for `dev`) with `image_tag` set to the previous tag and input `run_migrations=false`.
- Migrations are not run on rollback. Schema changes are additive, so the older image runs on the newer schema.
- ECS circuit breaker rolls a failed deploy back to the last steady task definition automatically (D6). The workflow then fails so the team sees it.
- A failed smoke test (D7) does not roll back by itself. The team runs the rollback above (`runbooks/rollback.md`, to be written).

## 7. Terraform layout and state

| Item | Design |
|---|---|
| Path | `deployement/infra/modules/` (vpc, alb, ecs_service, rds, s3, ecr, secrets, logs, iam_oidc); `deployement/infra/envs/dev/` and `envs/demo/` (`main.tf`, `variables.tf`, `terraform.tfvars` with non-secret values, `backend.hcl`) |
| Versions | `required_version` and provider versions pinned in `versions.tf` |
| State | S3 bucket per account, versioning on, encryption on, block public access on. Key per environment: `dev/terraform.tfstate`, `demo/terraform.tfstate` |
| Locking | S3 native lock file (`use_lockfile = true`), Terraform 1.10 or later |
| Database password | RDS managed master password in Secrets Manager (`manage_master_user_password = true`), so no password value is written to state or git |
| Secret containers | Terraform creates the Secrets Manager entries. Values for the LLM key and OIDC client secret are set once by the team, outside git, and recorded in `runbooks/rotate-secret.md` |
| Plan | On pull request, `infra.yml` runs `fmt -check`, `validate` and `plan`, and posts the plan summary to the job summary |
| Apply | `workflow_dispatch` with `env` and `action=apply`. Environment reviewer approves before the job runs. The job runs `plan` first and prints it. V1 accepts that the reviewer approves the run, not a saved plan file |
| Outputs | ALB DNS name, ECR repository URLs, cluster and service names are printed in the job summary. The team copies them into GitHub Environment variables (section 8) |
| Console changes | Not allowed. Record every change in Terraform (`infra/README.md`) |

## 8. GitHub configuration

GitHub Environments `dev` and `demo`. `demo` has required reviewers (Q-046). `main` branch protection requires `ci.yml` to pass before merge.

| Name | Kind | Value source | Used by |
|---|---|---|---|
| `AWS_REGION` | Environment variable | Q-009 | All AWS steps |
| `AWS_ROLE_ARN` | Environment variable (ARN is not a secret) | `iam_oidc` module output | OIDC login |
| `ECR_REGISTRY` | Environment variable | ECR output | Build and push |
| `ECS_CLUSTER`, `ECS_SERVICE_<SVC>` (4) | Environment variable | ECS output | Deploy |
| `ALB_URL` | Environment variable | ALB output | Smoke test |
| `ECR_SCAN_FAIL_SEVERITY` | Environment variable, default `CRITICAL` | Team choice (Q-048) | D4 |
| `SMOKE_DATASET_ID` | Environment variable | Pack dataset id (`08_dataset_contract_dv360.md`) | D7 |

GitHub secrets: none in V1. The LLM key and the OIDC client secret live in AWS Secrets Manager only.

Workflow permissions: `contents: read` and `id-token: write` only. Other permissions are not granted.

## 9. Persistence and ownership

| Store | Written by | Read by | Notes |
|---|---|---|---|
| ECR repositories (4) | D3 push | ECS, deploy job | Immutable tags; scan on push |
| ECS task definitions and services | D6 deploy; Terraform (initial) | ECS | Revisions kept for rollback |
| RDS schemas `platform`, `strategy`, `optimization` | D5 migration task (each schema owned by its service) | All services | Forward-only |
| S3 state bucket and lock file | `infra.yml` | `infra.yml` | Versioned |
| CloudWatch log groups | ECS (service logs); Terraform (log group creation) | Team | JSON lines (`10_...` section 7) |
| GitHub job summaries and deployment history | Workflows | Team | Deployment and approval record for V1 |

The pipeline writes no application rows. CI logs carry no client data, only the aggregated pack and the run ids (privacy rule in `12_compliance_privacy_security.md`).

## 10. Asynchronous boundaries

| Boundary | Behaviour |
|---|---|
| Registry network calls (D3) | Up to 2 retries with back-off, for network errors only |
| ECR scan wait (D4) | Poll up to 10 min; no result in time = gate fails |
| Migration task (D5) | No retry. Team fixes and re-runs the workflow |
| ECS deploy (D6) | Wait up to 15 min for steady state; circuit breaker rolls back |
| Smoke run (D7) | Poll every 10 s, stop after 10 min |
| Demo approval | Waits for a reviewer; the reviewer can reject, which ends the run with nothing deployed |
| Cancel | A maintainer can cancel a run. Cancel during D5 can leave a partly applied migration; the runbook then says how to check the schema before a re-run |

## 11. Gates and error exits

| Gate | Pass | Exit on failure | What is live afterwards |
|---|---|---|---|
| G1 Tests (D1) | All suites green | Stop. Job summary lists failing suites | Unchanged |
| G2 Build (D2) | All four images built | Stop | Unchanged |
| G3 Push (D3) | All four images in ECR | Stop | Unchanged |
| G4 Scan (D4) | No finding at or above threshold | Stop. Images stay in ECR but are not deployed | Unchanged |
| G5 Migrations (D5) | Each schema exit 0 | Stop before deploy | Old image, old schema |
| G6 Services stable (D6) | Steady state in 15 min | Circuit breaker rollback. Workflow fails | Previous revision |
| G7 Smoke (D7) | Health 200 on four services; UC-1 and UC-2 complete with four layers | Fail. Team runs rollback (section 6) | New image, rollback is manual |
| G8 Demo approval (section 5) | Reviewer approves | Run ends with nothing deployed | Unchanged |
| G9 Tag live in dev (section 5) | Tag exists and equals dev live tag | Refuse | Unchanged |
| G10 Terraform plan (infra) | `fmt`, `validate` and `plan` succeed | Stop; PR cannot merge if required | Unchanged |

Failure report: GitHub job summary and the failed workflow status. There is no application API for pipeline errors in V1.

## 12. Environment sizes (values only)

| Env | Tasks per service | Database | Notes |
|---|---|---|---|
| `dev` | 1 | Single-AZ, smallest class | Scale-to-zero script in `deployement/scripts/` (`10_...` section 9) |
| `demo` | 2 | Single-AZ, smallest class | Same modules; different `terraform.tfvars` |

Sizes are variables in `terraform.tfvars`, not hard-coded in modules.

## 13. Open items

| Item | Owner | Blocks |
|---|---|---|
| Q-009 AWS account, region and owner | IT or cloud platform team | Terraform apply; region in `AWS_REGION` |
| Q-010 Allowed AWS services and base images | IT or cloud platform team | Module choices |
| Q-011 CI/CD tool and repository host | IT or engineering lead | Whether GitHub Actions is used (assumed in this doc) |
| Q-045 Who creates the OIDC trust role and the state bucket, and which account is used | IT or cloud platform team | First apply |
| Q-046 Demo approvers, and whether GitHub approvals count as the deployment record (A1) | Product owner | Demo workflow |
| Q-047 GitHub-hosted runners allowed, or self-hosted runners in the company network | IT or engineering lead | Runner choice |
| Q-048 `ECR_SCAN_FAIL_SEVERITY` threshold | Security and AI governance | Scan gate |
| C-03 Folder name `deployement/` or `deployment/` | Product owner | All paths |

## 14. Next steps after approval (Phase 2)

1. Product owner accepts this document and D-024 (Gate A).
2. Write `deployement/infra/modules` and `envs/dev`; run `plan` in dev with the cloud team present.
3. Write `deployement/pipelines/` and the four workflow files; run `ci.yml` on a branch.
4. Run `deploy-dev.yml` on `main`; check the smoke test output in the job summary.
5. Add `runbooks/rollback.md` and `runbooks/rotate-secret.md`; update `DOC_INDEX.csv` in the same change.
