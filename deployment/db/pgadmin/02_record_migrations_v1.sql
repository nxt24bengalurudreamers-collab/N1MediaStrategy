-- Run in pgAdmin Query Tool, connected to media_engine_v1, AFTER the three V1 migration files have run.
-- Records them in schema_migrations under the same version names the application uses, so its start-up
-- migrate step does not run them again. Do not run this file before the migrations: it only records them.

CREATE TABLE IF NOT EXISTS schema_migrations (
  version TEXT PRIMARY KEY,
  applied_at TEXT NOT NULL
);

INSERT INTO schema_migrations (version, applied_at) VALUES
  ('0001_v1', CURRENT_TIMESTAMP::text),
  ('strategy_svc/0001_strategy_v1', CURRENT_TIMESTAMP::text),
  ('optimization_svc/0001_optimization_v1', CURRENT_TIMESTAMP::text);
