# pipelines

Shell scripts that do the work of the GitHub Actions workflows. Each workflow calls one script with `bash`, so the scripts do not depend on file permissions in git. They run on Linux runners only.

Status: **Written, not yet run.** Commands for AWS and Google Cloud are written from their CLI documentation. Lines marked `VERIFY ON FIRST RUN` in the scripts need checking on the first run.

| Script | Gate | Called by | What it does |
|---|---|---|---|
| `lib.sh` | — | all scripts | Logging, required variables, names shared with Terraform, scan gate |
| `test.sh` | G1 | `ci.yml`, `deploy-dev.yml` | Tests for the four containers; pack checks against the answer keys |
| `build_push.sh` | G2 to G4 | `deploy-dev.yml` | Build, push and scan the four images with the commit SHA as tag |
| `deploy.sh` | G5, G6 | `deploy-dev.yml`, `deploy-demo.yml` | Optional migrations (three schemas), then point the four services at the tag |
| `check_tag.sh` | G9 | `deploy-demo.yml` | Tag exists; for promote, tag is live in dev |
| `smoke.sh` | G7 | `deploy-dev.yml`, `deploy-demo.yml` | Health checks, UC-1 run and four-layer check; UC-2 stops on purpose (gap G-API-1) |

## Names (must match Terraform)

| Thing | Name |
|---|---|
| Cluster (AWS) and name prefix (both clouds) | `<PROJECT_NAME>-<ENVIRONMENT>`, for example `media-engine-dev` |
| Service (ECS service or Cloud Run service) | `<prefix>-<svc>` |
| Migration task family (AWS) or job (GCP) | `<prefix>-migrate-<svc>` |
| Image | `$IMAGE_REGISTRY/<svc>:<12-char tag>` |

## Environment variables

Set by the workflows from GitHub Environment variables (see `doc/deployment/11_...` section 8). No value is written in the scripts.
