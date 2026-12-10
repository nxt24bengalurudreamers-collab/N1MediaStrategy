# pipelines

Build, test, push and deploy steps called by `.github/workflows/`: build four images, run tests and pack checks, push to ECR, run migrations, update ECS, smoke test.

Status: **Planned** (created in Phase 1 as a placeholder; contents arrive in Phase 2 after Gate A).

## What goes here

- Pipeline definition files and the smoke-test script it calls

## What does not go here

- Secrets
- Manual steps that are not written down

## Related

- `doc/deployment/10_cloud_deployment_plan.md` section 5
- `.github/workflows/README.md`
