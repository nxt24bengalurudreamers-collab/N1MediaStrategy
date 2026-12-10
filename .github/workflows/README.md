# GitHub Actions workflows

Entry points that GitHub runs. The real steps are in `deployment/pipelines/` (scripts), and the design is in `doc/deployment/11_build_and_deploy_pipeline.md`.

Status: **Written, not yet run.**

| File | Trigger | Purpose |
|---|---|---|
| `ci.yml` | Pull request | Tests and pack checks (G1). No cloud access |
| `deploy-dev.yml` | Push to `main`; manual run with a tag | Test, build, scan, migrate, deploy and smoke test on dev (G1 to G7). Manual run for a redeploy or rollback |
| `deploy-demo.yml` | Manual run with a tag and a mode (`promote` or `rollback`) | Check the tag against dev (G9), reviewer approval on `demo` (G8), migrate, deploy, smoke test on demo |
| `infra.yml` | Pull request touching `deployment/infra/**`; manual run with environment and action | Terraform format and validate for both clouds; manual plan, then apply of the saved plan after reviewer approval (G10) |

## Rules

- No secret values in workflow files. Cloud access is by OpenID Connect only.
- Workflows read the cloud from the GitHub Environment variable `CLOUD_PROVIDER`.
- Required GitHub Environments: `dev`, `demo` (required reviewers on `demo`, and on `dev` if you want reviews of Terraform applies).
- Required branch protection on `main`: `ci` must pass before merge.

## Related

- `deployment/pipelines/README.md`
- `deployment/runbooks/first-apply.md`, `rollback.md`, `rotate-secret.md`
- Open items: Q-046, Q-047, Q-049, Q-050, Q-051 in `doc/questions/domain_expert_questions.csv`
