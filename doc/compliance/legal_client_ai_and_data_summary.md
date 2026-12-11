# How AI and your data are used: client summary (draft)

Status: Draft (added 2026-12-11)
Checklist items covered: DOC-13, LEG-01 (support only)
Owner role: Account lead (with Legal and Privacy)

This note is for clients. Items in [brackets] are to be filled once Legal, Security and the cloud team decide them. It is not a contract; the MSA/SOW governs.

## What the tool does

The Media Strategy & Optimization Engine helps our planners:

1. **Plan:** read your media brief and propose a channel and budget split, insertion orders and line items.
2. **Optimize:** read your DV360 campaign reports and propose budget and setting changes for the rest of the flight.

Every proposal shows four parts: what the data showed (observed), the calculations (analysed), the recommendation (proposed) and the reasons, assumptions and risks (justified). Observed results and projected results are always shown apart.

## What data it uses

| Data | Example | Personal data? |
|---|---|---|
| Media brief | Budget, flight dates, insertion orders, line items, KPI targets | No |
| DV360 delivery reports | Impressions, spend, clicks, conversions by day, line item, creative, device, region, age band | No: totals across many users, not records of people |
| Platform settings files | Bid strategy, frequency cap, targeting settings | No |
| Change history | Which setting changed and when | The "Changed By" column holds staff e-mails; **this file is left out automatically** |
| Agency playbook and past campaign learnings | Rules, benchmarks | No |

Files are scanned on upload. A file with e-mail addresses, phone numbers or card numbers is blocked or left out, and the reason is recorded.

## What goes to the AI model

Only totals and ratios that our code computes (spend, pacing, KPI results), business names (advertiser, campaign, line item), the playbook and past learnings. No raw report rows and no personal data. The model is called with fixed settings (temperature 0), and every call is logged with the model name and a fingerprint of the prompt.

AI provider: [to be confirmed, for example the Dentsu GPT-compatible gateway or another approved provider]. Model region: [to be confirmed]. The provider does not train on your data and keeps prompts for no longer than [to be confirmed].

## Where data is kept

[Cloud provider and region to be confirmed.] Each client has its own environment; every record carries the client environment id and users only see their own client. Your data is not used for another client's recommendations [subject to contract terms].

## Who approves

The AI only proposes. A named planner reviews and approves the exact version of the plan. The approval is recorded with name, time and a fingerprint of the plan. Only then can the plan be exported.

## What the tool never does

- It never changes anything on DV360 or any other ad platform. People apply approved changes.
- It never sends personal data to the AI model.
- It never spends more than the budget in your brief. Budget checks are done by code, not by the AI.
- It never approves its own proposals.

## Records we keep

Uploads, plans, chat with the planner, AI call records and an audit trail of actions. Retention: [to be confirmed by Legal; proposal in `privacy_retention_and_rights_procedure.md`].

## Contact

[Account lead] · [Data protection officer]

---

### Evidence for reviewers (not for the client copy)

| Statement | Evidence |
|---|---|
| Four layers, observed vs projected | `doc/governance/19_optimization_v1_controls.md` section 2 |
| PII scan and exclusion | `platform_svc/src/platform_svc/services/pii.py`; `uploads.pii_status = files_excluded` for the change-history file (`doc/compliance/2026-12-11_evidence_db_and_code_checks.md`) |
| Aggregates only to the model | `optimization_svc/src/optimization_svc/services/payload.py` lines 1-5 |
| Temperature 0, call logging | `platform_svc/src/platform_svc/llm/*.py`; `llm_calls` table |
| Tenant isolation | `doc/governance/19_optimization_v1_controls.md` section 6; 0 tenant mismatches (evidence note) |
| Approval before export, plan hash | `platform_svc/src/platform_svc/services/plan_runs.py` lines 505-510; `approvals.plan_sha256` |
| No platform write client | `doc/governance/19_optimization_v1_controls.md` section 5 |

## Gaps and open actions

| # | Gap | Effect on status |
|---|---|---|
| 1 | Provider, region, retention and no-training terms not confirmed (Q-006, Q-007, Q-009, Q-061) | DOC-13 Partially complete |
| 2 | Cross-client use of learnings depends on contract (Q-084); seed memory is shared synthetic reference data | Confirm wording with Legal |
| 3 | No signed client clause allowing AI processing (LEG-01) | LEG-01 Incomplete; this note supports the conversation only |

## Sign-off

| Role | Name | Date | Decision |
|---|---|---|---|
| Legal | | | |
| Privacy / DPO | | | |
| Account lead | | | |
