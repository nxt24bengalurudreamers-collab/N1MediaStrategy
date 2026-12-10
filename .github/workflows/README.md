# GitHub Actions workflows

Entry points that GitHub runs on push and pull request. The real build, test and deploy steps are defined in `deployement/pipelines/` and called from here.

Status: **Planned** (created in Phase 1 as a placeholder; contents arrive in Phase 2 after Gate A).

## What goes here

- One thin workflow file per trigger (`ci.yml` for build and test; `deploy-dev.yml`; `deploy-demo.yml` behind a manual approval)

## What does not go here

- Secret values (use GitHub or AWS secret stores)
- Duplicate build logic (keep it in `deployement/pipelines/`)

## Related

- `deployement/pipelines/README.md`
- Open question Q-011 (CI/CD tool) in `doc/questions/domain_expert_questions.csv`
