# Database unavailable

Status: Draft (added 2026-12-11). Covers checklist OBS-10.

Use when the APIs answer `500 INTERNAL_ERROR` on every call, login fails for everyone, or logs show database connection errors.

Note: `GET /health` does not touch the database (`platform_svc/src/platform_svc/api/http.py:58-62`). A green health check does not prove the database is up.

## 1. Confirm

1. Try to sign in. If login returns 500, suspect the database.
2. Read the service logs for `unhandled_exception` lines with the same `request_id` the UI shows.
3. Local: check that `localOnly/control.db` exists and no other program holds it open (SQLite). `DATABASE_URL` default is `sqlite:///localOnly/control.db`.
4. AWS: RDS console → instance `media-engine-<env>-pg` → status, events, storage, connections.
5. GCP: Cloud SQL console → instance `media-engine-<env>-pg` → status and operations.

## 2. Act

| Cause | Action |
|---|---|
| Local file locked or missing | Stop all (`stop.bat`). Close any DB browser holding the file. If missing, restore a copy (see `restore-from-backup.md`) or start fresh: `start.bat` applies migrations and seeds users from `SEED_PASSWORD_*` |
| Cloud instance stopped or in maintenance | Wait for or start the instance; check the maintenance window |
| Storage full | Increase storage (AWS `db_allocated_storage` via Terraform; GCP `disk_autoresize` is on) |
| Wrong credentials | Check secret `media-engine-<env>/database-url` (AWS) or `media-engine-<env>-database-url` (GCP) is the current version; redeploy (`rotate-secret.md`) |
| Network | Security group `media-engine-<env>-db` must allow 5432 from `media-engine-<env>-svc` (`deployment/infra/aws/network.tf:219-231`) |
| Data loss or corruption | Go to `restore-from-backup.md` |

## 3. After recovery

1. Restart the strategy and optimization services. On start they mark any run left `queued` or `running` as `failed` with `INTERRUPTED` (`platform_svc/src/platform_svc/services/plan_runs.py:533-547`).
2. Users re-run those runs from the same upload.
3. Check that `audit_events` rows resume (Admin → Governance).
4. Record the event in `doc/incidentAnalysis/YYYY-MM-DD_<slug>.md` (IST times).

## Success looks like

Login works, Admin → Analytics loads, a new run reaches "Saved".
