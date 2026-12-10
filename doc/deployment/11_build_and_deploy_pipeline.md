# 11 — Build and Deploy Pipeline

Status: **Accepted for the deployment area** (product owner approval, 2026-12-10, decisions D-024 to D-027). This approval covers deployment only. Product code still waits for the product owner's "start" and Gate A on the product contract (I-02). Flow: `doc/flowDetails/build_deploy_flow.drawio` (diagram) and `doc/flowDetails/build_deploy_flow.md` (step table).

Code: `deployment/` (D-026). Infrastructure: `deployment/infra/aws/` and `deployment/infra/gcp/`. Pipeline scripts: `deployment/pipelines/`. Workflows: `.github/workflows/`. Written, but not yet run in a cloud account. Nothing has been pushed to GitHub.

## 1. Scope

| In V1 | Not in V1 |
|---|---|
| Tests and pack checks on every pull request and on every push to `main` | Production (`prod`, `10_...` section 3) |
| Build and push of four images, tagged with the 12-character commit SHA | Write-back to ad platforms (D-004) |
| Scan gate on push | Blue/green or canary releases |
| Three schema migrations before deploy | Multi-region or disaster recovery |
| Deploy to `dev` on every push to `main` | Automatic promotion from `dev` to `demo` |
| Manual promotion of a tag live in `dev` to `demo`, behind a reviewer | Self-hosted runners (Q-047) |
| Rollback to an earlier tag | Kubernetes |
| Terraform plan on pull request; manual plan and apply per environment | Applying infrastructure on push |

## 2. Principles

1. **Build once, promote the same image.** `dev` and `demo` run identical images. Only variables and sizes differ (`10_...` section 1).
2. **Immutable tags.** Tag = first 12 characters of the commit SHA. Registry tags are immutable. No `latest`.
3. **Cloud chosen per environment (D-025).** The GitHub Environment variable `CLOUD_PROVIDER` is `aws` or `gcp`. Both clouds implement the same contract: same images, same migration command, same health paths, same smoke test.
4. **No stored cloud keys.** GitHub Actions gets short-lived credentials through OpenID Connect: an AWS IAM role, or Google Workload Identity Federation. No access key or service-account key is created.
5. **Infrastructure is never applied by a push.** Terraform plan runs on pull request (format and validate only) and on manual request (plan). Apply uses the saved plan from the plan job, after a reviewer approves.
6. **Config by environment variables (I-09).** GitHub Environment variables hold non-secret values. Secret values stay in AWS Secrets Manager or Google Secret Manager and are read by the runtime identity.
7. **Thin workflows.** Logic lives in `deployment/pipelines/*.sh`. Workflows call those scripts with `bash`.
8. **Fail closed.** Any failed gate stops the run. A container without tests, a missing Dockerfile, a missing harness, or a missing smoke step makes the pipeline fail. It never passes silently.

## 3. Workflows (as written)

| File | Trigger | Gates | Environment | Notes |
|---|---|---|---|---|
| `ci.yml` | `pull_request` | G1 | none | Tests and pack checks. No cloud access, no push |
| `deploy-dev.yml` | `push` to `main`; manual `workflow_dispatch` with `image_tag` and `run_migrations` | G1 to G7 (push); G5 to G7 (manual) | `dev` (no reviewer) | Manual run redeploys or rolls back a given tag |
| `deploy-demo.yml` | `workflow_dispatch` with `image_tag` and `mode` (`promote` or `rollback`) | G9, then G8 (reviewer), G5 to G7 | `dev` for the check, `demo` for the deploy | Promote runs migrations. Rollback does not |
| `infra.yml` | `pull_request` touching `deployment/infra/**` (validate both clouds); `workflow_dispatch` with `env` and `action` (`plan` or `apply`) | G10 | `dev` or `demo` | Apply runs the saved plan. Reviewer approves plan and apply |

## 4. Deploy steps (`deploy-dev.yml`; demo uses the same steps)

