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
| 5 | (automatic) | Run migration task per schema | ECS `RunTask` (one-off) | RDS schemas `platform`, `strategy`, `optimization` | G5 Exit 0 | Stop before deploy |
| 6 | (automatic) | Register task definition, update services | ECS `RegisterTaskDefinition`, `UpdateService` | ECS task definitions and services | G6 Steady state | Circuit breaker rollback |
| 7 | (automatic) | Smoke test on four services | `GET /api/<svc>/health`; UC-1 and UC-2 run submit and poll (`09_api_contract.md`) | Test runs in dev schemas | G7 Health and four-layer result | Fail, team rolls back |
| 8 | (automatic) | Record job summary | GitHub job summary | Job summary | None | None |
| 9 | Team member starts `deploy-demo.yml` with `image_tag` | Wait for reviewer | GitHub Environment `demo` | GitHub deployment history | G8 Reviewer approves | Run ends, nothing deployed |
| 10 | (automatic) | Check tag exists and is live in dev | ECR read; ECS read of dev task definition | None | G9 Tag live in dev | Refuse |
| 11 | (automatic) | Steps 5 to 8 against `demo` | As above, two tasks per service | As above, demo | G7 Smoke | Fail, team rolls back |
| 12 | Team member starts `deploy-demo.yml` with `image_tag` set to previous tag and `run_migrations=false` | Rollback | ECS `UpdateService` | ECS services | G6 Steady state | Workflow fails |

## Notes

- Migrations are forward-only and additive in V1. Rollback never runs migrations.
- No secret values appear in any step. The LLM key and OIDC client secret are read by the ECS task role from AWS Secrets Manager.
- Infrastructure (Terraform) runs in a separate flow (`infra.yml`). Its diagram is drawn after Gate A.
