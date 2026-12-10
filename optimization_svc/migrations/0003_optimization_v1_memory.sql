-- 0003_optimization_v1_memory.sql : optimization v1 analysis row and the historical optimization memory
-- See doc/data/optimization_v1_pipeline.md section 6 and doc/data/optimization_memory_v1.md.
-- Dialect-neutral: TEXT, INTEGER, REAL. JSON is stored as TEXT. Timestamps are ISO-8601 UTC text.
-- Comments in this file must not contain the statement terminator character.

CREATE TABLE optimization_analysis (
  run_id TEXT PRIMARY KEY REFERENCES runs(run_id),
  environment_id TEXT NOT NULL REFERENCES environments(environment_id),
  input_id TEXT REFERENCES optimization_inputs(input_id),
  campaign_id TEXT,
  data_start TEXT NOT NULL,
  data_end TEXT NOT NULL,
  flight_days INTEGER NOT NULL,
  days_elapsed INTEGER NOT NULL,
  days_remaining INTEGER NOT NULL,
  total_budget REAL NOT NULL,
  spend_to_date REAL NOT NULL,
  expected_spend_to_date REAL NOT NULL,
  pacing_pct REAL,
  remaining_budget REAL NOT NULL,
  code_signal TEXT NOT NULL,
  line_item_count INTEGER NOT NULL,
  guardrail_failures INTEGER NOT NULL,
  analysis_uri TEXT,
  created_at TEXT NOT NULL
);

CREATE TABLE optimization_memory (
  memory_id TEXT PRIMARY KEY,
  source TEXT NOT NULL,
  environment_id TEXT,
  run_id TEXT,
  approval_id TEXT,
  plan_version INTEGER,
  brand_name TEXT NOT NULL,
  company_name TEXT,
  domain TEXT NOT NULL,
  subdomain TEXT,
  market TEXT,
  objective TEXT,
  channel TEXT NOT NULL,
  campaign_name TEXT,
  period_start TEXT,
  period_end TEXT,
  flight_days INTEGER,
  checkpoint_day INTEGER,
  checkpoint_label TEXT,
  total_budget REAL,
  currency TEXT,
  spend_to_date REAL,
  pacing_pct REAL,
  kpi_snapshot_json TEXT NOT NULL,
  situation TEXT NOT NULL,
  action_taken TEXT NOT NULL,
  reasoning TEXT NOT NULL,
  outcome TEXT,
  planner_notes TEXT,
  verdict_level TEXT NOT NULL,
  approved_by TEXT,
  created_at TEXT NOT NULL
);

CREATE INDEX ix_opt_memory_domain ON optimization_memory(domain, subdomain);

CREATE INDEX ix_opt_memory_run ON optimization_memory(run_id);
