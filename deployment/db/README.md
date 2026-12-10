# Database setup (PostgreSQL)

One database per product version. The name is `<base>_<version>`:

| Version | Database |
|---|---|
| V1 (demo) | `media_engine_v1` |
| V2 | `media_engine_v2` |

Decision D-049 and design in `doc/deployment/13_database_and_container_images.md`.

## Option A: script (recommended)

Needs the PostgreSQL client `psql` (installed with PostgreSQL 18 at `C:\Program Files\PostgreSQL\18\bin`) and a role with CREATEDB.

Check first, changes nothing:

```powershell
.\deployment\db\create_database.ps1 -PgHost localhost -AdminUser postgres -Plan
```

Create the database and apply the V1 migrations:

```powershell
.\deployment\db\create_database.ps1 -PgHost localhost -AdminUser postgres
```

The script asks for the password, or reads `PGPASSWORD` if you set it in the session. It is safe to run again: it keeps an existing database and skips migrations already recorded.

To give the application role ownership of the database:

```powershell
.\deployment\db\create_database.ps1 -PgHost localhost -AdminUser postgres -OwnerRole media_app
```

The role must exist already.

## Option B: pgAdmin

1. Connect to the `postgres` database as a role with CREATEDB. Open `pgadmin/01_create_database_v1.sql` and run it.
2. Connect to `media_engine_v1`. Open and run, in this order:
   1. `platform_svc/migrations/0001_v1.sql`
   2. `strategy_svc/migrations/0001_strategy_v1.sql`
   3. `optimization_svc/migrations/0001_optimization_v1.sql`
3. In the same `media_engine_v1` connection, open and run `pgadmin/02_record_migrations_v1.sql`. It records the three migrations, so the application does not run them again.

## Moving to V2

Run the script with `-Version v2`. It creates `media_engine_v2` and applies every migration up to v2. Add new schema changes as new files with the `_v2` suffix, for example `platform_svc/migrations/0002_v2.sql`. Running `-Version v1` later does not apply them to the v1 database.

## Connection string for the applications

```text
postgresql+psycopg://<user>:<password>@<host>:5432/media_engine_v1
```

Put it in `DATABASE_URL` of each container's `.env` (local) or in the cloud secret store. Never commit it.
