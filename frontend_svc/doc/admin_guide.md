# Admin guide (V1 demo)

Status: Draft (added 2026-12-11)
Checklist items covered: DOC-09 (support for OBS-09, AIG-12, AUD-04, IAM-03)
Owner role: Platform admin (Dentsu), platform developer (accuracy)

Describes the Admin features as built on 2026-12-11. UI: `frontend_svc/src/components/Admin*.jsx`, `UsersPanel.jsx`, `TopBar.jsx`. API: `platform_svc/src/platform_svc/api/routes_platform.py`. Contract: `doc/api/09_api_contract.md`.

## 1. Two kinds of admin

| Admin | How it is set | Sees | Can do |
|---|---|---|---|
| Platform admin | `role = admin`, no home environment (seed user `admin`) | Every active environment | Switch environment; create admins and end users in any environment; see all users |
| Client admin | `role = admin` with a home environment (for example `nike.admin`) | Own environment only | Create **end users** in own environment only (`FORBIDDEN` otherwise); see own users |

All admin routes check the role on the server (`require_admin` in `platform_svc/src/platform_svc/services/auth.py`). Hiding the Admin tab in the UI is not the control.

## 2. Switching environment (tenant)

1. Use the **Environment** drop-down in the top bar (only admins see a drop-down; planners see the name).
2. The switch is stored on your session (`sessions.active_environment_id`) and audited as `environment_switched`.
3. The workspaces reload for the new environment. Runs, uploads, chat, approvals and admin views are filtered by `environment_id` on the server.
4. Environments come from `platform_svc/config/environments.json` (`ENVIRONMENTS_FILE`). Only `status = active` rows are listed.

Isolation in V1 is logical (one database, `environment_id` on every row) plus one file folder per environment (`doc/architecture/12_v1_demo_build_spec.md` section 5.3). Always check the environment name in the top bar before you act.

## 3. Admin tab sections

All four are read-only, except **Users** (create).

| Section | What it shows | Source |
|---|---|---|
| **Analytics** | Runs (total, by status, by use case family), approvals, LLM calls, LLM errors, fallbacks, average latency (ms), feedback count and average rating, for the active environment | `GET /api/platform/v1/admin/analytics` |
| **AI Ops** | Latest 200 LLM calls: time, purpose, provider, model, status, error code, latency, fallback; error counts by code. Prompt text is not shown | `GET /api/platform/v1/admin/ai-ops` (`llm_calls` table) |
| **Governance** | Latest 200 audit events, uploads with PII scan status and findings, approvals (approver, plan version, plan hash, time) | `GET /api/platform/v1/admin/governance` |
| **Users** | User list (username, role, environment, active) and a **Create user** form | `GET/POST /api/platform/v1/admin/users` |

Not shown in V1: token counts, cost, approval rate, pushback reasons (OBS-09 asks for these).

## 4. Creating a user

1. Admin tab, **Users**, **Create user**.
2. Username: lower case letters, digits, `.`, `_`, `-` (3 to 120 characters).
3. Role: End user or Admin. An end user needs one environment.
4. Password: at least 12 characters. Give it to the person through an approved channel, never in chat, email body or a document.
5. Audited as `user_created`. Passwords are stored as PBKDF2-SHA256 hashes (`AUTH_PBKDF2_ITERATIONS`).

Not available in V1 (UI or API): deactivate, delete, reset password, change role. `platform_svc/tools/create_user.py` only creates users (password read from an environment variable). Other changes need a direct database change by a platform developer, which is not audited. Recorded as a gap.

## 5. What is audited

Table `audit_events` (append-only writer `platform_svc/src/platform_svc/services/audit.py`). Actions written by the code: `login`, `login_failed`, `logout`, `environment_switched`, `user_created`, `upload_stored`, `pii_blocked`, `campaign_folder_selected`, `feedback_recorded`, `run_started`, `optimization_context_loaded`, `plan_generated`, `plan_regenerated`, `chat_turn`, `run_needs_review`, `run_failed`, `plan_approved`, `export_created`, `export_downloaded`, `memory_row_added`, `post_approval_failed` (`doc/api/09_api_contract.md` section 8).

Each row has actor, environment, entity, request id and a JSON detail. Chat turns record the message length, not the text. LLM calls are in `llm_calls` with a prompt hash; prompt and response files are in the object store under the run's `output/<run_id>/llm/` folder.

## 6. Turning AI off for a tenant (kill switch)

**There is no kill switch in V1** (AIG-12 Missing). No flag stops AI generation for one tenant.

Interim options, not tested:

| Option | Effect | Limits |
|---|---|---|
| Remove the environment id from `enabled_environments` of each use case in `platform_svc/config/demo_use_cases.json` (`USE_CASES_FILE`) | The file is read on every request (`services/usecases.py`), so new uploads, folder selections, runs and chat turns for that tenant get `404 NOT_FOUND` | A file edit, not an admin action; existing approvals and downloads still work; not audited |
| Set `LLM_PROVIDER=mock` in `strategy_svc/.env` and `optimization_svc/.env`, then restart | No external model calls | Applies to **all** tenants; needs a restart |
| Stop the strategy and optimization services (`stop.bat`) | Everything stops | All tenants |

Any of these is a configuration change: record it in the decision log and tell the product owner.

## 7. Daily checks (suggested)

- AI Ops: error codes and fallbacks. A rise in `LLM_TIMEOUT` or `LLM_PROVIDER_ERROR` means the provider is struggling.
- Governance: any `pii_blocked` upload, any `files_excluded` folder, any `post_approval_failed` event.
- Approvals: each approval has an approver and a plan hash.

## Gaps and open actions

1. No per-tenant kill switch (AIG-12). Owner: platform developer; decision: product owner.
2. No user deactivate, reset or role change in UI or API (IAM). Owner: platform developer.
3. AI Ops lacks tokens, cost, approval rate and pushback reasons (OBS-09). Owner: platform developer.
4. Admin views show the latest 200 (max 500) rows only; no search or export. Owner: product owner to decide.
5. Login lockout is held in process memory and resets on restart (`doc/api/09_api_contract.md`); no alert. Owner: platform developer.
6. Guide not yet reviewed by an admin user.
