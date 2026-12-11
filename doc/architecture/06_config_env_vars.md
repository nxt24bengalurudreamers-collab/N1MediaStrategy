# 06 — Configuration and Environment Variables

Status: **Proposal for Gate A.** Rule I-09: everything configurable is an environment variable. Each container has `deployement/env/<container>.env.example` (names only, no secret values). Real values come from local `.env` (not committed) or the cloud secret store.

Naming: `UPPER_SNAKE_CASE`. Prefix by container where it is container-specific (`STRATEGY_`, `OPT_`, `PLATFORM_`). Shared names have no prefix. Exception: `OpenRouter_APIkey` keeps the owner's spelling (D-051).

## 1. Shared (all containers)

| Variable | Example | Required | Purpose |
|---|---|---|---|
| `APP_ENV` | `local` / `dev` / `demo` / `prod` | yes | Environment label; drives safety checks |
| `LOG_LEVEL` | `INFO` | no | Logging level |
| `DATABASE_URL` | `postgresql+psycopg://user:***@host:5432/media_engine_v1` | yes | Database connection (secret in cloud) |
| `DB_SCHEMA` | `platform` / `strategy` / `optimization` | yes | Schema owned by this container |
| `AUTH_MODE` | `stub` / `oidc` | yes | `stub` allowed only when `APP_ENV` is `local` or `dev` |
| `OIDC_ISSUER_URL` | `<issuer>` | if `oidc` | Identity provider |
| `OIDC_AUDIENCE` | `<client id>` | if `oidc` | Expected audience |
| `STUB_USER_EMAIL` | `planner@example.com` | if `stub` | Local user identity |
| `CORS_ALLOWED_ORIGINS` | `http://localhost:3000` | no | Frontend origins |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | `<endpoint>` | no | Traces export (empty = off) |
| `METRICS_ENABLED` | `true` | no | Expose metrics endpoint |
| `OBJECT_STORE_ENDPOINT` | `http://minio:9000` | yes | S3-compatible endpoint |
| `OBJECT_STORE_BUCKET` | `media-engine-uploads` | yes | Bucket for dataset files |
| `OBJECT_STORE_ACCESS_KEY_REF` / `OBJECT_STORE_SECRET_KEY_REF` | secret names | yes (cloud) | Names of secrets, not values |

## 2. Service base URLs

| Variable | Example | Used by |
|---|---|---|
| `PLATFORM_SVC_BASE_URL` | `http://platform_svc:8000` | strategy, optimization, frontend (dev proxy) |
| `STRATEGY_SVC_BASE_URL` | `http://strategy_svc:8000` | platform, frontend |
| `OPTIMIZATION_SVC_BASE_URL` | `http://optimization_svc:8000` | platform, frontend |
| `FRONTEND_PUBLIC_URL` | `http://localhost:8080` | Links in emails and exports |

## 3. LLM (strategy_svc, optimization_svc, platform_svc)

| Variable | Example | Purpose |
|---|---|---|
| `LLM_PROVIDER` | `mock` | `bedrock`, `dentsu_gpt`, `gcp_vertex`, `openrouter`, `mock` (V1 set) |
| `LLM_MODEL` | `<model id>`; for `openrouter` a `<vendor>/<model>` slug | Model name for the provider |
| `LLM_BASE_URL` | `<endpoint>`; for `openrouter` `https://openrouter.ai/api/v1` | Provider endpoint. Set in `.env`, never in code |
| `LLM_API_KEY_REF` | `llm-api-key` | Secret name |
| `LLM_TIMEOUT_SECONDS` | `60` | Per call |
| `LLM_MAX_RETRIES` | `2` | Transient errors only |
| `LLM_MAX_OUTPUT_TOKENS` | `8000` | Output cap (V1 raised from 2000: a full plan body needs more; decision D-033) |
| `LLM_COST_PER_1K_INPUT` | `0` | For cost estimate |
| `LLM_COST_PER_1K_OUTPUT` | `0` | For cost estimate |
| `LLM_MOCK_MODE` | `true` | Deterministic responses; blocked in `prod` |
| `RUN_COST_CAP_USD` | `1.00` | Per-run stop threshold |
| `PROMPTS_DIR` | `./prompts` | Prompt files location |
| `PROMPT_VERSION_OVERRIDES` | `mix_propose=v1` | Optional pinning, comma-separated |

## 4. Business rules and thresholds (strategy_svc, optimization_svc, platform_svc)

These are defaults from the playbook and the CH031 IO workbook. The SME confirms each (CSV Q-013 to Q-016 and Q-021).

