# 20 — Value additions: UTM Tracking Checker and Affiliate Marketing Dashboard

Status: **Proposed (sample pipelines built, not wired).** Awaiting product-owner approval before any front-end or platform wiring (decisions D-098 to D-100, instruction I-66).

## 1. What and why

| | UTM Tracking Checker | Affiliate Marketing Dashboard |
|---|---|---|
| Question it answers | Are our ad links tagged correctly, and what is the fixed link? | Which affiliate partners bring sales, revenue and commission, and which ones to scale, fix or pause? |
| When | Before launch, during a campaign, when reports do not reconcile | During and after an affiliate campaign, client reporting |
| Input | CSV of destination URLs (or one pasted URL) + approved naming rules | Affiliate-network export (per partner per day) + partner contract terms |
| Output | Per-URL status, score, issues, suggested URL; tracking-health summary | Partner KPIs, tiers, flags, proposed actions, projected effect |
| Logic | Rule-based (deterministic + fuzzy match) | Rule-based (thresholds + assumption-labelled incrementality) |
| Folder | `valueAddition/utm_tracking_checker/` | `valueAddition/affiliate_dashboard/` |
| Flow | [utm_tracking_checker_flow](../flowDetails/utm_tracking_checker_flow.md) | [affiliate_dashboard_flow](../flowDetails/affiliate_dashboard_flow.md) |

Note: CTR, CPM and impression data alone cannot reveal UTM errors; the checker needs destination URLs. Standard Paid Search and Programmatic files do not carry affiliate transactions; the dashboard needs a separate affiliate export.

## 2. Isolation from the stable version

- Each sub-service is one Python file using the **standard library only**. No import from `platform_svc`, `strategy_svc`, `optimization_svc` or `frontend_svc`.
- No database, no LLM call, no network call. Reads its own `config/` and `sample_data/`, writes to its own `output/`.
- Not in the root `pytest.ini` test paths; its tests run on their own (section 7).
- Paths come from CLI flags or environment variables (`UTM_*`, `AFFILIATE_*`), never hard-coded thresholds: rules live in JSON config.

## 3. UTM Tracking Checker

**Checks (issue code → severity).** Error = breaks or splits attribution; warning = hygiene; info = advice.

| Code | Severity | Fix type |
|---|---|---|
| URL_INVALID, DOMAIN_NOT_APPROVED | error | manual |
| UTM_IN_FRAGMENT, CASE_MISMATCH, SPACES_OR_SYMBOLS, ALIAS_NOT_STANDARD | error | auto |
| MISSING_REQUIRED, DUPLICATE_PARAM, VALUE_NOT_APPROVED, PLATFORM_MISMATCH, CAMPAIGN_PATTERN, CAMPAIGN_INCONSISTENT | error | suggested (inferred) or manual |
| HTTP_NOT_HTTPS, CONTENT_MISSING | warning | auto |
| CAMPAIGN_NAME_DIFFERS, CONTENT_NOT_AD_NAME, CONTENT_COLLISION | warning | suggested |
| DUPLICATE_ROW, PLATFORM_UNKNOWN | info | none |

**Score** = 100 − 25 per error − 8 per warning (penalties in config). Status `fail` if any error, `warn` if any warning, else `pass`. **Tracking health** = mean score of unique ad URLs.

**Config** `config/naming_rules.json`: required and recommended tags, allowed sources and mediums, alias maps, per-platform expected source and medium with defaults, campaign regex, approved domains, fuzzy cutoff.

**Outputs** (`output/`): `utm_check_results.csv` (one row per URL), `utm_check_row_details.json`, `utm_check_summary.json` (four layers), `utm_check_report.html`.

**Sample result** (26 URLs, `sample_data/campaign_urls.csv`): health 72, 6 pass, 3 warn, 17 fail; 18 auto-fixable issues, 14 suggested fixes to confirm, 1 manual row (unapproved domain).

## 4. Affiliate Marketing Dashboard

