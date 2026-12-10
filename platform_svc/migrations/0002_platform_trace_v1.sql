-- 0002_platform_trace_v1.sql : provenance links between the objects of a run (decision D-054)
-- See doc/data/optimization_campaign_folder_v1.md section 6 for the relation names.
-- Dialect-neutral: TEXT and INTEGER only. Timestamps are ISO-8601 UTC text.

CREATE TABLE trace_links (
  link_id TEXT PRIMARY KEY,
  run_id TEXT NOT NULL REFERENCES runs(run_id),
  environment_id TEXT NOT NULL REFERENCES environments(environment_id),
  source_type TEXT NOT NULL,
  source_id TEXT NOT NULL,
  relation TEXT NOT NULL,
  target_type TEXT NOT NULL,
  target_id TEXT NOT NULL,
  actor_user_id TEXT,
  created_at TEXT NOT NULL
);

CREATE INDEX ix_trace_run_created ON trace_links(run_id, created_at);

CREATE INDEX ix_trace_source ON trace_links(source_type, source_id);

CREATE INDEX ix_trace_target ON trace_links(target_type, target_id);