| Variable | Default | Meaning |
|---|---|---|
| `GUARDRAIL_VIEWABILITY_MIN` | `0.70` | Minimum viewability for display, video and YouTube |
| `GUARDRAIL_IVT_MAX` | `0.02` | Maximum invalid traffic share |
| `GUARDRAIL_BRAND_UNSAFE_MAX` | `0.005` | Maximum brand-unsafe share |
| `PACING_BAND_LOW` | `0.90` | Lower bound of on-pace |
| `PACING_BAND_HIGH` | `1.10` | Upper bound of on-pace |
| `KPI_INDEX_GOOD` | `0.95` | Index at or above which performance is good |
| `MIN_CONVERSIONS_FOR_CALL` | `30` | Volume floor for a decision |
| `MIN_SPEND_FOR_CALL` | `1000` | Spend floor in the account currency |
| `MAX_BUDGET_CHANGE_PCT_PER_STEP` | `0.20` | Largest allowed change per action |
| `LOOKBACK_DAYS_KPI` | `7` | Trailing window for KPI index |
| `LEARNING_EVENTS_PER_WEEK` | `50` | Learning-phase reference (informational) |
| `WEIGHTS_PRIMARY_KPI` | `0.6` | Weight of primary KPI in weighted single KPI |
| `WEIGHTS_SECONDARY_KPI` | `0.3` | Weight of secondary KPI |
| `WEIGHTS_GUARDRAIL_KPI` | `0.1` | Weight of guardrail health |
| `APPROVAL_MATRIX_JSON` | see below | Approval roles per change type |
| `ALLOWED_MARKETS` | `IN,US,UK` | Markets the engine accepts (country codes) |
| `ALLOWED_CURRENCIES` | `INR,USD,GBP` | Currency codes accepted |
| `UNSUPPORTED_CHANNELS` | `TikTok@IN` | Channel and market pairs not available (playbook) |

`APPROVAL_MATRIX_JSON` default (from the playbook, to confirm):

```json
[
  {"change": "budget_move", "max_amount": 25000, "approver_role": "campaign_manager"},
  {"change": "budget_move", "max_amount": 100000, "approver_role": "media_director"},
  {"change": "budget_move", "min_amount": 100000, "approver_role": "client_lead+media_director"},
  {"change": "add_or_remove_channel", "approver_role": "client_lead+media_director"},
  {"change": "bid_change", "min_pct": 0.20, "approver_role": "media_director"},
  {"change": "brand_safety_or_viewability", "approver_role": "media_director"},
  {"change": "tracking_or_measurement", "approver_role": "ad_ops_lead"}
]
```

## 5. Feature switches

| Variable | Default | Purpose |
|---|---|---|
| `FEATURE_PUSHBACK` | `true` | Enable pushback on every layer |
| `FEATURE_FEEDBACK` | `true` | Enable ratings |
| `FEATURE_EXPORT_XLSX` | `true` | Export final strategy plan and optimization plan as Excel (V1; whiteboard Flow 1 and Flow 2) |
| `FEATURE_EXPORT_PPTX` | `false` | Export one-page recommendation (V2) |
| `FEATURE_TIME_EVOLUTION_CHART` | `false` | Quadrant movement over time (V2) |
| `FEATURE_HISTORY_MEMORY` | `false` | Memory of historical runs (V2) |
| `FEATURE_WRITEBACK` | `false` | Write-back to ad platforms. **Must stay false in V1 and V2 unless approved** |
| `PII_SCAN_ON_UPLOAD` | `true` | Scan uploaded columns for identifiers |
| `PII_MIN_GROUP_SIZE` | `10` | Minimum group size for any aggregate shown to users |

## 6. Upload and file limits

| Variable | Default | Purpose |
|---|---|---|
| `UPLOAD_MAX_MB` | `50` | Per file |
| `UPLOAD_ALLOWED_EXTENSIONS` | `.xlsx,.csv,.docx,.pdf` | Allowed types. `.docx` and `.pdf` are client briefs only (text extraction by the brief extractor) |
| `UPLOAD_MAX_FILES_PER_VERSION` | `40` | Per dataset version |

## 7. Frontend (frontend_svc)

| Variable | Example | Purpose |
|---|---|---|
| `VITE_API_BASE_URL` (or equivalent) | `/api` | API prefix used by the browser |
| `VITE_APP_TITLE` | `Media Strategy & Optimization Engine` | Title |
| `VITE_FEATURE_FLAGS` | `pushback=true` | Front-end switches |

## 8. Start-up validation

Each container refuses to start when:

- a required variable is missing,
- `AUTH_MODE=stub` and `APP_ENV` is `prod`,
- `LLM_MOCK_MODE=true` and `APP_ENV` is `prod`,
- `FEATURE_WRITEBACK=true` without an approval record in config (V1 never allows it),
- a `*_REF` variable is set to a literal secret-looking value (for example a string beginning `sk-`).