**Input columns** (network export): `date, partner_id, partner_name, partner_type, clicks, orders, gross_revenue_inr, reversed_orders, reversed_revenue_inr, approved_revenue_inr, commission_inr, new_customer_orders`. Terms: `partner_id, contract_commission_rate, fixed_fee_inr, cookie_window_days`.

**KPIs per partner**: conversion rate, AOV, EPC, effective commission rate, reversal rate, new-customer share, CPA, ROAS = approved revenue ÷ (commission + fixed fee), ROI, revenue share, 7-day trend, and **estimated incremental ROAS** = ROAS × incrementality assumption by partner type (labelled as an assumption).

**Flags**: risk — `HIGH_REVERSAL`, `CR_OUTLIER` (≥ 3× median), `CLICK_SPIKE` (≥ 4× median clicks with low conversion), `COMMISSION_OVER_CONTRACT`; note — `TREND_DECLINE`, `LOW_NEW_CUSTOMERS` (coupon, cashback, loyalty).

**Tiers** (first match wins): Pause (≥ 2 risk flags or est. iROAS < 2.5) → Review (any risk flag) → Scale (est. iROAS ≥ 5, new customers ≥ 40 %, no flags) → Optimise (note flag or est. iROAS < 3.5) → Maintain.

**Outputs** (`output/`): `affiliate_insights.json` (observed, analysed, proposed, projected, justified), `affiliate_partner_summary.csv`, `affiliate_daily_trend.csv`, `affiliate_dashboard.html`.

**Sample result** (10 fictional partners, Nov 2026, synthetic): ₹1.36 Cr attributed revenue, ₹11.09 L commission, ROAS 11.0×; 3 Scale, 1 Maintain, 3 Optimise, 2 Review, 1 Pause; projected ROAS 11.0× → 12.3× if every action is approved (assumption-based). All five planted patterns are found (see the generator docstring).

## 5. Four-layer output (project rule)

Both services store every result as observed → analysed → proposed → justified. The affiliate service adds a separate **projected** block so observed performance and projected outcomes are never mixed. Assumptions are prefixed `ASSUMPTION:`; each summary states confidence, risks and what would change the answer.

## 6. Governance

- Nothing is written to any ad platform or affiliate network; a person applies every fix.
- Affiliate PII guard drops columns matching `pii_column_patterns` before any processing and records the dropped names (not values).
- Input file SHA-256, rules version and run time are in the observed layer for traceability.
- No LLM in this version. If an LLM narrative is added later, it goes through the existing adapter (`LLM_PROVIDER`), receives aggregated partner-level numbers only, and its text is the justified layer, never the numbers.

## 7. How to run

```
.venv\Scripts\python.exe valueAddition\utm_tracking_checker\src\utm_checker.py
.venv\Scripts\python.exe valueAddition\affiliate_dashboard\src\affiliate_pipeline.py
.venv\Scripts\python.exe -m pytest valueAddition\utm_tracking_checker\tests valueAddition\affiliate_dashboard\tests -q
```

## 8. Proposed wiring (after approval, not built)

| Item | Proposal |
|---|---|
| Front end | Two new top-bar tabs, "UTM Checker" and "Affiliate", behind `VITE_VALUE_ADD_ENABLED`. Existing tabs unchanged |
| API | `POST /api/v1/value-add/utm/check` and `POST /api/v1/value-add/affiliate/analyse` in `platform_svc`, calling the two modules unchanged. Error shape `{error:{code,message,request_id}}` |
| Persistence | One table `value_add_runs` (run id, environment id, service, input sha256, rules version, summary JSON, created by, created at) in `media_engine_v1`; audit event per run |
| Status badge | Optional tracking-status badge beside campaign reports (pitch idea), later |

## 9. Open questions

See `doc/questions/domain_expert_questions.csv` Q-089 to Q-092 (approved naming rules per client, incrementality values, affiliate network export format, whether to wire into the platform or keep for the presentation only).
