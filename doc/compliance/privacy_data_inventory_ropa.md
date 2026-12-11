# Data inventory and record of processing (field level)

Status: Draft (added 2026-12-11)
Checklist items covered: PRV-01, PRV-02, PRV-12
Owner role: Privacy / DPO (with Data steward)

Regulatory references (GDPR Art. 30, 5(1)(c), 4(5)) are pointers, not legal advice.

Classes: **P** personal, **PS** pseudonymous, **BC** business confidential, **PUB** public or reference, **SYN** synthetic stand-in. Every input in V1 is synthetic; the class shows what the field would be with real client data.

Sources: headers read from `localOnly/general/inputs/CH031_DV360_Synthetic_Datasets/DS02_LumoraSkincare_UK_Conversion/*` (same set in every DS folder), `doc/data/08_dataset_contract_dv360.md`, `doc/data/data_dictionary_v1.md`, migrations `*/migrations/*.sql`.

## 1. Processing record (summary)

| Item | Entry |
|---|---|
| Processing | AI-assisted media strategy and in-flight optimization recommendations |
| Purpose | Propose channel and budget plans and budget/setting changes for client campaigns; record human approval |
| Data subjects | Agency staff (users); staff named in client change logs (left out). No consumers: delivery data is aggregated |
| Recipients | Agency planners of the same tenant; LLM provider (aggregates only, see `legal_subprocessor_register.md`) |
| Transfers | See `legal_data_residency_and_transfer_register.md` |
| Retention | Proposed in `privacy_retention_and_rights_procedure.md` (Q-022 open) |
| Security | `doc/governance/12_compliance_privacy_security.md` section 5 |
| Lawful basis | To record per source (PRV-13, outside this document's scope) |

## 2. Field inventory by input

"To LLM" = sent in a prompt in V1 (Agg = only as aggregates computed by code).

| Input | Fields | Class | Purpose | Stored | To LLM |
|---|---|---|---|---|---|
| Media brief `00_Media_Brief_IO.xlsx`, sheet IO Summary | Document, Dataset ID, Advertiser, Advertiser ID, Vertical, Market, Currency, Campaign, Campaign ID, Objective, flight dates and days, Total budget, Budget basis, data dates, stage, conversion counting, pacing and performance rules, Note | BC | Plan facts, budget constraint | Upload file; `strategy_brief_facts`; plan JSON | Strategy: cell-addressed text; Optimization: campaign facts |
| Brief, sheets Insertion Orders, Line Items, Guardrails | IO ID, name, budget, pacing; Line Item ID, name, IO ID, Type, budget, KPI, target, direction, frequency cap; guardrail, threshold, applies to | BC | Constraints, KPI index | Upload file; plan JSON | Yes |
| `00_SDF-InsertionOrders.csv` | Io Id, Campaign Id, **Name** (IO name), **Timestamp** (entity edit time), Status, type, pacing, frequency, KPI, budget fields | BC | Current settings | `optimization_input_files`; file copy | Selected fields only (allow-list `SDF_IO_FIELDS`) |
| `00_SDF-LineItems.csv` | Line Item Id, Io Id, Type, Subtype, **Name**, **Timestamp**, Status, dates, budget, pacing, frequency, bid strategy, Creative Assignments, **Geography Targeting - Include**, Viewability, Inventory Source, Private Deal, **Audience Targeting - Include**, Brand Safety, 3P Verification, fees, conversion fields | BC (targeting labels: see quasi-identifier review) | Current settings the model may change | same | Selected fields only (allow-list `SDF_LI_FIELDS`, `optimization_svc/src/optimization_svc/ingest/campaign_folder.py` lines 145-151) |
| `01_DV360_Standard_Daily_LineItem.csv` | Date, Partner (+ID), Advertiser (+ID), Currency, Campaign (+ID), IO (+ID), Line Item (+ID, Type), impressions, clicks, CTR, conversions, cost and fee columns, Active View, video metrics | BC | Pacing, KPI | Input file; KPI tables | Agg |
| `02_DV360_Creative.csv` | Date, IO, Line Item, Creative (+ID, size, type), delivery metrics | BC | Creative pivot | same | Agg (default pivot) |
| `03_DV360_Exchange_InventorySource.csv` | Date, Line Item, Exchange (+ID), Inventory Source (+ID), metrics | BC | Supply pivot | same | Agg if configured |
| `04_DV360_Device_Environment.csv` | Date, Line Item, Device Type, Environment, metrics | BC (aggregate quasi-identifier) | Device pivot | same | Agg (default pivot) |
| `05_DV360_Geography.csv` | Date, Line Item, Country, Region, metrics | BC (aggregate quasi-identifier) | Geo pivot | same | Agg (default pivot) |
| `06_DV360_Age_Gender.csv` | Date, Line Item, Age band, Gender, metrics | BC (aggregate demographic, PII-sensitive dimension per `08_...` section 2) | Demo pivot | same; `optimization_kpi_rows` | Not in default pivots (`OPTIMIZATION_DIMENSION_FILES`); Not verified for past runs |
| `07_DV360_TimeOfDay_InsertionOrder.csv` | Date, IO, Time of Day (hour), metrics | BC (aggregate) | Daypart | same | Agg if configured |
| `08_DV360_Video.csv`, `09_DV360_UniqueReach_Cumulative.csv`, `10_DV360_Floodlight_Activity.csv`, `11_3P_Verification_BrandSafety_IVT.csv` | Date, Line Item, video quartiles, reach and frequency, Floodlight activity name and conversions, brand safety and IVT counts and rates, Measured By | BC | KPI, guardrails | same | Agg |
| `12_DV360_Change_History.csv` | Date/Time (UTC), Entity Type, Entity ID, Entity Name, Field, Old Value, New Value, **Changed By** | **P** (Changed By holds staff e-mails: 152 values, all on the reserved domain `agency.example`) | Explain past changes | **Excluded at folder selection** (`uploads.pii_status = files_excluded`), never read | No |
| Strategy memory `strategy_svc/data/historical_memory_v1.xlsx` | campaign_id, company_name, brand_name, domain, subdomain, market, objective, dates, budget, currency, allocation matrix, KPIs, learnings | SYN (would be BC) | Benchmarks | Repository file | Matched rows |
| Optimization memory `optimization_memory` + seed CSV | memory_id, brand_name, company_name, domain, subdomain, market, objective, campaign, period, budget, pacing, KPI snapshot, situation, action, reasoning, outcome, verdict, **planner_notes**, **approved_by** | BC; planner_notes free text may hold P; approved_by is a username (P) | Learning from approved runs | DB table; seed CSV | Selected fields incl. `planner_notes`, not `approved_by` (`payload.py` lines 15-17) |
| Users | user_id, **username**, password_hash, role, environment_id, is_active | P (staff) | Access control | `users` | No |
| Sessions | token_hash, user_id, environment, expiry | PS | Sessions | `sessions` | No |
| Chat | content (free text), layers_json, created_by | P possible (free text, not scanned) | Plan refinement | `chat_messages` | Yes (recent history) |
| Audit | actor_user_id, action, entity, request_id, detail_json (login_failed stores the typed username) | P (staff) | Accountability | `audit_events` | No |
| Approvals, feedback | approved_by, comment, rating, comment | P (staff) | Approval record, quality | `approvals`, `feedback_ratings` | No |
| LLM artefacts | prompt and response files, prompt sha256 | BC | Reproducibility | `llm_calls` + files under `localOnly/<env>/...` | They are the prompts |

## 3. Data minimisation (PRV-02)

| Control | Type | Evidence |
|---|---|---|
| SDF settings sent to the model | **Allow-list** (`SDF_LI_FIELDS`, `SDF_IO_FIELDS`) | `campaign_folder.py` lines 145-151 |
| Pivot rows sent to the model | **Allow-list** of KPI keys | `optimization_svc/src/optimization_svc/services/payload.py` lines 24-28 |
| Memory fields sent to the model | **Allow-list** (`MEMORY_FIELDS`) | `payload.py` lines 15-17 |
| Dimension files and columns | Configured by env (`OPTIMIZATION_DIMENSION_FILES`, `OPTIMIZATION_DIMENSION_COLUMNS`) | `optimization_svc/.env.example` lines 55-56 |
| Files with identifiers | Excluded whole (deny by scan, not allow-list) | `platform_svc/src/platform_svc/services/pii.py` |
| Columns kept at ingest | **No allow-list**: every CSV column is stored (`optimization_input_files`, file copies) | `campaign_folder.py` `load_frames` |
| Strategy brief to the model | Whole cell-addressed workbook text (no field allow-list) | `strategy_svc/src/strategy_svc/services/payload.py` lines 1-4 |

## 4. Pseudonymisation keys (PRV-12)

No hashing of personal identifiers with a salt or key is used in V1. Hashes in use are content fingerprints (sha256 of files, plans, prompts) and the session token hash; none needs a secret salt. The SLM pipeline uses lineage HMACs (`doc/governance/18_slm_learning_anonymisation.md` section 2, T9); the salt is the env var `FT_LINEAGE_SALT` (`finetuningLangModel_svc/.env.example`), not yet in a secrets manager. Design rule for later: salt in Secrets Manager (`12_...` section 4.3).

## 5. Gaps and open actions

| # | Gap | Effect on status |
|---|---|---|
| 1 | Inventory not reviewed by DPO; lawful basis per source not recorded | PRV-01 Partially complete |
| 2 | "Unknown fields are not ingested" is not true: all CSV columns are stored | PRV-01 Partially complete |
| 3 | Allow-lists exist for LLM payload, not for ingest; strategy brief has none | PRV-02 Partially complete |
| 4 | Chat and `planner_notes` free text are not scanned and reach the model | Risk; see DPIA |
| 5 | SLM lineage salt `FT_LINEAGE_SALT` lives in a `.env` file, not a secrets manager; rotation not documented | PRV-12 Partially complete (not used by the V1 product) |

## Sign-off

| Role | Name | Date | Decision |
|---|---|---|---|
| Privacy / DPO | | | |
| Data steward | | | |