| Step | Script | Action | Cloud calls | Pass condition | Timeout |
|---|---|---|---|---|---|
| D1 Test | `test.sh` | Tests for each API container, frontend tests, pack checks | none | All green; `tests/` present; harness present | 30 min job |
| D2 Build | `build_push.sh` | `docker build -f <svc>_svc/Dockerfile` with the repository root as context, tag with SHA (D-050, doc 13) | none | Build exit 0 | 90 min job |
| D3 Push | `build_push.sh` | `docker push` to the registry | ECR `PutImage` (AWS) or Artifact Registry (GCP) | Push exit 0 | in job |
| D4 Scan gate | `build_push.sh` | AWS: wait for ECR scan, read counts. GCP: wait `SCAN_WAIT_SECONDS` (default 300), read vulnerability list | ECR scan API; `gcloud artifacts docker images list-vulnerabilities` | No finding at or above `SCAN_FAIL_SEVERITY` | 10 min (AWS wait) |
| D5 Migrate | `deploy.sh` | One run per schema: `platform`, `strategy`, `optimization`. Each uses its own service image with command `migrate` | AWS: register task revision, `RunTask`, wait stopped, check exit code. GCP: `jobs update`, `jobs execute --wait`, check `succeededCount` | Each run exit 0 | 10 min per run; no retry |
| D6 Deploy | `deploy.sh` | Point all four services at the tag | AWS: register revision, `UpdateService`, `services-stable` wait (10 min). GCP: `services update --image` | Services ready | see G6 |
| D7 Smoke | `smoke.sh` | Health of three APIs and frontend; UC-1 run and four-layer check; UC-2 (blocked, see section 11) | HTTPS to `SERVICE_URL` | All pass | 10 min poll |
| D8 Record | all | Job summary lines (`GITHUB_STEP_SUMMARY`) | none | always | — |

Migrations run before services are updated. A failed migration stops the run, so live services keep the old image and the old schema. Migrations are forward-only and additive in V1 (`10_...` section 5).

## 5. Demo promotion (`deploy-demo.yml`)

1. A team member starts the workflow with `image_tag` and `mode=promote`.
2. Job `check` runs in the `dev` environment. It refuses unless the tag exists in the registry for all four containers and is the tag running in `dev` on all four services (G9).
3. Job `deploy` waits for a reviewer on the `demo` environment (G8). The approval is recorded in GitHub deployment history (assumption A1).
4. After approval: migrations, deploy and smoke test against `demo` (two tasks per service in demo, `10_...` section 3).

Rollback: `mode=rollback` skips the live-tag rule and skips migrations. The tag must still exist in the registry.

## 6. Rollback

- Demo: `deploy-demo.yml`, `mode=rollback`, `image_tag` = previous tag.
- Dev: `deploy-dev.yml` by manual run, `image_tag` = previous tag, `run_migrations=false`.
- Migrations are never rolled back. Schema changes are additive, so an older image runs on a newer schema.
- AWS: the ECS deployment circuit breaker rolls a failed deploy back to the last steady revision (G6). GCP: Cloud Run keeps traffic on the previous revision until the new one is ready.
- A failed smoke test (G7) does not roll back by itself. The team runs the rollback above (`deployment/runbooks/rollback.md`).

## 7. Terraform

| Item | Design |
|---|---|
| Roots | `deployment/infra/aws/` and `deployment/infra/gcp/`. One root per cloud, no modules in V1 (D-027) |
| Per environment | `envs/<env>.tfvars` (non-secret values) and `envs/<env>.backend.hcl` (state location). Environments are `dev` and `demo` |
| Versions | Terraform 1.10 or later (S3 native locking). Providers pinned in `versions.tf` |
| State | AWS: S3 bucket, versioned, encrypted, key `<env>/terraform.tfstate`, `use_lockfile = true`. GCP: GCS bucket, prefix `<env>`, locking automatic. The state bucket is created once by hand (`deployment/runbooks/first-apply.md`, Q-045) |
| Database password | Generated by Terraform (`random_password`) and written only into the `database-url` secret (D-027). The password is in the encrypted, access-restricted state. This replaces the RDS-managed password in the earlier draft |
| Secret containers | Terraform creates `database-url` (value set by Terraform), `llm-api-key` and `oidc-client-secret` (values set by the team, `deployment/runbooks/rotate-secret.md`) |
| Image ownership | Terraform sets a placeholder image and ignores later image changes. The pipeline owns the image |
| Shared resources | Dev creates the image registry (`create_ecr` / `create_registry`). Demo reads it. Both environments in one account or project share images (assumption A3) |
| Identities | AWS: `<project>-<env>-github-deployer` and `<project>-<env>-github-terraform` roles, trust limited to the GitHub Environment. GCP: `<project>-<env>-deployer` and `<project>-<env>-terraform` service accounts, bound to the Workload Identity pool of the environment |
| Terraform identity | Broad (`AdministratorAccess` on AWS, `roles/owner` on GCP) in V1. To narrow with the security team (Q-050) |
| Console changes | Not allowed. Record every change in Terraform |

## 8. GitHub configuration

GitHub Environments: `dev` and `demo`. `demo` has required reviewers. `main` branch protection requires `ci.yml` to pass.

