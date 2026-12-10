# infra (cloud as code)

Terraform for the cloud layout in `doc/deployment/10_cloud_deployment_plan.md` and the pipeline in `doc/deployment/11_build_and_deploy_pipeline.md`.

Status: **Written, not yet applied.** Both roots pass `terraform validate` with no backend.

## Layout

```
infra/
  aws/                  AWS root (ECS Fargate, ALB, RDS, S3, Secrets Manager, ECR, OIDC roles)
    versions.tf         Terraform and provider versions; S3 backend (partial)
    variables.tf        all inputs and the guard checks for demo
    network.tf          VPC, subnets, NAT, security groups
    data_stores.tf      ECR, upload bucket, RDS, secret containers
    compute.tf          IAM, logs, ECS cluster, task definitions, ECS services
    alb.tf              load balancer, target groups, path rules
    ci_access.tf        GitHub OIDC provider and the deployer and terraform roles
    outputs.tf          values copied into GitHub Environment variables
    envs/
      dev.tfvars            non-secret values for dev
      demo.tfvars           non-secret values for demo
      dev.backend.hcl       state location for dev
      demo.backend.hcl      state location for demo
  gcp/                  Google Cloud root, same layout:
    versions.tf, variables.tf, network.tf, data_stores.tf, compute.tf,
    lb.tf (HTTPS load balancer), ci_access.tf (Workload Identity Federation), outputs.tf, envs/
```

## Rules

- One root per cloud. Environments differ only by `envs/<env>.tfvars` and `.backend.hcl` (D-027).
- Never edit resources in the console. Change Terraform instead.
- Never put a secret value in a `.tfvars` file. Terraform writes the `database-url` secret; the team sets `llm-api-key` and `oidc-client-secret` (`runbooks/rotate-secret.md`).
- Run plan and apply only through `.github/workflows/infra.yml` (or by hand during the first apply, `runbooks/first-apply.md`).
- Commit `.terraform.lock.hcl`. Never commit state or plan files (`.gitignore`).

## Commands (local, for a reviewer)

```powershell
cd deployment/infra/aws
terraform init -backend-config=envs/dev.backend.hcl
terraform plan -var-file=envs/dev.tfvars
```

Use the same pattern in `deployment/infra/gcp` for Google Cloud.
