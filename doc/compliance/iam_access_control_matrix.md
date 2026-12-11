# Access control matrix (roles × API routes × UI)

Status: Draft (added 2026-12-11)
Checklist items covered: IAM-03, IAM-05, IAM-06, IAM-12
Owner role: Security lead (with the engineering lead)

## 1. Roles in V1

| Role | How it is stored | Scope | Users today (from `platform_svc/config/seed_users.json`) |
|---|---|---|---|
| End user (planner) | `users.role = 'end_user'`, `environment_id` set | Own environment only | `nike.planner`, `target.planner` |
| Client admin | `users.role = 'admin'`, `environment_id` set | Own environment only; can add end users there | `nike.admin`, `target.admin` |
| Platform super-admin | `users.role = 'admin'`, `environment_id` NULL | All active environments; switches the active one | `admin` |
| Anonymous | No token | Login and health only | — |

How checks work:
- `current_principal` reads the `Authorization: Bearer` token, looks up the session and user, refuses inactive or expired (`platform_svc/src/platform_svc/services/auth.py:136-147,175-180`).
- `require_admin` adds a role check (`auth.py:183-186`).
- Tenant scope = `principal.active_environment_id`, taken from the server-side session row, never from the request body.
- A run of another environment returns 404 `NOT_FOUND` (`platform_svc/src/platform_svc/services/plan_runs.py:279-284`; `doc/api/09_api_contract.md` line 57).

## 2. Platform API — prefix `/api/platform/v1` (`platform_svc/src/platform_svc/api/routes_platform.py`)

| Method | Path | Line | Anonymous | End user | Client admin | Super-admin | Tenant scoping evidence |
|---|---|---|---|---|---|---|---|
| POST | `/auth/login` | 34 | Yes | Yes | Yes | Yes | Session gets home env, or first active env for super-admin (`auth.py:118`) |
| POST | `/auth/logout` | 44 | No | Yes | Yes | Yes | Deletes own session row (`auth.py:150-153`) |
| GET | `/me` | 50 | No | Yes | Yes | Yes | Own user only |
| GET | `/environments` | 56 | No | Own | Own | All active | `allowed_environments` (`auth.py:169-172`) |
| POST | `/session/environment` | 61 | No | No (403) | Own env only (no real switch) | Any active | `require_admin` + allowed set (`:62-66`); audit `environment_switched` (`auth.py:165-166`) |
| GET | `/use-cases` | 71 | No | Yes | Yes | Yes | `for_environment(active env)` (`:75`) |
| POST | `/uploads` | 106 | No | Yes | Yes | Yes | Use case must be enabled for active env (`:112-115`); stored under `<env>/...` key; row has `environment_id` |
| POST | `/feedback` | 158 | No | Yes | Yes | Yes | Run must be in active env (`:161-164`) |
| GET | `/admin/analytics` | 176 | No | No (403) | Own env | Active env | `WHERE environment_id = :e` (`:180-189`) |
| GET | `/admin/ai-ops` | 204 | No | No (403) | Own env | Active env | `:208-213` |
| GET | `/admin/governance` | 219 | No | No (403) | Own env | Active env | `:224-236` |
| GET | `/admin/users` | 240 | No | No (403) | Own env users | All users | `:243-247` |
| POST | `/admin/users` | 253 | No | No (403) | End users in own env only | Any role, any env | `:258-262` |

## 3. Strategy and optimization run API — prefix `/api/strategy/v1` and `/api/optimization/v1`

Shared routes from `build_router` (`platform_svc/src/platform_svc/services/plan_runs.py`). All need a valid session (`current_principal`); none needs admin. All three roles may call them within their active environment.

| Method | Path | Line | Tenant scoping evidence |
|---|---|---|---|
| POST | `/runs` | 309 | Upload must be in active env (`:314-317`); upload PII status must be clean or `files_excluded` (`:323-324`) |
| GET | `/runs` | 346 | `WHERE environment_id = :e AND service = :s` (`:349-351`) |
| GET | `/runs/{run_id}` | 354 | `_run_for` |
| GET | `/runs/{run_id}/plan` | 359 | `_run_for`, then object key under the run's env |
| GET | `/runs/{run_id}/versions` | 372 | `_run_for` first |
| GET | `/runs/{run_id}/chat` | 380 | `_run_for` first |
| POST | `/runs/{run_id}/chat` | 391 | `_run_for`; message rows carry run env |
| POST | `/runs/{run_id}/approval/preview` | 439 | `_run_for` |
| POST | `/runs/{run_id}/approval` | 458 | `_run_for`. **Any role, including the run creator** (see `iam_approval_matrix_and_segregation_of_duties.md`) |
| GET | `/runs/{run_id}/export` | 505 | `_run_for`; needs `approval_status = approved` (`:509-510`) |

