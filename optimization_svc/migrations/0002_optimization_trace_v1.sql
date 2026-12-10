-- 0002_optimization_trace_v1.sql : campaign folder inputs, data frames, KPI table and metric availability
-- See doc/data/optimization_campaign_folder_v1.md sections 3 and 6.
-- Dialect-neutral: TEXT, INTEGER, REAL, BOOLEAN. Timestamps are ISO-8601 UTC text. Dataframe contents are CSV files
-- in the object store; these tables hold the metadata and the KPI rows.

CREATE TABLE optimization_inputs (
  input_id TEXT PRIMARY KEY,
  upload_id TEXT NOT NULL REFERENCES uploads(upload_id),
  environment_id TEXT NOT NULL REFERENCES environments(environment_id),
  selected_by TEXT NOT NULL REFERENCES users(user_id),
  campaign_folder_id TEXT NOT NULL,
  excluded_files_json TEXT NOT NULL,
  folder_name TEXT NOT NULL,
  folder_uri TEXT NOT NULL,
  brief_file_name TEXT NOT NULL,
  brief_sha256 TEXT NOT NULL,
  objective TEXT,
  manifest_sha256 TEXT NOT NULL,
  file_count INTEGER NOT NULL,
  created_at TEXT NOT NULL
);

CREATE INDEX ix_opt_inputs_upload ON optimization_inputs(upload_id);

CREATE TABLE optimization_input_files (
  dataframe_id TEXT PRIMARY KEY,
  input_id TEXT NOT NULL REFERENCES optimization_inputs(input_id),
  run_id TEXT NOT NULL REFERENCES runs(run_id),
  environment_id TEXT NOT NULL REFERENCES environments(environment_id),
  file_name TEXT NOT NULL,
  file_role TEXT NOT NULL,
  file_sha256 TEXT NOT NULL,
  size_bytes INTEGER NOT NULL,
  row_count INTEGER NOT NULL,
  column_count INTEGER NOT NULL,
  footer_rows_skipped INTEGER NOT NULL,
  columns_json TEXT NOT NULL,
  frame_uri TEXT,
  created_at TEXT NOT NULL
);

CREATE INDEX ix_opt_files_run ON optimization_input_files(run_id);

CREATE TABLE optimization_kpi_tables (
  kpi_table_id TEXT PRIMARY KEY,
  run_id TEXT NOT NULL REFERENCES runs(run_id),
  input_id TEXT NOT NULL REFERENCES optimization_inputs(input_id),
  environment_id TEXT NOT NULL REFERENCES environments(environment_id),
  objective TEXT,
  metric_count INTEGER NOT NULL,
  row_count INTEGER NOT NULL,
  view_uri TEXT,
  created_at TEXT NOT NULL
);

CREATE INDEX ix_opt_kpi_tables_run ON optimization_kpi_tables(run_id);

CREATE TABLE optimization_kpi_rows (
  kpi_row_id TEXT PRIMARY KEY,
  kpi_table_id TEXT NOT NULL REFERENCES optimization_kpi_tables(kpi_table_id),
  run_id TEXT NOT NULL REFERENCES runs(run_id),
  metric_key TEXT NOT NULL,
  dataframe_id TEXT REFERENCES optimization_input_files(dataframe_id),
  dimension_key TEXT NOT NULL,
  dimension_value TEXT NOT NULL,
  numerator REAL,
  denominator REAL,
  metric_value REAL,
  row_count INTEGER NOT NULL,
  is_default_all BOOLEAN NOT NULL,
  in_llm_view BOOLEAN NOT NULL
);

CREATE INDEX ix_opt_kpi_rows_table ON optimization_kpi_rows(kpi_table_id, metric_key);

CREATE TABLE optimization_metric_availability (
  availability_id TEXT PRIMARY KEY,
  kpi_table_id TEXT NOT NULL REFERENCES optimization_kpi_tables(kpi_table_id),
  run_id TEXT NOT NULL REFERENCES runs(run_id),
  metric_key TEXT NOT NULL,
  dataframe_id TEXT REFERENCES optimization_input_files(dataframe_id),
  status TEXT NOT NULL,
  missing_fields_json TEXT,
  suggested_for_objective BOOLEAN NOT NULL
);

CREATE INDEX ix_opt_avail_table ON optimization_metric_availability(kpi_table_id);
