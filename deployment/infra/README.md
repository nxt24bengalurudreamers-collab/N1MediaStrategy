# infra (cloud as code)

Terraform for the cloud layout in `doc/deployment/10_cloud_deployment_plan.md`: network, load balancer, containers, database, storage, secrets, logs.

Status: **Planned** (created in Phase 1 as a placeholder; contents arrive in Phase 2 after Gate A).

## What goes here

- `modules/` (reusable pieces) and `envs/` (one folder per environment)

## What does not go here

- Hand-made console changes (record them in code instead)
- State files (keep them in the remote backend)

## Related

- `doc/deployment/10_cloud_deployment_plan.md` sections 2 and 4
