# Build and Deploy Flow

Status: **Proposal for Gate A.** Diagram: `doc/flowDetails/build_deploy_flow.drawio`. Full design, gates, persistence and timeouts: `doc/deployment/11_build_and_deploy_pipeline.md`.

Legend in the diagram: blue = Planned step, orange = External service (GitHub, AWS), yellow diamond = decision gate, red = error exit, green = start or successful end.

## Steps

| # | Trigger or UI action | Workflow step | API or service call | Writes | Gate | Error exit |
|---|---|---|---|---|---|---|
| 1 | Developer pushes to `main` | `deploy-dev.yml` starts | GitHub event | None | None | None |
| 2 | (automatic) | Tests and pack checks | None | None | G1 Tests | Stop, nothing pushed |
| 3 | (automatic) | Build four images, tag with SHA | Docker build | Runner only | G2 Build | Stop, nothing pushed |
| 4 | (automatic) | Push images to ECR, scan on push | ECR `PutImage`, scan read | ECR repositories | G4 Scan threshold | Stop, images not deployed |
| 5 | (automatic) | Run migration per schema | AWS: ECS `RunTask`. GCP: Cloud Run job execute | RDS or Cloud SQL schemas `platform`, `strategy`, `optimization` | G5 Exit 0 | Stop before deploy |
| 6 | (automatic) | Point four services at the tag | AWS: `RegisterTaskDefinition`, `UpdateService`. GCP: `services update --image` | ECS services or Cloud Run services | G6 Ready | Rollback (circuit breaker on AWS; previous revision on GCP) |
| 7 | (automatic) | Smoke test on four services | `GET /api/<svc>/v1/health`; UC-1 submit, run, poll, traces (`09_api_contract.md`). UC-2 blocked (gap G-API-1) | Test runs in dev schemas | G7 Health and four-layer result | Fail, team rolls back |
| 8 | (automatic) | Record job summary | GitHub job summary | Job summary | None | None |
| 9 | Team member starts `deploy-demo.yml` with `image_tag` | Wait for reviewer | GitHub Environment `demo` | GitHub deployment history | G8 Reviewer approves | Run ends, nothing deployed |
| 10 | (automatic) | Check tag exists and is live in dev | ECR read; ECS read of dev task definition | None | G9 Tag live in dev | Refuse |
| 11 | (automatic) | Steps 5 to 8 against `demo` | As above, two tasks per service | As above, demo | G7 Smoke | Fail, team rolls back |
| 12 | Team member starts `deploy-demo.yml` with `image_tag` set to previous tag and `run_migrations=false` | Rollback | ECS `UpdateService` | ECS services | G6 Steady state | Workflow fails |

## Notes

- Migrations are forward-only and additive in V1. Rollback never runs migrations.
- No secret values appear in any step. The LLM key and OIDC client secret are read by the ECS task role from AWS Secrets Manager.
- Infrastructure (Terraform) runs in a separate flow (`infra.yml`). Its diagram is not drawn yet.
- UC-2 smoke is blocked until the API contract has an endpoint that starts an optimization run (gap G-API-1). The deploy stops at G7 until then, by design.
