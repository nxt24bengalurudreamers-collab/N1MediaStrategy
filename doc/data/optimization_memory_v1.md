# Historical optimization memory v1

Status: **Accepted 2026-12-11 (I-59, decision D-079).** Implemented: `optimization_svc/src/optimization_svc/services/memory.py`, migration `optimization_svc/migrations/0003_optimization_v1_memory.sql`, seed generator `optimization_svc/tools/build_optimization_memory.py`, seed `optimization_svc/data/optimization_memory_seed_v1.csv`. Flow: `doc/flowDetails/optimization_v1_review_memory_flow.md`.

## 1. Purpose

The optimization memory says, for past campaigns: **when the KPIs were so, for this reason, this action was taken, and this is what happened.** The model reads the rows of the same domain before it proposes (reasoning must cite at least one by `memory_id`), and every approved optimization run adds one row, so the memory grows with real decisions. It is separate from the strategy memory (`strategy_svc/data/historical_memory_v1.xlsx`), which holds whole-campaign allocation matrices.

## 2. Table `optimization_memory` (database `media_engine_v1`; owner `optimization_svc`)

| Column | Type | Null | Meaning |
|---|---|---|---|
| `memory_id` | TEXT | PK | `OM-SEED-001`..`050` for seed rows; `om_<hex>` for pipeline rows |
| `source` | TEXT | no | `synthetic_seed` or `pipeline` |
| `environment_id` | TEXT | yes | Tenant of a pipeline row (null for seed rows, which are shared reference data) |
| `run_id`, `approval_id`, `plan_version` | TEXT, TEXT, INTEGER | yes | The approved run, approval and version a pipeline row came from |
| `brand_name`, `company_name` | TEXT | brand no | Advertiser / brand |
| `domain`, `subdomain` | TEXT | domain no | Vertical (for example `FMCG`) and subdomain (`Snacks`); the fetch key |
| `market`, `objective`, `channel` | TEXT | channel no | Market code, campaign objective, `programmatic` in v1 |
| `campaign_name`, `period_start`, `period_end`, `flight_days` | TEXT, TEXT, TEXT, INTEGER | yes | Campaign and flight |
| `checkpoint_day`, `checkpoint_label` | INTEGER, TEXT | yes | When the memory was taken, for example `10`, `day 10 of 30` |
| `total_budget`, `currency`, `spend_to_date`, `pacing_pct` | REAL, TEXT, REAL, REAL | yes | Budget position at the checkpoint |
| `kpi_snapshot_json` | TEXT (JSON) | no | List of `{line_item or line_type, kpi, target, actual, index, pacing_pct}` |
| `situation` | TEXT | no | What the data showed (verbose) |
| `action_taken` | TEXT | no | What was done (budget moves, settings, dimension actions) |
| `reasoning` | TEXT | no | Why (verbose, the reasoning lines) |
| `outcome` | TEXT | yes | What happened next (seed rows filled; pipeline rows null until outcome tracking, V2) |
| `planner_notes` | TEXT | yes | The planner's chat messages and approval comment (real-time client context) |
| `verdict_level` | TEXT | no | `very_necessary`, `can_optimize`, `no_need` |
| `approved_by` | TEXT | yes | Username that approved |
| `created_at` | TEXT | no | ISO-8601 UTC |

Indexes: `ix_opt_memory_domain (domain, subdomain)`, `ix_opt_memory_run (run_id)`.

## 3. Seed (50 synthetic rows)

`build_optimization_memory.py` is deterministic (fixed random seed). 50 fictional brands across FMCG (10), Beauty (5), Automotive (4), Financial services (6), Travel (4), Telecom (4), Retail (6), Energy (2), Entertainment (3), Consumer electronics (3), Real estate (1), Pet care (2). Each row is one of 16 programmatic archetypes chosen by objective (upper funnel: display viewability fix, CTV under-delivery, YouTube CPV high, video creative fatigue, geography CPM gap, tablet viewability, on-track hold, frequency too high, early over-pacing; mid funnel adds open-web CPCV scale; lower funnel: prospecting CPA high, tracking break, retargeting scale, geography CPA gap, display creative fatigue, desktop CPA). Verdict mix: 31 `can_optimize`, 13 `very_necessary`, 6 `no_need`. The table is seeded the first time it has no seed rows (`ensure_seeded`, called by the pipeline, the approval hook and `GET /memory`).

## 4. Fetch (first round: domain match)

1. Rows whose `domain` or `subdomain` equals the brief `Vertical` (or `Domain`/`Subdomain` labels) — case and punctuation ignored.
2. No hit: rows whose domain or subdomain words appear in the brief text (advertiser, vertical, campaign name, objective).
3. Rank: same subdomain (also when the subdomain word is in the brief text, for example "Snacks" in "Northwind Snacks"), same objective, nearest `checkpoint_day`, pipeline rows before seed rows, newest first. Keep `OPTIMIZATION_MEMORY_MAX_ROWS` (8).
4. Each fetched row: `trace_links` (`run` → `used_memory` → `optimization_memory`); rows the reasoning cites: (`plan_version` → `cites_memory`). Unknown or missing citations are warnings.

DS01 (vertical FMCG, "Snacks" in the name): 8 FMCG rows, Snacks first.

## 5. Write (one row per approval)

`on_approved` (optimization routes) → `memory.add_from_run`: brand, domain (vertical), subdomain, market, objective, flight, checkpoint day (days elapsed), budget position, KPI snapshot per line, situation (budget position + first summary lines), action (verdict headline + every budget move of 0.05% or more + dimension actions), reasoning (all lines), planner notes (chat messages + approval comment), verdict, approver. Links `approval` → `added_memory` → `optimization_memory`; audit `memory_row_added`. Visible through `GET /api/optimization/v1/runs/{run_id}/memory` (`added`) and `GET /api/optimization/v1/memory`.

## 6. Privacy and governance

No personal data: brand, aggregated KPIs and planner text only (planner messages pass the platform chat limits; planners are told not to paste personal data — Q-080 proposes a PII scan of chat text before it is stored in memory). Tenant isolation: seed rows are shared (fictional); pipeline rows are read only by their own environment, both in the API and in the prompt fetch (`fetch_similar(..., environment_id)`). Q-081 asks whether anonymised cross-client learning should ever be allowed; until the owner says yes, it is not.
