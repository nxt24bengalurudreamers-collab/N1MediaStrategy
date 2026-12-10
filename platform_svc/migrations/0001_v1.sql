-- 0001_v1.sql : V1 demo schema (see doc/architecture/12_v1_demo_build_spec.md section 12)
-- Dialect-neutral: TEXT, INTEGER, REAL, BOOLEAN. JSON is stored as TEXT. Timestamps are ISO-8601 UTC text.
-- Statements are separated by ';' on their own line ends. Do not put ';' inside comments.

CREATE TABLE environments (
  environment_id TEXT PRIMARY KEY,
  display_name TEXT NOT NULL,
  client_name TEXT NOT NULL,
  status TEXT NOT NULL,
  created_at TEXT NOT NULL
);

CREATE TABLE users (
  user_id TEXT PRIMARY KEY,
  username TEXT NOT NULL UNIQUE,
  password_hash TEXT NOT NULL,
  role TEXT NOT NULL CHECK (role IN ('admin', 'end_user')),
  environment_id TEXT REFERENCES environments(environment_id),
  is_active BOOLEAN NOT NULL,
  created_at TEXT NOT NULL
);

CREATE TABLE sessions (
  token_hash TEXT PRIMARY KEY,
  user_id TEXT NOT NULL REFERENCES users(user_id),
  active_environment_id TEXT NOT NULL REFERENCES environments(environment_id),
  expires_at TEXT NOT NULL,
  created_at TEXT NOT NULL
);

CREATE TABLE uploads (
  upload_id TEXT PRIMARY KEY,
  environment_id TEXT NOT NULL REFERENCES environments(environment_id),
  use_case_id TEXT NOT NULL,
  service TEXT NOT NULL,
  filename TEXT NOT NULL,
  size_bytes INTEGER NOT NULL,
  sha256 TEXT NOT NULL,
  storage_uri TEXT NOT NULL,
  pii_status TEXT NOT NULL,
  pii_findings TEXT,
  uploaded_by TEXT NOT NULL REFERENCES users(user_id),
  created_at TEXT NOT NULL
);

CREATE INDEX ix_uploads_env_sha ON uploads(environment_id, sha256);

CREATE TABLE runs (
  run_id TEXT PRIMARY KEY,
  environment_id TEXT NOT NULL REFERENCES environments(environment_id),
  service TEXT NOT NULL,
  use_case_id TEXT NOT NULL,
  upload_id TEXT NOT NULL REFERENCES uploads(upload_id),
  trace_id TEXT NOT NULL,
  status TEXT NOT NULL,
  stage TEXT,
  current_version INTEGER NOT NULL,
  approval_status TEXT NOT NULL,
  error_code TEXT,
  error_message TEXT,
  provider_name TEXT,
  model TEXT,
  fallback BOOLEAN NOT NULL,
  stages_json TEXT NOT NULL,
  params_json TEXT,
  export_uri TEXT,
  created_by TEXT NOT NULL REFERENCES users(user_id),
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE INDEX ix_runs_env_created ON runs(environment_id, created_at);

CREATE TABLE plan_versions (
  plan_version_id TEXT PRIMARY KEY,
  run_id TEXT NOT NULL REFERENCES runs(run_id),
  environment_id TEXT NOT NULL REFERENCES environments(environment_id),
  version INTEGER NOT NULL,
  parent_version INTEGER,
  change_request TEXT,
  plan_uri TEXT NOT NULL,
  plan_sha256 TEXT NOT NULL,
  valid BOOLEAN NOT NULL,
  validation_json TEXT,
  created_at TEXT NOT NULL,
  UNIQUE (run_id, version)
);

CREATE TABLE chat_messages (
  message_id TEXT PRIMARY KEY,
  run_id TEXT NOT NULL REFERENCES runs(run_id),
  environment_id TEXT NOT NULL REFERENCES environments(environment_id),
  role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
  content TEXT NOT NULL,
  layers_json TEXT,
  plan_version INTEGER,
  regenerated BOOLEAN NOT NULL,
  created_by TEXT NOT NULL,
  created_at TEXT NOT NULL
);

CREATE TABLE reasoning_traces (
  trace_row_id TEXT PRIMARY KEY,
  run_id TEXT NOT NULL REFERENCES runs(run_id),
  environment_id TEXT NOT NULL REFERENCES environments(environment_id),
  plan_version INTEGER,
  layer TEXT NOT NULL CHECK (layer IN ('observed', 'analysed', 'proposed', 'justified')),
  payload_json TEXT NOT NULL,
  created_at TEXT NOT NULL
);

CREATE TABLE llm_calls (
  llm_call_id TEXT PRIMARY KEY,
  run_id TEXT REFERENCES runs(run_id),
  environment_id TEXT NOT NULL REFERENCES environments(environment_id),
  purpose TEXT NOT NULL,
  provider_name TEXT NOT NULL,
  model TEXT NOT NULL,
  prompt_version TEXT NOT NULL,
  prompt_sha256 TEXT NOT NULL,
  prompt_uri TEXT,
  response_uri TEXT,
  status TEXT NOT NULL,
  error_code TEXT,
  latency_ms INTEGER NOT NULL,
  input_chars INTEGER NOT NULL,
  output_chars INTEGER NOT NULL,
  fallback BOOLEAN NOT NULL,
  created_at TEXT NOT NULL
);

CREATE INDEX ix_llm_env_created ON llm_calls(environment_id, created_at);

CREATE TABLE approvals (
  approval_id TEXT PRIMARY KEY,
  run_id TEXT NOT NULL REFERENCES runs(run_id),
  environment_id TEXT NOT NULL REFERENCES environments(environment_id),
  plan_version INTEGER NOT NULL,
  decision TEXT NOT NULL CHECK (decision IN ('approved')),
  approved_by TEXT NOT NULL REFERENCES users(user_id),
  plan_sha256 TEXT NOT NULL,
  comment TEXT,
  approved_at TEXT NOT NULL
);

CREATE TABLE feedback_ratings (
  feedback_id TEXT PRIMARY KEY,
  run_id TEXT NOT NULL REFERENCES runs(run_id),
  environment_id TEXT NOT NULL REFERENCES environments(environment_id),
  rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
  reason_code TEXT,
  comment TEXT,
  created_by TEXT NOT NULL REFERENCES users(user_id),
  created_at TEXT NOT NULL
);

CREATE TABLE audit_events (
  event_id TEXT PRIMARY KEY,
  environment_id TEXT,
  actor_user_id TEXT REFERENCES users(user_id),
  action TEXT NOT NULL,
  entity_type TEXT NOT NULL,
  entity_id TEXT,
  request_id TEXT,
  detail_json TEXT,
  created_at TEXT NOT NULL
);

CREATE INDEX ix_audit_env_created ON audit_events(environment_id, created_at);