The start-up log lists every variable name and whether it is set (values of secrets are never printed).

## V1 demo additions (2026-12-10)

The full V1 variable list, with defaults and the rule for each, is in `architecture/12_v1_demo_build_spec.md` section 13. Variables added in V1: `OBJECT_STORE_BASE_URI` (replaces the bucket and mode pair; a local path or `s3://bucket/prefix`), `LLM_FALLBACK_PROVIDER`, `LLM_API_VERSION`, `LLM_SERVICE_LINE`, `LLM_BRAND`, `LLM_PROJECT`, `AWS_REGION`, `OPENROUTER_SITE_URL`, `OPENROUTER_APP_TITLE`, `AUTH_PBKDF2_ITERATIONS`, `SESSION_TTL_HOURS`, `LOGIN_MAX_FAILURES`, `MAX_UPLOAD_MB`, `DEFAULT_WINDOW_DAYS`, `DEFAULT_HORIZON_DAYS`, `MAX_STEP_SIZE_PCT`, `PACING_BAND_LOW_PCT`, `PACING_BAND_HIGH_PCT`, `KPI_GOOD_INDEX`, `TRACKING_BREAK_MIN_CLICKS`, `DEMO_DATA_ROOT`, `USE_CASES_FILE`, `ENVIRONMENTS_FILE`, `SEED_USERS_FILE`, `CHANNEL_MIX_PRIORS_FILE`, and one `SEED_PASSWORD_*` per seeded user (secret, read from `.env`).

Rules that apply to every variable:

- Each container reads its own `.env`. `scripts/run_service.py` clears the template keys from the process first, so a machine-level `DATABASE_URL` is never used by the local runner. Each container's values are listed in `architecture/12_v1_demo_build_spec.md` section 16.
- Secrets are not written to any tracked file. `.env` is git-ignored. `.env.example` holds placeholders only.
- Tests set their own values and do not read the machine environment (`tests/conftest.py`).

## 9. OpenRouter variables (2026-12-11, D-058)

| Variable | Example | Purpose |
|---|---|---|
| `LLM_PROVIDER` | `openrouter` | Routes every LLM call of the service through the OpenRouter adapter |
| `LLM_FALLBACK_PROVIDER` | `none` | No silent fallback in the strategy and optimization services |
| `OPENROUTER_API_TYPE` | `openai` | OpenAI-compatible chat completions. Any other value is refused |
| `OPENROUTER_ENDPOINT` | `https://openrouter.ai/api/v1` | Base URL. Set in `.env`, never in code |
| `OPENROUTER_MODEL` | `openai/gpt-4o-mini` | Any OpenRouter model id. Falls back to `LLM_MODEL` |
| `OPENROUTER_API_KEY` | (secret) | The OpenRouter key. The older name `OpenRouter_APIkey` is still read as a fallback |
| `OPENROUTER_JSON_MODE` | `true` | Sends `response_format` `json_object` |
| `OPENROUTER_SITE_URL`, `OPENROUTER_APP_TITLE` | empty | Optional attribution headers |

The key is kept only in git-ignored `.env` files and in the cloud secret store. Templates (`.env.example`) hold blank values.

## 10. Strategy brief refinement variables (2026-12-11, D-060 to D-065)

Read by `strategy_svc` only. Design: `doc/data/strategy_brief_refinement_v1.md` section 9.

| Variable | Default | Purpose |
|---|---|---|
| `STRATEGY_PLAYBOOK_FILE` | `platform_svc/doc/Media_Strategy_and_Optimization_Playbook_v2.pptx` | Whole playbook given to the model (`.pptx`, `.md` or `.txt`) |
| `STRATEGY_MEMORY_FILE` | `strategy_svc/data/historical_memory_v1.xlsx` | Historical memory table (sheet `historical_memory`) |
| `STRATEGY_MEMORY_MAX_ROWS` | `15` | Most memory rows placed in one prompt |
| `STRATEGY_CHANNELS` | `search,social,programmatic` | Matrix rows |
| `STRATEGY_FUNNEL_STAGES` | `awareness,consideration,conversion` | Matrix columns |
| `STRATEGY_LINES_PER_IO` | `2` | Line items per insertion order |
| `LLM_TIMEOUT_SECONDS` | `180` (strategy `.env`) | One full plan answer takes one to two minutes |
| `LLM_MAX_OUTPUT_TOKENS` | `16000` (strategy `.env`) | Room for the full plan body |

ML timing forecast (`doc/architecture/21_ml_timing_forecast_v1.md` section 9), read by `strategy_svc` only:

| Variable | Default | Purpose |
|---|---|---|
| `ML_TIMING_ENABLED` | `true` | Switch the ML step off without a deploy |
| `ML_TIMING_DATA_FILE` | `strategy_svc/data/ml_timing_history_v1.csv` | Training history (synthetic in v1) |
| `ML_TIMING_MODEL_DIR` | `localOnly/strategy_svc/ml_models` | Saved model bundles |
| `ML_TIMING_MODELS` | `lightgbm,random_forest,neural_net` | Models in the ensemble |
| `ML_TIMING_SEED` | `42` | Seed for split, models and segment grid |
| `ML_TIMING_HOLDOUT_SHARE` | `0.2` | Holdout share for the model card |
| `ML_START_SHIFT_MAX_DAYS` | `14` | Largest start shift considered, either way |
| `ML_MIN_UPLIFT_PCT` | `2` | Smallest projected uplift that justifies a shift |
| `ML_SHIFT_PENALTY_PCT_PER_DAY` | `0.1` | Score cost per day of shift |
| `ML_SEGMENT_SAMPLES` | `48` | Segments per insertion order in the scoring grid |
| `ML_FORECAST_TIMEOUT_SECONDS` | `10` | Most a run waits for the forecast |

`CHANNEL_MIX_PRIORS_FILE` is no longer read by the strategy pipeline (the playbook and memory replace the priors).

## 11. Optimization v1 variables (2026-12-11, D-076 to D-084)

Read by `optimization_svc/src/optimization_svc/config.py` at every run. Details: `doc/data/optimization_v1_pipeline.md` section 9.

| Variable | Default | Purpose |
|---|---|---|
| `CAMPAIGN_FOLDERS_ROOT` | `localOnly/general/inputs` (local `.env`) | Folder of campaign folders (test pack: DS01 simplified). Folders without a media brief (for example `archive/`) are skipped |
| `OPTIMIZATION_DIMENSION_FILES` | `creative=*Creative*.csv,device=*Device*.csv,geography=*Geography*.csv` | Dimension → file glob |
| `OPTIMIZATION_DIMENSION_COLUMNS` | `creative=Creative\|Creative Size\|Creative Type,device=Device Type\|Environment,geography=Country\|Region` | Group-by columns per dimension |
| `OPTIMIZATION_LINE_ITEM_SOURCE` | `creative` | Dimension file for line pacing and KPIs |
| `OPTIMIZATION_SDF_IO_FILE` / `OPTIMIZATION_SDF_LI_FILE` | `*SDF-InsertionOrders*.csv` / `*SDF-LineItems*.csv` | SDF globs |
| `OPTIMIZATION_PIVOT_KPIS_FILE` | `optimization_svc/config/pivot_kpis_v1.json` | KPI formulas and brief KPI aliases |
| `OPTIMIZATION_TRAILING_DAYS` | `3` | Trailing window for KPI trend and run rate |
| `OPTIMIZATION_STAGE_KEYWORDS` | see config.py | Funnel stage keywords per insertion order name |
| `OPTIMIZATION_PLAYBOOK_FILE` / `OPTIMIZATION_PLAYBOOK_MAX_CHARS` | playbook `.pptx` / `60000` | Playbook and prompt cap |
| `OPTIMIZATION_MEMORY_SEED_FILE` / `OPTIMIZATION_MEMORY_MAX_ROWS` | `optimization_svc/data/optimization_memory_seed_v1.csv` / `8` | Memory seed, rows per prompt |
| `OPTIMIZATION_RESCALE_WARN_PCT` | `1` | Allocation gap tolerated before repair / reconcile warning |
| `OPTIMIZATION_SEVERE_KPI_INDEX` / `OPTIMIZATION_SEVERE_PACING_POINTS` | `0.85` / `15` | Code-signal thresholds |
| `OPTIMIZATION_REASONING_MIN_LINES` / `OPTIMIZATION_REASONING_MAX_LINES` | `5` / `10` | Reasoning length |

## 12. Domain SLM fine-tuning variables (2026-12-11, D-085 to D-090)

Container `finetuningLangModel_svc` (command line only in V1). The full list with defaults is in `doc/architecture/18_domain_slm_finetuning_v1.md` section 7 and `finetuningLangModel_svc/.env.example`. Secrets: `FT_LINEAGE_SALT`, `HF_TOKEN` (empty in the template). Gates: `FT_MIN_COMPANIES_PER_GROUP`, `FT_MIN_RECORDS_PER_GROUP`, `FT_REQUIRE_APPROVAL`, `FT_MIN_TRAIN_RECORDS`. Model: `FT_BASE_MODEL_KEY`.
