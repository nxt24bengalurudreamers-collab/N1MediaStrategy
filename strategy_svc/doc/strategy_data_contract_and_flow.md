# Strategy data contract and data flow (V1 demo)

Status: Draft (added 2026-12-11)
Checklist items covered: DOC-04 (support), PRV-05 (support), DGV-04 (support)
Owner role: Strategy developer (facts), data protection lead (privacy notes)

Field-level dictionary: `doc/data/data_dictionary_v1.md` section 3. Design: `doc/data/strategy_brief_refinement_v1.md`. Flow chart: `doc/flowDetails/strategy_run_flow.md` (and `.drawio`).

## 1. Input contract: the media brief

| Rule | Value | Enforced by |
|---|---|---|
| File types | `.xlsx`, `.xlsm` (per use case `accepts`) | `platform_svc/config/demo_use_cases.json`; `routes_platform.py` upload; `ingest/extractors.py` |
| Size | 1 byte to `MAX_UPLOAD_MB` (default 25 MB) | `routes_platform.py` |
| Personal data | No emails, phone numbers, Luhn-valid card numbers, or filled identifier columns (email, phone, name, passport, date of birth, home address, postcode and similar) | `platform_svc/src/platform_svc/services/pii.py` |
| Layout | Any layout. At least one non-empty cell | `extractors.extract_excel` (`BRIEF_INVALID`) |
| Total budget | Must be found by label ("Total budget" and similar) or by the cell the model names, checked against the file | `ingest/profile.py`, `pipeline.resolve_total` (`BUDGET_NOT_FOUND`) |
| File name | Must not contain `_answer_key` | `ANSWER_KEY_FILE_REJECTED` |

### Sheets to DataFrames (`strategy_svc/src/strategy_svc/ingest/extractors.py`)

- Each worksheet becomes one pandas DataFrame: index = Excel row number, columns = Excel column letters. Values are read with formulas evaluated (`data_only=True`); dates become ISO text; strings are trimmed.
- A cell map (`"B15" -> value`, non-empty only) is kept per sheet for exact cell references.
- Text for the model: `### Sheet "<name>" (<rows> rows x <cols> columns)` then one line per row, `R<row>: <col><row>=<value> | ...`.
- Code reads a **brief profile**: advertiser or brand, domain, subdomain, market, objective, currency, total budget, each with its source cell (`ingest/profile.py`). One row is saved in `strategy_brief_facts`.

## 2. What is sent to the LLM

| Payload (`services/payload.py`) | Fields |
|---|---|
| Plan (`strategy_plan`) | `matrix_definition` (channels, stages, IO keys, lines per IO), `brief_file` (file name), `brief_profile_read_by_code`, `brief_profile_cells`, `total_budget`, **`media_brief_text` (every non-empty cell of every sheet)**, `playbook.text`, `historical_memory` (match basis, domains, code benchmark, campaigns: id, company, brand, domain, subdomain, market, objective, dates, budget, currency, allocation, KPIs, results, learnings), `output_contract` |
| Line items (`strategy_line_items`) | Brief profile, total, brief text, insertion orders with share, budget and reason, slots to fill, plan summary, playbook, memory subset |
| Refined brief (`strategy_brief_changes`) | Brief profile, total and its cell, brief text, client and plan split, plan budgets and matrix, plan reasoning, memory subset |
| Chat (`strategy_chat`) | Everything in the plan payload, plus `current_plan` (split, matrix, justifications, line items, cell changes, projections, proposed and justified layers), last 10 chat messages, the new message |

Not sent: user names, user ids, passwords, environment names other than in file content, audit data.

## 3. What is stored, and where

Object store root `OBJECT_STORE_BASE_URI` (local: `localOnly/`); keys `<environment_id>/strategy/<input|output>/...` (`platform_svc/src/platform_svc/common/store.py`). Database `DATABASE_URL` (local: SQLite `localOnly/control.db`).

| Data | Store | Written when | Contains personal data? |
|---|---|---|---|
| Original brief file | `<env>/strategy/input/<upload_id>/<file>` | Upload passes the scan | Should not (scan) |
| Upload record | `uploads` (sha256, size, `pii_status`, `pii_findings`, uploader id) | Every upload, also blocked ones | Findings hold column names and counts, not values |
| Run and stages | `runs` (`params_json.reference`: profile, sheet summary, memory, playbook meta) | Run start and each stage | No |
| Brief facts | `strategy_brief_facts` | After extraction | No (brand and market) |
| LLM prompt and response | `<env>/strategy/output/<run_id>/llm/<call>_prompt.txt` and `_response.txt`; row in `llm_calls` (provider, model, prompt version, prompt hash, status, latency, fallback) | Every call | Holds the **full brief text** |
| Plan versions | `<env>/strategy/output/<run_id>/plan_v<n>.json`; `plan_versions` (hash, valid, validation) | Each version | No |
| Four layers | `reasoning_traces` (4 rows per version) | Each version | No |
| Chat | `chat_messages` (raw text, layers) | Each turn | **Raw planner text; not scanned** |
| Approval | `approvals` (approver id, version, `plan_sha256`, time) | Approve | User id |
| Export | `<env>/strategy/output/<run_id>/final_plan_<run_id>.xlsx` | Approve | Approver username in the sheet |
| Audit | `audit_events` | Every key action | User ids; chat logged by length only |
| Feedback | `feedback_ratings` | After approval | Optional free-text comment |

## 4. What is exported

`strategy_final_plan_<run_id>.xlsx`: the original sheets with changed cells (new value, yellow fill, comment with the original value) and two reasoning columns; "AI Insertion Order Matrix" with approval details and "Why this plan (four layers)"; "AI Line Items" with justification per line (`strategy_svc/src/strategy_svc/export/excel.py`). Download only after approval (`APPROVAL_REQUIRED`), audited `export_downloaded`.

## 5. Data-flow summary with privacy notes

| # | From | To | Data | Privacy note |
|---|---|---|---|---|
| 1 | Planner browser | platform_svc `/uploads` | Brief file | Scan blocks identifiers before storage; blocked files are not stored |
| 2 | platform_svc | Object store, `uploads` | File, hash, findings | Tenant folder per environment |
| 3 | strategy_svc | Object store (read) | Brief bytes | Same tenant only (`environment_id` check) |
| 4 | strategy_svc | LLM provider (OpenRouter, Dentsu gateway, Bedrock, Vertex or mock) | Brief text, playbook, memory, plan, chat | **Leaves the Dentsu boundary** for external providers. Provider terms not on file (LEG-04) |
| 5 | strategy_svc | Object store, DB | Prompts, responses, versions, layers | Full brief text kept with no retention limit |
| 6 | Planner | strategy_svc chat | Free text | Not scanned; planners told not to enter personal data (`frontend_svc/doc/user_guide_planner.md`) |
| 7 | strategy_svc | Planner browser | Excel export | After human approval only |

## Gaps and open actions

1. `.xlsm` content is likely not PII-scanned (`_tabular_for_scan` handles `.xlsx` only). Confirm by test. Owner: platform developer.
2. Chat text is not scanned before the LLM call. Owner: platform developer.
3. No retention period or deletion job for prompts, responses, uploads and chat (PRV retention). Owner: data protection lead.
4. No field-level type and unit contract for briefs: any layout is accepted, so units are not checked (DGV-04 Partial for strategy).
5. Provider data-use terms to be filed (LEG-04).
