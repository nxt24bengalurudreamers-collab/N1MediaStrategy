# First apply (once per environment)

For the team, with the cloud platform team present (`doc/deployment/10_...` section 10). Do this once for `dev`, then again for `demo`.

## Before you start

1. Decide the cloud for the environment (Q-049): AWS or Google Cloud.
2. Get the account or project and region (Q-009, Q-045).
3. Get a domain name and a TLS certificate plan (Q-051).
4. Fill the `REPLACE_` values in `deployment/infra/<cloud>/envs/<env>.tfvars` and `<env>.backend.hcl`.

## Create the state bucket (by hand, once per account or project)

Terraform cannot store its own state before the bucket exists.

- AWS: create an S3 bucket with versioning on, encryption on and public access blocked. Name it in `<env>.backend.hcl`.
- Google Cloud: create a Cloud Storage bucket with object versioning on and public access prevention enforced. Name it in `<env>.backend.hcl`.

## Create the first identity (by hand, once)

The GitHub OIDC trust and the Terraform identity are created by Terraform. The first `apply` therefore runs with an administrator's own credentials, not from GitHub.

- AWS: sign in with an administrator profile. If the GitHub OIDC provider already exists in the account, set `create_oidc_provider = false` in the tfvars.
- Google Cloud: `gcloud auth application-default login` as an administrator of the project.

## Apply

```powershell
cd deployment/infra/<cloud>
terraform init -backend-config=envs/<env>.backend.hcl
terraform plan -var-file=envs/<env>.tfvars -out=tfplan
terraform apply tfplan
terraform output
```

## Hand over to GitHub

1. In GitHub, create the Environment `<env>` (and `demo` with required reviewers).
2. Copy the outputs into the Environment variables listed in `doc/deployment/11_...` section 8. `CLOUD_PROVIDER` is `aws` or `gcp`.
3. Set the LLM key and the OIDC client secret in the cloud secret store (`rotate-secret.md`).
4. From now on, use `.github/workflows/infra.yml` for plans and changes.

## Check

- `terraform output service_url` answers on the load balancer once DNS points at it. The services answer only after the first real deploy; until then the placeholder image runs.
- Seed the smoke test values (`SMOKE_PROJECT_ID`, `SMOKE_DATASET_VERSION_ID`) once the product can load a dataset.
