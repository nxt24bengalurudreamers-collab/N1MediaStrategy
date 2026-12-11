# Strategy service — media brief refinement (V1.2)

Status: **Accepted 2026-12-11 (owner instruction I-56), built in the same change.** Owner review of this document stays open. Flow: `doc/flowDetails/strategy_run_flow.md` and `.drawio`. Decisions D-060 to D-065. Supersedes the strategy plan body of `plan_json_contract_v1.md` (the envelope, versions, chat and approval engine are unchanged).

## 1. What the service does

A client sends a **media brief** (Excel, any number of worksheets). The strategy service:

1. **Extracts** every worksheet into one DataFrame and into cell-addressed text.
2. **Fetches context**: the whole **playbook** (text of every slide) and the **historical memory** rows of the same domain.
3. **Asks the model** once for a refined plan that combines the model's own knowledge, the playbook and the memory learnings.
4. **Checks in code** (sums, budget, cell addresses, counts) and saves plan version 1 (the AI proposal).
5. **Review and approval chat** (human in the loop): a Dentsu planner adds context, decisions or redirections. The model answers or regenerates the plan (new version).
6. On **approval**, writes one Excel workbook: the refined brief plus two sheets.

The story the output tells: client split → AI proposal (large change) → final after the planner's chat (small correction). Example: search 20 / social 20 / programmatic 60 → AI 25 / 35 / 40 → final 25 / 40 / 35.

## 2. Input and extractors

| Format | Extractor | Status |
|---|---|---|
| `.xlsx`, `.xlsm` | `strategy_svc/src/strategy_svc/ingest/extractors.py` `extract_excel`: one `pandas.DataFrame` per worksheet (index = Excel row number, columns = Excel column letters), plus a cell map and text | Implemented |
| `.pdf` | Text extraction to a sheet-like structure | Planned (V2) |
| Other | Run fails with `UNSUPPORTED_FORMAT` at `extracting_text` | Implemented |

Text given to the model, per worksheet:

```
### Sheet "Line Items" (5 rows x 9 columns)
R1: A1="Line Item ID" | B1="Line Item" | ... 
R2: A2=509195892 | B2="NWS_US_UF_CTV_Premium_PG" | ... | E2=71300 | ...
```

Cell addresses let the model name the exact cells it changes. Dates are ISO text. Empty cells are left out.

### Brief profile (code, before the model)

`strategy_svc/src/strategy_svc/ingest/profile.py` reads label/value pairs (a text cell and the next non-empty cell to its right, or below it):

| Field | Labels matched (case-insensitive) |
|---|---|
| `brand` | advertiser, brand, client |
| `domain` | vertical, industry, domain, sector, category |
| `subdomain` | sub-vertical, subdomain, sub-category, product category |
| `objective` | objective, campaign objective |
| `market`, `currency` | market, country; currency |
| `total_budget` | total budget, campaign budget, overall budget, budget total (first numeric value) |

`total_budget` and its cell (for example `IO Summary!B15`) are the budget every allocation must add to. If code finds no total, the model's `brief_profile.total_budget` is used only when the cell it names holds that number; otherwise the run ends `needs_review` with `BUDGET_NOT_FOUND`.

## 3. Context sources

### 3.1 Playbook

The whole playbook goes into the prompt. `STRATEGY_PLAYBOOK_FILE` (default `platform_svc/doc/Media_Strategy_and_Optimization_Playbook_v2.pptx`). A `.pptx` is read slide by slide (text of every shape, `Slide N:` headers) without extra packages; a `.md` or `.txt` file is read as is. About 34,000 characters for v2.

### 3.2 Historical memory table

File: `STRATEGY_MEMORY_FILE` (default `strategy_svc/data/historical_memory_v1.xlsx`, sheet `historical_memory`). Synthetic, 50 campaigns, built by `strategy_svc/tools/build_historical_memory.py` (seeded, reproducible). Planned: PostgreSQL table `strategy_historical_memory` with the same columns, owned by `strategy_svc`.

