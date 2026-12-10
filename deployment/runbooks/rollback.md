# Roll back a deploy

Use when a deploy to dev or demo is bad (failed smoke test, errors in logs, a bad result for a user). Migrations are never rolled back; the older image runs on the newer additive schema (`doc/deployment/11_...` section 6).

## Find the previous good tag

- Open the last successful `deploy-dev` or `deploy-demo` run in GitHub Actions and read its job summary (`deployed tag ...`).
- The tag is the first 12 characters of the commit SHA.

## Roll back demo

1. GitHub Actions, workflow `deploy-demo`, Run workflow.
2. `image_tag` = the previous tag. `mode` = `rollback`.
3. The run checks that the tag exists in the registry (G9). A reviewer approves the `demo` environment (G8).
4. The run deploys and runs the smoke test (G7).

## Roll back dev

1. GitHub Actions, workflow `deploy-dev`, Run workflow.
2. `image_tag` = the previous tag. `run_migrations` = `false`.
3. The run deploys and runs the smoke test.

## If the deploy itself fails

- AWS: the ECS circuit breaker rolls back by itself. Check the service events in the ECS console and the job summary.
- Google Cloud: traffic stays on the previous revision. Check the revision status in the Cloud Run console.

## After the rollback

- Record the cause in `doc/incidentAnalysis/YYYY-MM-DD_<slug>.md` (one event, one file).
- Do not delete the bad image. It stays in the registry for the record.
