# Sub-processor and LLM route register

Status: Draft (added 2026-12-11)
Checklist items covered: LEG-03, LEG-04, LEG-06
Owner role: Legal and privacy (with Security and AI governance)

Regulatory references are pointers, not legal advice.

## 1. Purpose

Lists every external party that could receive client data or prompts from the Media Strategy & Optimization Engine, what each receives, the region, and the status of contract, retention and training terms. It is the input for the client sub-processor notice (LEG-03) and gate G-B in `doc/governance/12_compliance_privacy_security.md` section 3.

V1 runs on the synthetic CH031 pack (decision D-014). No real client data has been sent to any party below.

## 2. How the route is chosen

| Item | Evidence |
|---|---|
| Provider chosen per service by `LLM_PROVIDER`; fallback by `LLM_FALLBACK_PROVIDER` (`none` in both examples) | `strategy_svc/.env.example` lines 15-19; `optimization_svc/.env.example` lines 20-24; `platform_svc/src/platform_svc/llm/core.py` lines 49-65 |
| Allowed values: `mock`, `bedrock`, `dentsu_gpt`, `gcp_vertex`, `openrouter` | `platform_svc/src/platform_svc/llm/core.py` lines 49-65 |
| Temperature 0 in every adapter | `openrouter.py` line 58, `dentsu.py` line 37, `bedrock.py` line 36, `gcp.py` line 60 |
| Each call recorded in `llm_calls` (provider, model, prompt version, prompt sha256, prompt and response URIs, latency, chars, fallback). **No region column, no token counts** | `platform_svc/migrations/0001_v1.sql` lines 112-130; `doc/compliance/2026-12-11_evidence_db_and_code_checks.md` |
| Calls in the local DB at 2026-12-11: 7 `openrouter` (`openai/gpt-4o-mini`), 6 `mock`; all in tenant `nike` | Read-only query of `localOnly/control.db` |

## 3. LLM routes

What every route receives: the system prompt (prompt file) plus a JSON payload of aggregated, code-computed facts. Optimization: pacing, KPI results, pivots per dimension value, guardrails, playbook text, memory rows (`optimization_svc/src/optimization_svc/services/payload.py` lines 1-5, 27-61). Strategy: cell-addressed brief text, code-read profile, playbook and memory rows (`strategy_svc/src/strategy_svc/services/payload.py` lines 1-4). Chat adds recent chat history and the planner's message. No raw report rows. Inputs pass the upload PII scan first (`platform_svc/src/platform_svc/services/pii.py`).

| Route (`LLM_PROVIDER`) | Party | Upstream party | Region today | Data received | Retention / training terms | Contract status | Used in V1 |
|---|---|---|---|---|---|---|---|
| `openrouter` (current default, D-058) | OpenRouter (router) | Model vendor named by the slug, now `openai/gpt-4o-mini`. The host OpenRouter actually routes to is not recorded | Not pinned. The request body sets no provider routing, data-collection or zero-retention preference (`openrouter.py` lines 55-62) | Aggregated prompt as above | Unknown, to confirm (Q-061) | None on file | Yes (7 calls, synthetic data) |
| `dentsu_gpt` | Dentsu GPT-compatible gateway (internal) | Model deployment behind the gateway (Azure OpenAI-style path `/openai/deployments/{LLM_MODEL}`) | Set by `LLM_BASE_URL`; gateway region not verified | Same | Unknown, to confirm with the gateway owner | Internal service; terms not on file | No |
| `bedrock` | Amazon Web Services (Bedrock) | Model vendor of the chosen model id | `AWS_REGION` (blank in examples); cross-region inference profiles possible if one is chosen as `LLM_MODEL` | Same | Unknown, to confirm (AWS service terms) | None on file | No |
| `gcp_vertex` | Google Cloud (Vertex AI) | Google (Gemini) | `GCP_LOCATION`, **default `us-central1`** in code (`gcp.py` line 47) and examples | Same | Unknown, to confirm (Google Cloud terms) | None on file | No |
| `mock` | None (in-process) | None | Local | Nothing leaves the process | Not applicable | Not applicable | Yes (6 calls) |

## 4. Hosting and tooling parties

| Party | Role | Region | Client data held | Contract status |
|---|---|---|---|---|
| Local developer workstation | V1 demo host: SQLite `localOnly/control.db`, files under `localOnly/` | Workstation location to confirm | Synthetic only | Internal |
| AWS (ECS Fargate, RDS PostgreSQL, S3, Secrets Manager, CloudWatch Logs, ECR, ALB) | Planned cloud host | `aws_region = "REPLACE_WITH_REGION"` (`deployment/infra/aws/envs/demo.tfvars` line 7, `dev.tfvars` line 6); Q-009 | Would hold uploads, DB, logs, backups | Not chosen (Q-009, Q-010, Q-045) |
| Google Cloud (Cloud Run, Cloud SQL, Cloud Storage, Secret Manager, Artifact Registry) | Alternative cloud host | `region = "REPLACE_WITH_REGION"` (`deployment/infra/gcp/envs/demo.tfvars` line 8) | Same | Not chosen |
| GitHub (Actions, OIDC to cloud) | Code host and CI/CD | Not applicable | None (only `*.env.example` tracked; `.gitignore` lines 5-8, 41-42) | Company terms, to confirm (Q-011) |
| Hugging Face (planned) | Source of SLM base model weights (`finetuningLangModel_svc/config/base_models.json`) | Not applicable | None sent (download only) | Licence review only, see `legal_open_source_licence_inventory.md` |

## 5. Gaps and open actions

| # | Gap | Effect on status |
|---|---|---|
| 1 | No route has written no-training and retention terms on file (LEG-04). OpenRouter and its upstream vendor are the live route | LEG-04 Incomplete |
| 2 | OpenRouter routing is not restricted in the request (no provider allow-list, no data-collection or zero-retention setting) | LEG-04, LEG-06 Incomplete |
| 3 | `llm_calls` has no region field; region is not recorded per tenant; Vertex defaults to a US region | LEG-06 Incomplete |
| 4 | No client acknowledgement of this list; register not yet sent (LEG-03) | LEG-03 Partially complete (register drafted) |
| 5 | Cloud provider and region not chosen (Q-009, Q-045) | LEG-03 open |
| 6 | Open questions: Q-006, Q-007, Q-061 | Owner: Legal, Security |

## Sign-off

| Role | Name | Date | Decision |
|---|---|---|---|
| Legal | | | |
| Privacy / DPO | | | |
| Security and AI governance | | | |