| Column | Type | Example |
|---|---|---|
| `campaign_id` (PK) | text | `HM-2025-014` |
| `company_name` | text | `Northbay Foods Inc.` |
| `brand_name` | text | `Crunchline Chips` |
| `domain` | text | `FMCG` |
| `subdomain` | text | `Snacks` |
| `market` | text | `US` |
| `objective` | text | `Awareness` |
| `start_date`, `end_date` | date | `2025-09-01`, `2025-10-15` |
| `duration_days` | integer | `45` |
| `total_budget`, `currency` | number, text | `310000`, `USD` |
| `allocation_matrix_pct` | JSON text | `{"search":{"awareness":4,"consideration":6,"conversion":5},"social":{...},"programmatic":{...}}` (9 numbers, sum 100) |
| `top_kpis` | text | `Reach; vCPM; Video completion rate` |
| `kpi_results` | text | `Reach 38.2M (target 35M); vCPM 6.90 USD (target 7.40); VCR 81% (target 75%)` |
| `learnings` | text, 5 to 10 lines | What went well and what did not |

Domains (subdomains): FMCG (Snacks, Beverages, Household care, Packaged food), Beauty (Skincare, Cosmetics, Haircare), Apparel (Running shoes, Sportswear, Fashion retail), Automotive (EV, SUV, Dealer network), Financial services (Home loans, Banking, Insurance, Fintech app), Telecom (Mobile plans, Broadband, Telecom app), Retail (Grocery retail, Department store, Home retail, Outdoor retail), Travel (Airline, Holiday packages, Hotels), Consumer electronics (Smartphones, Audio).

### 3.3 Memory fetch (first round: domain match)

`strategy_svc/src/strategy_svc/services/memory.py`:

1. Domains hit = memory domains whose `domain` or `subdomain` equals the brief `domain` (or `subdomain`), case-insensitive.
2. No hit: domains whose `domain` or `subdomain` word appears in the brief text (for example "Snacks" in the advertiser name).
3. Rows of the hit domains are ranked: same subdomain (or subdomain named in the brief) first, then the newest `end_date`. At most `STRATEGY_MEMORY_MAX_ROWS` (default 15).
4. No hit at all: no rows; the prompt says so and the plan says the answer relies on playbook and model knowledge.

The rows go into the prompt as a dynamic placeholder (`memory_campaigns`). The plan's observed layer lists the campaign ids used, and the match basis.

## 4. Model contract (`strategy_plan.v2` body)

Prompt: `strategy_svc/prompts/strategy_plan.md` (`strategy.v2`). The model returns one JSON object:

| Key | Content | Checked by code |
|---|---|---|
| `brief_profile` | brand, domain, subdomain, objective, market, currency, total_budget, total_budget_cell | total compared with the code value (warning if different) |
| `client_split` | `{search, social, programmatic, basis}` percentages the client asked for or that the brief implies | normalised to 100 |
| `matrix_pct` | `{search|social|programmatic: {awareness|consideration|conversion: pct}}` | 9 numbers ≥ 0, normalised to sum 100 (2 decimals, rounding on the largest cell) |
| `matrix_justification` | 15 texts, 3 to 6 sentences each: 9 cells (`search_awareness` ...) and 6 totals (`total_search`, `total_social`, `total_programmatic`, `total_awareness`, `total_consideration`, `total_conversion`) | all 15 present; warning when under 3 sentences |
| `line_items` | exactly 2 per insertion order (18): `io_key` (`search_awareness` ...), `name`, `geography`, `device`, `creative`, `share_of_io_pct`, `kpi`, `justification` (3 to 6 sentences) | 2 per IO; shares normalised to 100 inside each IO |
| `cell_changes` | `{sheet, cell, new_value, reasoning}` for brief cells whose value the AI changes (3 to 6 sentence reasoning) | sheet and cell exist and hold a value; the original value is read from the file; the total budget cell may not change (blocking) |
| `projections` | list of `{metric, value, basis}` | shown apart, labelled assumption-based |
| `layers.proposed` | `summary`, `highlights` (3 to 5) | present |
| `layers.justified` | `reasoning`, `assumptions`, `confidence` (low/medium/high), `risks`, `what_would_change`, `memory_campaigns_cited`, `playbook_slides_cited` | present |

**Code sets the money** (D-059 applies): budget cell = pct × total, rounded to 2 decimals, the rounding difference goes to the largest cell, so the 9 cells add to the total exactly. Line budget = IO budget × share; the second line takes the rounding.

Insertion order ids: `IO-<CHANNEL>-<STAGE>` (for example `IO-SEARCH-AWARENESS`). Line ids: `LI-<CHANNEL>-<STAGE>-<n>`.

## 5. Stored plan document (`strategy_plan.v2`)

