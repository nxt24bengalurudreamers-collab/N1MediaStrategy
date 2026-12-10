# 04 — System Architecture

Status: **Proposal for Gate A.** Diagram: `doc/architecture/system_context.drawio`. Containers are the ones the product owner created (I-07). Platform structuring and AI design are being brainstormed in parallel (I-12); items marked **[to review]** are open.

## 1. Containers

| Container (folder) | Role | Owns (data schema) | Exposes |
|---|---|---|---|
| `frontend_svc` | Web UI for planners, approvers, SMEs. Briefs, plans, dashboards, approval queue, trace viewer, feedback form | None (stateless; reads through APIs) | Static web app served behind the load balancer |
| `platform_svc` | Shared services: projects, dataset uploads and versions, PII scan, guardrail policies, approvals, pushbacks, feedback, audit events, reasoning traces, LLM call log, identity stub **[to review: also acts as the API gateway]** | Schema `platform` | `/api/platform/v1/*` |
| `strategy_svc` | UC-1. Brief extraction, availability and costing, channel mix, flighting, strategy recommendations, pushback re-runs | Schema `strategy` | `/api/strategy/v1/*` |
| `optimization_svc` | UC-2. Ingest validation, pacing and KPI index, quadrant classification, driver diagnosis, optimization drafts | Schema `optimization` | `/api/optimization/v1/*` |
| `deployement` | Deployment assets: compose file for local run, env templates, cloud infrastructure code, pipeline definitions, runbooks | None | None (tooling) |

Two services are named `*_svc` and one folder is spelled `deployement`. Both are kept as given. Open item C-03.

## 2. Context diagram (summary)

```
 Planner / Approver / SME (browser)
        │ HTTPS
        ▼
 Load balancer (path routing)
   /            → frontend_svc
   /api/platform/*   → platform_svc
   /api/strategy/*   → strategy_svc
   /api/optimization/* → optimization_svc
        │
        ├──► PostgreSQL (one instance, one database `media_engine_v1` (one per version, D-049), schemas: platform, strategy, optimization)
        ├──► Object storage (uploaded files, by dataset version)
        ├──► LLM provider (external; via adapter; selected by env var)
        └──► Identity provider (external; OIDC when enabled; stub in V1)
```

The full draw.io diagram is `doc/architecture/system_context.drawio`.

## 3. Communication rules

1. Frontend calls only the load balancer. It never calls a container directly.
2. Containers call each other over HTTP using the base URLs in environment variables (for example `STRATEGY_SVC_BASE_URL`). In V1 a container may also call `platform_svc` for approvals, traces and audit.
3. Each container writes only to its own schema. Cross-schema reads go through the owning container's API, except for foreign keys that point to `platform` identifiers (see the ERD).
4. Every request carries `X-Request-Id`. Every LLM call and every run carries a `trace_id`. Both are stored and returned to the caller.
5. Long-running work (an analysis run, a strategy run) is asynchronous in the design: submit returns `202 Accepted` with a run id. V1 may execute in-process in a background task, but the contract stays async so the cloud version can move it to a queue without changing the UI.

## 4. Shared components (code libraries, not services)

| Library | Purpose | Used by |
|---|---|---|
| `common/config` | Reads env vars, validates them at start-up, fails fast on missing values | All containers |
| `common/llm_adapter` | One interface, provider chosen by `LLM_PROVIDER`. Handles payload translation, timeouts, retries, usage and cost capture | `strategy_svc`, `optimization_svc`, `platform_svc` (for explanations) |
| `common/trace` | Writes the four-layer reasoning records and LLM call logs | All |
| `common/audit` | Writes append-only audit events | All |
| `common/schemas` | Pydantic models shared by APIs and the four-layer trace | All |
| `common/guardrails` | Runs guardrail checks (budget, guardrail thresholds, PII, numeric grounding) | `strategy_svc`, `optimization_svc` |

Libraries are copied into each container at build time in V1. A shared package can come later. Decision D-005 in `decision_log.md`.

## 5. Technology stack (proposed)

| Layer | Choice | Reason |
|---|---|---|
| Frontend | Single-page web app (React or plain TypeScript) served as static files | Simple to deploy; no server state |
| Backend | Python 3.12, FastAPI, Pydantic, SQLAlchemy, Alembic for migrations | Fast to build; strong data handling; the team's virtualenv already uses Python |
| Data processing | pandas for the numeric pipeline | Matches the answer-key checks |
| Database | PostgreSQL 16 | Relational integrity, JSONB for flexible fields, managed service in cloud |
| Object storage | S3-compatible (local MinIO in compose) | Holds uploaded files and exports |
| LLM | Provider-agnostic adapter. Options: Dentsu GPT-compatible API, AWS Bedrock, Google Vertex AI, OpenRouter (I-48), mock. Azure OpenAI **[to review]** | Choice depends on approved provider (CSV Q-007, Q-060) |
| Containers | Docker, one image per service | Same artefacts locally and in cloud |
| Local run | Docker Compose in `deployement/` | One command |
| Cloud | AWS ECS Fargate, RDS PostgreSQL, ALB, S3, Secrets Manager, CloudWatch **[to review]** | See `doc/deployment/10_cloud_deployment_plan.md` |

## 6. Cross-cutting concerns

- **Security:** SSO via OIDC when enabled; RBAC checked in each API; secrets only in Secrets Manager or local `.env` (never committed). Details in `governance/12_compliance_privacy_security.md`.
- **Observability:** structured JSON logs, request and trace ids, metrics for run latency, token use and cost, guardrail hits, approval rates. Details in `governance/14_traceability_explainability_observability.md`.
- **Configuration:** every knob is an env var. Full list in `06_config_env_vars.md`.
- **Scalability roadmap** (challenge deliverable, to be expanded in V2): queue for runs, read replicas, partitioning of `daily_performance` by month, separate worker container for LLM calls, autoscaling by queue depth.

## 7. Platform structuring options (for parallel brainstorm)

| Option | Description | Pros | Cons | Recommendation |
|---|---|---|---|---|
| A. Four containers, `platform_svc` is shared + gateway | As above | Matches the containers already created; one place for governance | `platform_svc` can grow large | **Proposed for V1** |
| B. Separate gateway container | Add `gateway_svc` for routing and auth | Clean separation | One more container for non-experts | Revisit in V2 |
| C. One monolith | One container, modules inside | Fastest for a 2-hour slice | Harder to scale and assign | Fallback only |
| D. AI layer as its own container (`ai_svc`) | Central LLM gateway with prompt registry and evals | Central AI ops | More moving parts | Consider in V2 |

## 8. Open items for the parallel brainstorm

- Whether `platform_svc` acts as API gateway or the load balancer does (option A vs B).
- Whether the LLM adapter is shared code or a separate container (option D).
- Synchronous vs queued runs in the cloud version.
- Which identity provider and which LLM provider the company allows.