| Name | Kind | Used by | Value source |
|---|---|---|---|
| `CLOUD_PROVIDER` | Variable (`aws` or `gcp`) | all jobs | Q-049 |
| `IMAGE_REGISTRY` | Variable | build, deploy | `image_registry` output |
| `SCAN_FAIL_SEVERITY` | Variable, default `CRITICAL` | build | Q-048 |
| `AWS_REGION` | Variable | AWS jobs | Q-009 |
| `AWS_DEPLOYER_ROLE_ARN`, `AWS_TERRAFORM_ROLE_ARN` | Variable (ARN is not a secret) | login | `deployer_role_arn`, `terraform_role_arn` outputs |
| `GCP_PROJECT_ID`, `GCP_REGION` | Variable | GCP jobs | `gcp_project_id`, `gcp_region` outputs |
| `GCP_WORKLOAD_IDENTITY_PROVIDER` | Variable | login | `workload_identity_provider` output |
| `GCP_DEPLOYER_SA`, `GCP_TERRAFORM_SA` | Variable | login | `deployer_service_account`, `terraform_service_account` outputs |
| `SERVICE_URL` | Variable | smoke | `service_url` output |
| `SMOKE_PROJECT_ID`, `SMOKE_DATASET_VERSION_ID` | Variable | smoke | Seeded dev records (Q-045 team task) |

GitHub secrets: none. The LLM key and the OIDC client secret live in the cloud secret store only.

Workflow permissions: `contents: read` by default. `id-token: write` only in jobs that log in to a cloud.

## 9. Persistence and ownership

| Store | Written by | Read by | Notes |
|---|---|---|---|
| Image registry (AWS ECR repos `media-engine/<svc>`; GCP Artifact Registry repo `media-engine`) | D3 push | ECS, Cloud Run | Immutable tags (ECR); scan on push |
| ECS task definitions and services (AWS) / Cloud Run services and jobs (GCP) | Terraform (initial); D5 and D6 (revisions) | the cloud runtime | Revisions kept for rollback |
| RDS or Cloud SQL, schemas `platform`, `strategy`, `optimization` | D5 migration run (each schema by its own service image) | all services | Forward-only |
| Terraform state (S3 or GCS) | `infra.yml` | `infra.yml` | Versioned, encrypted, access-restricted |
| Secret stores | Terraform (`database-url`); team (LLM key, OIDC secret) | runtime identities | Values never in git or GitHub |
| Logs | runtime (CloudWatch or Cloud Logging) | team | JSON lines (`10_...` section 7) |
| GitHub job summaries and deployment history | workflows | team | V1 deployment and approval record (A1) |

The pipeline writes no application rows. CI logs carry no client data, only the aggregated pack and run ids (`12_compliance_privacy_security.md`).

## 10. Asynchronous boundaries

| Boundary | Behaviour |
|---|---|
| Registry network calls (D3) | Docker retries are the tool's default. No extra retry in the scripts |
| Scan wait (D4) | AWS: `ecr wait image-scan-complete` (default limit). GCP: fixed `SCAN_WAIT_SECONDS` |
| Migration run (D5) | No retry. Team fixes the cause and re-runs the workflow |
| Service rollout (D6) | AWS: `services-stable` waiter (10 min); circuit breaker rolls back. GCP: `services update` waits for readiness |
| Smoke run (D7) | Health: retries 6 times, 10 s apart. UC-1 run: poll every 10 s, up to 10 min |
| Demo approval (G8) | Waits for a reviewer. Rejection ends the run with nothing deployed |
| Plan to apply (infra) | The saved plan artifact is kept 1 day. Apply stops if the plan is stale (Terraform refuses) |
| Cancel | A maintainer can cancel. Concurrency groups (`deploy-dev`, `deploy-demo`) never overlap two deploys to one environment |

## 11. Gates and error exits

| Gate | Pass | Exit on failure | Live afterwards |
|---|---|---|---|
| G1 Tests (D1) | Tests, pack checks and `tests/` folders present | Stop; nothing pushed | Unchanged |
| G2 Build (D2) | Four images built | Stop; nothing pushed | Unchanged |
| G3 Push (D3) | Four images in registry | Stop | Unchanged |
| G4 Scan (D4) | No finding at or above `SCAN_FAIL_SEVERITY` | Stop; images stay in the registry, not deployed | Unchanged |
| G5 Migrations (D5) | Each schema run exits 0 | Stop before deploy | Old image, old schema |
| G6 Services ready (D6) | Steady state (AWS, 10 min) or ready revision (GCP) | Rollback (circuit breaker on AWS; previous revision kept on GCP); job fails | Previous revision |
| G7 Smoke (D7) | Health on four endpoints; UC-1 completes with four layers; UC-2 (blocked) | Fail; team runs rollback | New image; rollback is manual |
| G8 Demo approval | Reviewer approves on `demo` | Run ends, nothing deployed | Unchanged |
| G9 Tag check (demo) | Tag in registry; promote: tag live in `dev` on all four services | Refuse | Unchanged |
| G10 Terraform | `fmt`, `validate`; for runs: `plan` succeeds, then apply after reviewer | Stop | Unchanged |

