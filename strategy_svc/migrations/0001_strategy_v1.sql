-- 0001_strategy_v1.sql : strategy brief facts (doc/data/07_data_model_erd.md, doc/architecture/12_v1_demo_build_spec.md section 12)
-- Dialect-neutral: TEXT, INTEGER, REAL. JSON is stored as TEXT. Timestamps are ISO-8601 UTC text.
-- Applied by the platform at start-up, after the platform tables exist (platform_svc/src/platform_svc/db.py).
-- One row per strategy run, written after the brief is parsed (strategy_svc/src/strategy_svc/ingest/brief_reader.py).

CREATE TABLE strategy_brief_facts (
  run_id TEXT PRIMARY KEY REFERENCES runs(run_id),
  environment_id TEXT NOT NULL REFERENCES environments(environment_id),
  dataset_id TEXT,
  advertiser TEXT NOT NULL,
  market TEXT NOT NULL,
  currency TEXT NOT NULL,
  objective TEXT NOT NULL,
  total_budget REAL NOT NULL,
  io_count INTEGER NOT NULL,
  line_item_count INTEGER NOT NULL,
  facts_json TEXT NOT NULL,
  created_at TEXT NOT NULL
);