Strategy only (`strategy_svc/src/strategy_svc/api/routes.py`):

| Method | Path | Line | Tenant scoping evidence |
|---|---|---|---|
| GET | `/runs/{run_id}/brief-facts` | 33 | Run and facts filtered by env (`:37-41`) |

Optimization only (`optimization_svc/src/optimization_svc/api/routes.py`):

| Method | Path | Line | Tenant scoping evidence |
|---|---|---|---|
| GET | `/campaign-folders` | 65 | Only folders whose id is enabled for the env's use cases (`:69-74`) |
| POST | `/campaign-folders/{folder_id}/select` | 83 | Same check (`:89-91`); rows written with env |
| GET | `/runs/{run_id}/pivots` | 144 | `_run_params` filters env and service (`:135-141`) |
| GET | `/runs/{run_id}/analysis` | 153 | `:157-158` |
| GET | `/runs/{run_id}/trace` | 165 | `:171-172` |
| GET | `/runs/{run_id}/memory` | 176 | `:181-182` |
| GET | `/memory` | 187 | Own env rows plus shared `synthetic_seed` rows (`:193`) |

## 4. Unauthenticated endpoints on every API container

| Path | Source | Note |
|---|---|---|
| `GET /health` | `platform_svc/src/platform_svc/api/http.py:58-62` | Returns service name, `app_env`, `llm_provider` (not secret) |
| `GET /api/docs`, `GET /api/openapi.json` | `http.py:31-32` | On in all environments. Not routed by the ALB path rules (`deployment/infra/aws/alb.tf:69`) |

## 5. UI tabs (`frontend_svc/src/App.jsx`, `frontend_svc/src/components/AdminPanel.jsx`)

| Tab | End user | Client admin | Super-admin | Server-side enforcement |
|---|---|---|---|---|
| Strategy | Yes | Yes | Yes | Run API (section 3) |
| Optimization | Yes | Yes | Yes | Run API (section 3) |
| Admin → Analytics, AI Ops, Governance, Users | Hidden (`App.jsx:53-54,152`) | Yes | Yes | `require_admin` (section 2) |
| Environment selector (top bar) | Shows own env | Shows own env | Switch between envs | `/session/environment` (`frontend_svc/src/components/TopBar.jsx:5-22`) |

Current tenant is shown in the top bar selector (`TopBar.jsx:5,16`) (IAM-06). Screenshot evidence not yet captured.

## 6. Service-to-service (IAM-12)

- The three APIs do not call each other over HTTP (no `*_SVC_BASE_URL` use and no `httpx` outside `llm/` in service code). They share the Python library and one database.
- Cloud: containers accept traffic only from the load balancer (`aws/network.tf:198-217`; `gcp/compute.tf:72`).
- Gap: one DB user (`media_admin`) for all services (`aws/data_stores.tf:10`); per-service DB roles are not in place (IAM-4 related).

## 7. Tenant isolation evidence (IAM-05)

| Check | Evidence | Result |
|---|---|---|
| Row-level filter on every run, upload, admin, analysis, trace and memory read | Sections 2 and 3 | Present in code |
| Object keys prefixed by environment | `platform_svc/src/platform_svc/common/store.py` `key()` | Present |
| Automated test: Target user cannot read a Nike optimization run | `optimization_svc/tests/test_optimization_api.py:168-171` (expects 404 on `/plan` and `/trace`) | Present, one direction |
| DB consistency: tenant mismatches between runs and child tables | `doc/compliance/2026-12-11_evidence_db_and_code_checks.md` | 0 mismatches |
| Reverse direction, strategy service, uploads, chat, export, admin views | — | Missing tests |
| Prompts and cache keys scoped by tenant | Prompts built per run from that run's data; no cache layer found | Not verified by test |

## Gaps and open actions

- Add per-route negative tests: end user → each admin route (403); each tenant → other tenant's run on every run route (404), both directions, both services.
- Approval route open to all roles and to the run creator.
- API docs exposed in all environments.
- No per-service DB role.
- Campaign-folder isolation depends on the use-case config file only.

## Sign-off

| Role | Name | Date | Decision |
|---|---|---|---|
| Security lead (InfoSec) | | | |
| Product owner | | | |