Failure report: job summary and failed workflow status. There is no application API for pipeline errors in V1.

## 12. Environment sizes (values only)

| Env | Tasks or instances | Database | Notes |
|---|---|---|---|
| `dev` | AWS 1 task per service; GCP scale to zero (`min_instances = 0`) | smallest class | Scale-to-zero script for AWS is still to be written (`10_...` section 9) |
| `demo` | AWS 2 tasks per service; GCP `min_instances = 1` | smallest class, deletion protected | Same modules, different `tfvars` |

Sizes are variables, not hard-coded values.

## 13. Gaps and assumptions

| ID | Gap or assumption | Effect | Owner |
|---|---|---|---|
| G-API-1 | `doc/api/09_api_contract.md` has no endpoint that starts an optimization run. UC-2 smoke cannot run. `smoke.sh` stops on purpose | Dev and demo deploys fail at G7 until the contract is extended | Product owner, then API contract (Gate A) |
| G-RUN-1 | Terminal run status values are not in doc 09 (only `queued` is shown). Script accepts `completed` or `succeeded`, fails on `failed` or `error` | Confirm when the first run is observed | Product owner |
| G-HEALTH-1 | Health path is `GET /api/<svc>/v1/health` (doc 09 section 1). Services must answer under their path prefix because ALB and the URL map forward paths unchanged | Container code must serve `/api/<svc>/v1/...` | Engineering |
| G-STORE-1 | The object store adapter must work with S3 (AWS) and with Cloud Storage (GCP). `OBJECT_STORE_ENDPOINT` differs per cloud. The GCP path uses the native SDK, not HMAC keys | Product code item in Phase 2 | Engineering |
| A1 | Deployment approvals are recorded in GitHub deployment history, not in the application `approvals` table (`13_hitl_pushback_approval.md`) | Audit: needs confirmation | Product owner (Q-046) |
| A2 | Gcloud and AWS CLI calls in the scripts are written from documentation and have not been run against a live account. Marked VERIFY in the scripts | First dev run may expose field-name fixes | Engineering |
| A3 | Dev and demo share one registry (one AWS account and region, or one GCP project and region) | Promotion needs the same registry | IT (Q-045) |
| A4 | The LLM key is read at run time by name (`LLM_API_KEY_REF`). The product reads it from the secret store | Product code item | Engineering |
| A5 | Public access on Cloud Run is `allUsers` invoker behind an ingress that accepts only the load balancer. App-level auth (stub in dev, OIDC in demo) is the control (D-016) | Demo must use OIDC before real users | Security (Q-050) |

## 14. Open items

| Item | Owner | Blocks |
|---|---|---|
| Q-009 Region, Q-010 allowed services | IT or cloud platform team | Real plan and apply |
| Q-045 Account or project, state bucket, OIDC or WIF setup, who runs the first apply | IT or cloud platform team | First apply |
| Q-046 Demo approvers; GitHub approvals as the record (A1) | Product owner | Demo workflow |
| Q-047 GitHub-hosted runners or company runners | IT or engineering lead | Runner choice |
| Q-048 `SCAN_FAIL_SEVERITY` and base images | Security and AI governance | Scan gate |
| Q-049 Cloud per environment (AWS or GCP for dev; same or different for demo) | Product owner | Which Terraform root runs first |
| Q-050 Narrow the Terraform identity and the deployer roles | Security | Production-grade access |
| Q-051 Domain names, certificate and DNS owner | IT | HTTPS and smoke URL |
| C-03 Folder name `deployement/` (contract) vs `deployment/` (on disk, used now) | Product owner | Only a rename of one folder |
| Q-011 CI/CD tool | Confirmed by the git remote: the repository is on GitHub, so GitHub Actions is used | Closed by remote |

## 15. Next steps

1. Product owner reviews the files under `deployment/` and this document.
2. Team creates the state bucket and the cloud identities by hand (`deployment/runbooks/first-apply.md`), then runs `infra.yml` plan for `dev`.
3. Product code: Dockerfiles, `tests/` folders, `migrate` command, pack checks harness, and the API gap G-API-1 closed in doc 09. Until then the pipeline fails closed by design.
4. First dev deploy from `main`. Check the job summary; fix the VERIFY items in the scripts.
