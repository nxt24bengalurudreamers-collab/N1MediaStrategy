# 13 — Database and container images for deployment

Status: **Accepted** (owner approval, 2026-12-10). Decisions D-049 and D-050. Implements the D2 and D5 steps of `11_build_and_deploy_pipeline.md`. Files: `deployment/db/`, `deployment/docker/`, `<svc>_svc/Dockerfile`, `.dockerignore`.

## 1. Database name and versions

- Name: `<base>_<version>`. Base `media_engine`. V1 = `media_engine_v1`. V2 = `media_engine_v2`.
- One database per version. A new version gets a new database. The old one stays for rollback and comparison.
- Terraform `db_name` (AWS RDS and GCP Cloud SQL) is `media_engine_v1`. Dev and demo use the same name in their own accounts.
- Migration files carry their version as a suffix: `0001_v1.sql`, `strategy_svc/0001_strategy_v1.sql`, `optimization_svc/0001_optimization_v1.sql`. A V2 change is a new file, for example `0002_v2.sql`.

## 2. Creating a database on a server you manage

Script: `deployment/db/create_database.ps1` (Windows PowerShell 5.1 or PowerShell 7, needs `psql`).

| Step | What the script does | Output |
|---|---|---|
| 1 | Collect migrations for `-Version`: every file whose `_vN` suffix is less than or equal to N, in order `platform_svc`, `strategy_svc`, `optimization_svc` | List of versions |
| 2 | With `-Plan`, stop here. Nothing changes | — |
| 3 | Connect to `postgres` as `-AdminUser`. Check the role in `-OwnerRole`, if given | Server version |
| 4 | Create `<base>_<version>` if missing (`ENCODING 'UTF8'`, `TEMPLATE template0`, optional owner) | Database created or kept |
| 5 | Create `schema_migrations` if missing (same table the application uses) | — |
| 6 | For each migration not yet recorded: run the file and its record in one transaction (`psql -1`) | `schema_migrations` row |
| 7 | Print the connection string template, without a password | — |

The script is idempotent. It never stores or prints a password. The password comes from `PGPASSWORD` or the prompt.

pgAdmin fallback: `deployment/db/pgadmin/01_create_database_v1.sql`, then the three V1 files, then `02_record_migrations_v1.sql`. The step-by-step is in `deployment/db/README.md`.

## 3. Migration rules

- Order: platform, then strategy, then optimization. Each file runs once. Each run is recorded in `schema_migrations` under the version name used by `platform_svc/src/platform_svc/common/db.py`.
- Cloud: the API image runs the same logic with its `migrate` argument (section 4). The deploy pipeline runs it for each API service in turn (D5). The first run applies everything. The others find nothing to do.
- Changes to applied files are not allowed. Add a new file.

## 4. Container images (D2, D5)

| Image | Dockerfile | Base | Start command | Port |
|---|---|---|---|---|
| platform | `platform_svc/Dockerfile` | `python:3.12-slim-bookworm` | `serve` (default) or `migrate` | 8000 |
| strategy | `strategy_svc/Dockerfile` | same | same | 8000 |
| optimization | `optimization_svc/Dockerfile` | same | same | 8000 |
| frontend | `frontend_svc/Dockerfile` | `node:20-bookworm-slim` to build, `nginx:1.27-alpine` to serve | nginx | 8000 |

Rules that apply to every image:

- **Build context is the repository root** (`docker build -f <svc>_svc/Dockerfile .`). The shared library is in `platform_svc` and every API imports it, so all three backend folders are copied. `build_push.sh` now passes `-f` and the root context.
- **No secrets and no local data in an image.** `.dockerignore` excludes `.env*`, `localOnly`, tests, fixtures and answer keys (D-017), docs, the archive, Terraform state and caches.
- **Non-root.** The API images run as `app` (uid 10001).
- **Settings at run time.** No value is baked in. `DATABASE_URL`, `LLM_*`, `OBJECT_STORE_BASE_URI` and the rest come from the platform (ECS task definition, Cloud Run configuration) or from `.env` locally (doc 06).
- **One entrypoint for the three API images** (`deployment/docker/entrypoint-api.sh`):
  - `migrate`: runs `migrate()` from `platform_svc.common.db` and exits with its status. ECS sets this command for the migrate task (`compute.tf`). Cloud Run jobs use the same image (`deploy.sh`, gate G5).
  - `serve` (default): runs uvicorn on `$PORT` (8000).
- **Frontend.** The Vite build runs in the first stage with `VITE_API_BASE=/api`. nginx serves the static files and falls back to `index.html`. It does not proxy `/api`: the load balancer does that (doc 09).
- **Line endings.** `.gitattributes` keeps shell and template files as LF.

Build and run locally (needs Docker Desktop):

```powershell
docker build -f platform_svc/Dockerfile -t media-engine/platform:local .
docker run --rm -e APP_ENV=local -e DATABASE_URL="postgresql+psycopg://<user>:<password>@host.docker.internal:5432/media_engine_v1" media-engine/platform:local migrate
docker run --rm -p 8000:8000 -e APP_ENV=local -e DATABASE_URL="..." media-engine/platform:local serve
```

Python dependencies come from `deployment/docker/requirements-runtime.txt`, which mirrors `platform_svc/requirements.txt` without pytest and adds the PostgreSQL driver `psycopg[binary]`.

## 5. Gaps and decisions needed

| ID | Gap | Effect | Owner |
|---|---|---|---|
| G-HEALTH-1 | Doc 11 and `alb.tf` check `GET /api/<svc>/v1/health`. The code serves `GET /health` only (`platform_svc/src/platform_svc/api/http.py`). The Dockerfile health check uses `/health`. | ALB health checks fail until one side changes. Smoke test (D7) fails too. | Engineering: add the `/api/<svc>/v1/health` route, or change `alb.tf` and doc 11 |
| G-DATA-1 | The CH031 demo pack (`doc/data/...`, used by `DEMO_DATA_ROOT`) is excluded from images. The demo use cases read it. | Demo use cases need the pack mounted or copied. Decide whether synthetic demo data belongs in the image | Product owner |
| G-MIG-1 | The application's `migrate()` applies every migration file in the repository, not only those up to its version. | Once `0002_v2.sql` exists, a V1 database started by the V2 code would receive it. Needs the target version as a setting | Engineering, before V2 |
| G-IMG-1 | Images are not built or scanned yet. Docker is not installed on the build machine. Base images are tags, not digests. Dependency versions are ranges. | Build and scan gate G4 untested. Pin digests and exact versions before production | Engineering |
| G-DB-1 | The script was not run against a live server by the assistant (no password available). `schema_migrations` format matches the application code. | Run `-Plan`, then the script, on the PG server and report any error | Product owner (has PG admin) |
| G-SEC-1 | Frontend nginx sends basic security headers but no Content-Security-Policy. | Add CSP with the final asset list | Engineering |

## 6. Relation to other documents

- `doc/architecture/12_v1_demo_build_spec.md` section 3 (storage) and section 16 (local runtime): the local SQLite file is unchanged. PostgreSQL applies to cloud and to any server set up by the script.
- `doc/architecture/06_config_env_vars.md`: `DATABASE_URL` example uses `media_engine_v1`.
- `doc/decisions/decision_log.md`: D-003 database name superseded by D-049.
