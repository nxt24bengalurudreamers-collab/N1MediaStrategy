# Vendor register and due diligence

Status: Draft (added 2026-12-11)
Checklist items covered: TPR-01, TPR-07, TPR-08, TPR-09, TPR-10
Owner role: Vendor / third-party risk manager (with the product owner and the security lead)

## 1. Scope

Vendors that the V1 code or infrastructure can use, found in `platform_svc/src/platform_svc/llm/`, `deployment/infra/`, `.github/workflows/`, the Dockerfiles, `deployment/docker/requirements-runtime.txt`, `frontend_svc/package.json` and `finetuningLangModel_svc/`. V1 runs on synthetic DV360 data; real client data needs the evidence below first.

Assurance status values: **To obtain** (not on file), **On file** (report stored, path given), **N/A**.

## 2. Register

| # | Vendor | Service used | Selected by | Data shared | Criticality | Assurance (SOC 2 Type II / ISO 27001) | SLA and support | Incident notice duty | Fourth parties (sub-processors) |
|---|---|---|---|---|---|---|---|---|---|
| V1 | OpenRouter | LLM router, OpenAI-compatible chat API | `LLM_PROVIDER=openrouter`, `OPENROUTER_ENDPOINT`, `OPENROUTER_MODEL` (`llm/openrouter.py`) | Prompts: brief facts, aggregated KPIs, pivots, playbook extracts, chat text (no direct identifiers by design) | High (used in local runs; model `openai/gpt-4o-mini` seen in the local DB) | To obtain | To confirm from terms / plan | To confirm | Upstream model providers chosen per request (for `openai/gpt-4o-mini`: OpenAI and possibly other hosts — Not verified); OpenRouter's own hosting and payment sub-processors — To obtain |
| V2 | Dentsu GPT-compatible gateway | Internal LLM gateway (`LLM_PROVIDER=dentsu_gpt`) | `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_VERSION`, `LLM_API_KEY` (`llm/dentsu.py`) | Same as V1 | High (intended approved provider) | Internal: confirm Dentsu InfoSec approval of the gateway | Internal owner to confirm | Internal process | Model host behind the gateway (request path has the Azure OpenAI-style `openai/deployments/...` shape; actual host Not verified) |
| V3 | Amazon Web Services | ECS Fargate, ALB, RDS PostgreSQL, S3, Secrets Manager, ECR, CloudWatch; Bedrock (`LLM_PROVIDER=bedrock`) | `deployment/infra/aws/*.tf`; `llm/bedrock.py` | All app data in cloud: uploads, plans, prompts, DB | Critical (if AWS chosen, Q-049) | To obtain (AWS Artifact) | AWS service terms; support plan to confirm | Per AWS customer agreement — To confirm | AWS sub-processor list; Bedrock model providers — To obtain |
| V4 | Google Cloud | Cloud Run, Cloud LB, Cloud SQL, Cloud Storage, Secret Manager, Artifact Registry; Vertex AI (`LLM_PROVIDER=gcp_vertex`) | `deployment/infra/gcp/*.tf`; `llm/gcp.py` | Same as V3 | Critical (if GCP chosen, Q-049) | To obtain (Compliance Reports Manager) | Google Cloud terms; support plan to confirm | Per Cloud Data Processing Addendum — To confirm | Google sub-processor list — To obtain |
| V5 | GitHub | Source hosting, Actions CI/CD, OIDC to cloud | `.github/workflows/*.yml`; `aws/ci_access.tf`, `gcp/ci_access.tf` | Source code, Terraform (no secrets), build logs | High | To obtain | GitHub plan terms | To confirm | GitHub-hosted runners (Azure) — To obtain |
| V6 | PyPI (Python packages) | Runtime and test dependencies | `deployment/docker/requirements-runtime.txt`, `*/requirements.txt` | None (download only) | Medium (supply chain) | N/A (public registry) | None | None | Package maintainers |
| V7 | npm registry | Frontend build dependencies | `frontend_svc/package.json`, `package-lock.json` | None | Medium | N/A | None | None | Package maintainers |
| V8 | Docker Hub (official images) | Base images `python:3.12-slim-bookworm`, `node:20-bookworm-slim`, `nginx:1.27-alpine` | `*/Dockerfile` | None | Medium | N/A | None | None | Debian / Alpine maintainers |
| V9 | Hugging Face | Base models and tokens for the fine-tuning service | `HF_TOKEN`, `HF_HOME`, `FT_BASE_MODELS_FILE` (`finetuningLangModel_svc/.env.example`; `evaluate/eval_harness.py:46-47`) | Download only by default; no upload path found. Not verified | Low (offline training, not in the run path) | To obtain if paid tier is used | None | None | — |

## 3. Open-source dependency health (TPR-09)

| Item | Finding | Evidence | Action |
|---|---|---|---|
| Python pins | Runtime uses `>=` ranges; file says "TODO before production: pin exact versions" | `deployment/docker/requirements-runtime.txt` | Pin with hashes |
| Frontend pins | Lock file present (`npm ci`) | `frontend_svc/package-lock.json`; `frontend_svc/Dockerfile` | Keep |
| Vulnerability audit | CI runs `npm ci --no-audit`; no pip-audit | `deployment/pipelines/test.sh` | Add SCA (see SEC-14) |
| Licences | Not reviewed | — | Produce licence report with SBOM |
| Abandoned packages | Not reviewed | — | Check at each release |

## 4. Exit plan per critical vendor (TPR-10)

| Vendor | Data to export | Switch-over steps | Effort (estimate) |
|---|---|---|---|
| OpenRouter | None held by us there except usage logs; our prompts/answers are already in our object store | Set `LLM_PROVIDER` to `dentsu_gpt`, `bedrock` or `gcp_vertex` and its variables in `strategy_svc/.env` and `optimization_svc/.env`; restart; re-run evaluation; revoke the OpenRouter key | Hours (adapter exists) |
| Dentsu GPT gateway | None | Same, to another approved provider | Hours |
| AWS | Postgres dump (`pg_dump` of `media_engine_v1`), S3 bucket copy, secrets re-created | Apply `deployment/infra/gcp`; restore dump to Cloud SQL; copy objects to GCS; set secrets; deploy images; switch DNS | Days; Terraform for both clouds exists |
| Google Cloud | Same, Cloud SQL export and GCS copy | Reverse of the above | Days |
| GitHub | Git mirror; workflows are YAML + shell (`deployment/pipelines/*.sh`) | Push mirror to another Git host; port workflows | Days |

## Gaps and open actions

- TPR-01: no SOC 2 / ISO 27001 report on file for any vendor.
- TPR-07: SLAs, support routes and incident-notice terms not summarised from contracts.
- TPR-08: sub-processor lists not collected; OpenRouter upstream routing not restricted (see `doc/compliance/vendor_llm_provider_configuration_checklist.md`).
- TPR-09: Python pins and SCA missing.
- TPR-10: exit steps untested; cloud choice (Q-049) still open.

## Sign-off

| Role | Name | Date | Decision |
|---|---|---|---|
| Vendor risk manager | | | |
| Security lead (InfoSec) | | | |
| Product owner | | | |
| Legal / Procurement | | | |
