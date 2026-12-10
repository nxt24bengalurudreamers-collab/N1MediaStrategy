# doc/deployment — deployment design

The design for running the containers in the cloud. The runnable files are in the `deployment/` folder at the repo root.

Status: **Living folder.** Created 2026-12-10 with the design set; filled as the design is approved.

## What goes here

- `10_cloud_deployment_plan.md` (layout, environments, release flow, security baseline, risks)
- Later: cost estimates, architecture decision notes for the cloud

## What does not go here

- Terraform, scripts or pipeline files (those go in `deployment/`)
- Secrets

## Related

- `deployment/README.md`
- `doc/architecture/04_system_architecture.md`
