-- 0001_optimization_v1.sql : optimization summary table for the V1 demo (see doc/architecture/12 section 12)
-- Dialect-neutral: TEXT, INTEGER, REAL. JSON is stored as TEXT. Timestamps are ISO-8601 UTC text.
-- One row per optimization run, written after the analysis stage. The run's plan versions stay in platform tables.
-- Each statement ends with the terminator on its last line. The migration runner splits on that terminator.
-- Comments in this file must not contain the terminator character.

CREATE TABLE optimization_run_summary (
  run_id TEXT PRIMARY KEY REFERENCES runs(run_id),
  environment_id TEXT NOT NULL REFERENCES environments(environment_id),
  analysis_start TEXT NOT NULL,
  analysis_end TEXT NOT NULL,
  analysis_days INTEGER NOT NULL,
  horizon_days INTEGER NOT NULL,
  line_item_count INTEGER NOT NULL,
  quadrant_counts_json TEXT NOT NULL,
  campaign_remaining REAL NOT NULL,
  tracking_break_count INTEGER NOT NULL,
  created_at TEXT NOT NULL
);
