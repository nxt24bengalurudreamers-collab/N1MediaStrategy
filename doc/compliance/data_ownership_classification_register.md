# Data ownership and classification register

Status: Draft (added 2026-12-11)
Checklist items covered: DGV-01, DGV-02, DGV-14
Owner role: Data governance lead (with Account leads per client)

Reference: ISO 27001 A.5.12 (pointer only).

## 1. Classification scheme (proposed)

| Label | Meaning | Examples | Handling |
|---|---|---|---|
| Public | Can be shared outside the company | Published product notices | None |
| Internal | Company staff only; no client or personal data | Prompts, KPI catalogue, design docs, synthetic pack | Company storage |
| Confidential | Client business data or approved outputs | Briefs, DV360 reports, plans, exports, memory rows, LLM artefacts | Tenant-scoped; approved storage; labelled "Confidential - client" on exports |
| Restricted | Personal data, credentials, security records | Users, sessions, audit events, chat, approvals, secrets | Least access; admin only; never to LLM |

Today **no label is applied** in code, files, tables or exports (grep of `optimization_svc/src/optimization_svc/export/excel.py`, `strategy_svc/src/strategy_svc/export/excel.py`, `platform_svc/src/platform_svc/services/plan_export.py` for "Confidential" or "classification": no hits).

## 2. Ownership per tenant

Data owner = client side; data steward = Dentsu side. Names left blank for the product owner and account leads to fill.

| Tenant (`environment_id`) | Data owner (client) | Data steward (Dentsu) | Data in system today |
|---|---|---|---|
| `nike` | | | Synthetic only: 7 uploads, 7 runs, 1 approval |
| `target` | | | None |
| Shared reference (no tenant) | Not applicable | | Synthetic memory seeds, playbook, KPI catalogue, prompts |

## 3. Datasets, tables and exports: owner role and proposed label

| Asset | Location | Owner role | Steward role | Proposed label | Tenant scoped? |
|---|---|---|---|---|---|
| Media brief uploads | Object store `<env>/strategy/input/...`; `uploads` | Client data owner | Planner lead | Confidential | Yes |
| Campaign folders (DV360 CSVs, SDF, brief) | `localOnly/general/inputs/...` via `CAMPAIGN_FOLDERS_ROOT` | Client data owner | Ad-ops lead | Confidential | **No (shared folder today)** |
| Change-history file (`12_...`) | Same folder; excluded at selection | Client data owner | Ad-ops lead | Restricted (holds e-mails) | No |
| Input file register and KPI tables | `optimization_inputs`, `optimization_input_files`, `optimization_kpi_tables`, `optimization_kpi_rows`, `optimization_metric_availability`, `optimization_run_summary`, `strategy_brief_facts` | Client data owner | Data steward | Confidential | Yes |
| Plans and reasoning | `plan_versions`, `reasoning_traces`, `runs` | Dentsu (output); client owns inputs (LEG-09 open) | Planner lead | Confidential | Yes |
| Excel exports | `strategy_final_plan_run_*.xlsx`, `optimization` export files | Same as plans | Planner lead | Confidential | Yes (by run) |
| LLM call records and artefacts | `llm_calls`; prompt and response files | Dentsu | AI ops | Confidential | Yes |
| Chat | `chat_messages` | Dentsu | Planner lead | Restricted | Yes |
| Approvals | `approvals` | Dentsu | Governance officer | Restricted | Yes |
| Audit and trace | `audit_events`, `trace_links` | Dentsu | Governance officer | Restricted | Yes (login_failed rows have no tenant) |
| Users and sessions | `users`, `sessions` | Dentsu | Platform admin | Restricted | Users per tenant; global admin |
| Feedback | `feedback_ratings` | Dentsu | Product owner | Internal | Yes |
| Optimization memory: seed rows | `optimization_svc/data/optimization_memory_seed_v1.csv`; `optimization_memory` (`source = synthetic_seed`) | Dentsu | Data steward | Internal (synthetic) | No (shared reference) |
| Optimization memory: pipeline rows | `optimization_memory` (`source = pipeline`) | Client data owner | Data steward | Confidential | Yes |
| Strategy memory | `strategy_svc/data/historical_memory_v1.xlsx` | Dentsu | Data steward | Internal (synthetic) | No |
| Playbook, KPI catalogue, priors, prompts, config | See `data_reference_data_register.md` | Dentsu | Media director / AI ops | Internal | No |
| Synthetic pack and answer key | `doc/data/CH031_DV360_Synthetic_Datasets.zip`; `_answer_key` | Challenge organiser | QA lead | Internal | No |
| Secrets | `.env` files (git-ignored); cloud secret stores | Dentsu | Platform admin | Restricted | Not applicable |

## 4. Data catalogue (DGV-14)

No enterprise data catalogue entry exists. Candidate entries: the tables in section 3 (from `*/migrations/*.sql` and `doc/data/07_data_model_erd.md`), the field definitions in `doc/data/data_dictionary_v1.md`, and the inventory in `privacy_data_inventory_ropa.md`. Catalogue tool and owner are not known.

## 5. Gaps and open actions

| # | Gap | Effect on status |
|---|---|---|
| 1 | Owner and steward names blank for every tenant and dataset | DGV-01 Partially complete (roles proposed) |
| 2 | Labels proposed but not applied to files, tables or exports | DGV-02 Partially complete |
| 3 | No enterprise catalogue entry | DGV-14 Incomplete |
| 4 | Campaign folders are not tenant-scoped (shared `general` folder) | Owner decision before real data |

## Sign-off

| Role | Name | Date | Decision |
|---|---|---|---|
| Data governance lead | | | |
| Account lead (Nike) | | | |
| Account lead (Target) | | | |