Same envelope as plan.v1 so the run engine works unchanged: `plan_meta` (with `source_upload` uri), `budget` (`total`, `allocated`, `unallocated`, `within_budget`, `source_cell`), `channel_split` (channel totals, used by the approval preview), `layers` (four), `validation`. New parts: `campaign`, `split_journey` (`client`, `ai_initial`, `current`, `ai_initial_reasoning`, `current_reasoning`, `stage_reasoning`, `confidence_score`), `matrix` (`pct`, `budget`, row and column totals), `matrix_explanations` (15 rows), `insertion_orders` (9, each with 2 `line_items`), `refined_brief.cell_changes`, `memory` (match basis and campaigns), `projections`.

Four layers:

| Layer | Content |
|---|---|
| Observed | sheets read (name, rows, columns), brief profile with cell sources, memory campaign ids and match basis, playbook file and slide count |
| Analysed | client split, AI split, change in points per channel, row and column totals, budget per cell |
| Proposed | model summary and highlights |
| Justified | model reasoning, labelled assumptions, confidence, risks, what would change the answer, memory and playbook citations |

## 6. Review and approval chat

Prompt `strategy_svc/prompts/strategy_chat.md`. Payload: brief text, playbook, memory rows, current plan (matrix, justifications, line items, cell changes), last 10 messages, the planner's message. Response uses `chat_response_schema_v1.json`: `reply`, four `layers`, `regenerate_plan`, and `plan` (the full `strategy_plan.v2` body) when regenerating. A regenerated plan passes the same code checks and becomes the next version; `split_journey.ai_initial` stays the version-1 split.

## 7. Output workbook (after approval)

For a brief with N worksheets the workbook has N + 2 worksheets:

| Sheet | Content |
|---|---|
| 1 to N (same names) | The original sheets, same rows and cells. Changed cells hold the new value, a yellow fill and a cell comment with the original value. Two new columns right of the used range: `AI: original value` and `AI: why this changed` (3 to 6 sentences) on each changed row; header in row 1 |
| N + 1 `Insertion Order Matrix` | Run and approval header; split journey (client, AI, final); table 1 percentages 3×3 with row and column totals (sum 100); table 2 budget 3×3 with totals (sum = total budget); table of 15 elements (9 cells and 6 totals): element, %, budget, justification |
| N + 2 `Line Items` | 18 rows: line id, IO id, channel, funnel stage, name, geography, device, creative, share of IO %, budget, KPI, justification |

The writer reads the original upload from the object store (`plan_meta.source_upload.storage_uri`) and edits a copy with openpyxl, so formatting of the original cells is kept.

## 8. Checks and gates

| Check | Result |
|---|---|
| File type is an Excel workbook | else run `failed`, `UNSUPPORTED_FORMAT` |
| Total budget found | else `needs_review`, `BUDGET_NOT_FOUND` |
| Model output is JSON with all required keys | one repair retry, then `needs_review`, `LLM_INVALID_OUTPUT` |
| 9 matrix cells add to 100% and budgets to the total (after code normalisation) | blocking `BUDGET_EXCEEDED` if not |
| 2 line items per insertion order | missing: repair retry, then `needs_review` |
| Cell change names an existing sheet and a non-empty cell | dropped with a warning |
| Cell change touches the total budget cell | blocking `BUDGET_CHANGED` (the AI never changes the client budget) |
| Justifications 3 to 6 sentences | warning only |

## 9. Configuration (strategy_svc `.env`)

| Variable | Default | Use |
|---|---|---|
| `STRATEGY_PLAYBOOK_FILE` | `platform_svc/doc/Media_Strategy_and_Optimization_Playbook_v2.pptx` | Playbook given to the model |
| `STRATEGY_MEMORY_FILE` | `strategy_svc/data/historical_memory_v1.xlsx` | Historical memory table |
| `STRATEGY_MEMORY_MAX_ROWS` | `15` | Rows fetched per run |
| `STRATEGY_CHANNELS` | `search,social,programmatic` | Matrix rows |
| `STRATEGY_FUNNEL_STAGES` | `awareness,consideration,conversion` | Matrix columns |
| `STRATEGY_LINES_PER_IO` | `2` | Line items per insertion order |
| `LLM_TIMEOUT_SECONDS` | `180` for strategy | One answer is about 6,000 tokens |
| `LLM_MAX_OUTPUT_TOKENS` | `16000` for strategy | Room for the full plan |

## 10. Not in this version

- PDF and Word briefs (extractor registry has a slot).
- Semantic memory search (embedding match); V1 is a domain match.
- Writing the memory table back after a campaign ends (the learning loop, D-022).
