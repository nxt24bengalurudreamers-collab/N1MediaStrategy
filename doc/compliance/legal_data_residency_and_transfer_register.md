# Data residency and cross-border transfer register

Status: Draft (added 2026-12-11)
Checklist items covered: LEG-05, LEG-06, LEG-07, LEG-08
Owner role: Legal and privacy (with Cloud platform team)

Regulatory references (GDPR Ch. V, DPDP Act s.16, APPI Art. 28, PIPL, PDPL) are pointers, not legal advice.

## 1. Current state (V1 demo, 2026-12-11)

- All data is synthetic (CH031 pack, decision D-014). Markets in the pack: US, UK, JP, IN, AU, DE, FR, SG, CA, BR (`doc/data/08_dataset_contract_dv360.md` section 1). No real client data has been processed.
- One host: a local developer workstation. Database `localOnly/control.db` (SQLite, `DATABASE_URL` in `platform_svc/.env.example`); files under `localOnly/<environment>/<service>/input|output` (`platform_svc/src/platform_svc/common/store.py` line 41). Campaign folders are read from the shared folder `localOnly/general/inputs` (`CAMPAIGN_FOLDERS_ROOT`).
- Tenants: `nike`, `target` (`platform_svc/config/environments.json`). Only `nike` has runs (7), uploads (7) and LLM calls (13). `target` has none.
- Cloud region is not chosen: `REPLACE_WITH_REGION` in `deployment/infra/aws/envs/*.tfvars` and `deployment/infra/gcp/envs/*.tfvars` (Q-009).
- No data store records its region; `llm_calls` has no region column (`platform_svc/migrations/0001_v1.sql` lines 112-130).

## 2. Register per tenant and data store

Columns: origin = country of the client data; today = where it lives now; proposed = where it should live (to confirm); mechanism = lawful transfer basis if it leaves origin.

| Tenant | Data store | Origin | Today | Proposed region | Leaves origin? | Transfer mechanism |
|---|---|---|---|---|---|---|
| nike | Uploaded files (briefs, campaign folders) | None (synthetic) | Workstation `localOnly/nike/...` and shared `localOnly/general/inputs` | To confirm (Q-009) | Not applicable for synthetic | Not applicable |
| nike | Database (runs, plans, chat, approvals, audit) | None (synthetic) | Workstation `localOnly/control.db` | Same region as files | Not applicable | Not applicable |
| nike | Backups | None | None configured locally | AWS RDS 7-day backups (`deployment/infra/aws/data_stores.tf` line 85) or Cloud SQL backups + PITR (`deployment/infra/gcp/data_stores.tf` lines 43-45), same region | To confirm | To confirm |
| nike | Logs | None | Workstation stdout files `localOnly/*.log` | CloudWatch (30 days default, `deployment/infra/aws/variables.tf` lines 108-111) or Cloud Logging, same region | To confirm | To confirm |
| nike | LLM calls (prompt leaves the host) | None (synthetic) | OpenRouter, region not pinned; upstream `openai/gpt-4o-mini` | Pinned region per tenant (LEG-06) | Yes, if provider region differs from origin | To confirm (SCCs + TIA, adequacy, or contract consent) |
| nike | LLM prompt and response artefacts | None | Workstation `localOnly/nike/...` (26 files scanned clean, see evidence note) | Same region as files | Not applicable | Not applicable |
| target | All stores | None | No data yet | To confirm | To confirm | To confirm |
| Shared | Strategy memory `strategy_svc/data/historical_memory_v1.xlsx`, optimization memory seed `optimization_svc/data/optimization_memory_seed_v1.csv` | None (synthetic, D-061) | In the repository | With the images | Not applicable | Not applicable |

Evidence for "scanned clean": `doc/compliance/2026-12-11_evidence_db_and_code_checks.md`.

## 3. Template for a real client (copy one block per client)

| Field | Value |
|---|---|
| Client / tenant id | |
| Data origin country or region | |
| Contract location clause (MSA/SOW ref) | |
| Localisation law check done (LEG-08): India sectoral, China PIPL, Russia, Saudi PDPL, Indonesia, other | |
| Files region (bucket, prefix) | |
| Database region (instance) | |
| Backup region and retention | |
| Log region and retention | |
| LLM provider, model, endpoint region (pinned in env) | |
| Router restrictions (if OpenRouter or similar) | |
| Data leaves origin? (Yes/No, which store) | |
| Transfer mechanism (adequacy / SCCs + TIA / contract consent) and document ref | |
| Reviewed by, date | |

## 4. Gaps and open actions

| # | Gap | Effect on status |
|---|---|---|
| 1 | Cloud region not chosen; no region evidence for S3, Postgres, backups, logs | LEG-05 Incomplete |
| 2 | LLM region not pinned or recorded per tenant; OpenRouter routing unrestricted; Vertex defaults to `us-central1` | LEG-06 Incomplete |
| 3 | No SCCs, TIA or adequacy note on file | LEG-07 Incomplete (not needed while data is synthetic) |
| 4 | No per-country localisation check; template only | LEG-08 Incomplete |
| 5 | Campaign folders sit in a shared `general` folder, not a per-tenant folder; per-tenant residency cannot be shown for them | Move to per-tenant storage before real data (owner decision) |
| 6 | Workstation country not recorded | Record in this register |

## Sign-off

| Role | Name | Date | Decision |
|---|---|---|---|
| Legal | | | |
| Privacy / DPO | | | |
| Cloud platform owner | | | |
