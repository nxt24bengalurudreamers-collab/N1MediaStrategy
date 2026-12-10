# Set or rotate a secret

Secrets are never in git, in `.tfvars` files, or in GitHub. The services read them at start, so a rotation means a redeploy (`doc/deployment/10_...` section 6).

## Secrets in this design

| Name (AWS Secrets Manager or Google Secret Manager) | Set by | Read by |
|---|---|---|
| `<project>-<env>-database-url` (AWS: `<project>-<env>/database-url`) | Terraform (generated password) | All three API services |
| `<project>-<env>-llm-api-key` (AWS: `.../llm-api-key`) | Team, once, then on rotation | Strategy and optimization services (`LLM_API_KEY_REF`) |
| `<project>-<env>-oidc-client-secret` (AWS: `.../oidc-client-secret`) | Team, once, then on rotation | API services when `AUTH_MODE=oidc` |

## Set a value

AWS:

```powershell
aws secretsmanager put-secret-value --secret-id media-engine-<env>/llm-api-key --secret-string "<value>" --region <region>
```

Google Cloud:

```powershell
gcloud secrets versions add media-engine-<env>-llm-api-key --data-file=- --project <project-id>
```

Paste the value at the prompt or pipe it from your password manager. Do not write it into a file in this repository, and do not put it in a chat or a ticket.

## Rotate

1. Set the new value (above). Keep the old version until the redeploy works.
2. Redeploy the same tag (`deploy-dev` manual run with `run_migrations=false`, or `deploy-demo` with `mode=rollback` to the current tag).
3. Confirm the smoke test passes, then disable the old version.

## Database password

Terraform generates the password. To change it, change the generator in Terraform (`random_password`) through `infra.yml`, then redeploy. This also changes `database-url`. Plan first and check the diff.
