# infra modules

Reusable Terraform modules: `vpc`, `alb`, `ecs_service`, `rds`, `s3`, `ecr`, `secrets`, `logs`.

Status: **Planned** (created in Phase 1 as a placeholder; contents arrive in Phase 2 after Gate A).

## What goes here

- One folder per module with inputs, outputs and a short README

## What does not go here

- Environment-specific values (those go in `envs/`)

## Related

- `doc/deployment/10_cloud_deployment_plan.md` section 2
