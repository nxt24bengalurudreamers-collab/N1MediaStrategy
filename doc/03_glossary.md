# 03 — Glossary

Status: **Single source of domain terms.** Keep code names, API fields and UI labels consistent with this file. Source: Media Strategy & Optimization Playbook v2 and the glossary image.

## 1. Media and performance terms

| Term | Meaning | Formula / note |
|---|---|---|
| Impression | One time an ad is shown | — |
| Reach | Unique people exposed | — |
| Frequency | Average exposures per person | Impressions ÷ Unique reach |
| CPM | Cost per 1,000 impressions | Spend ÷ Impressions × 1,000 |
| vCPM | Cost per 1,000 viewable impressions | Spend ÷ Viewable impressions × 1,000 |
| CTR | Share of impressions that were clicked | Clicks ÷ Impressions |
| CPC | Cost per click | Spend ÷ Clicks |
| CVR | Share of clicks that converted | Conversions ÷ Clicks |
| CPA | Cost per conversion | Spend ÷ Conversions |
| ROAS | Revenue per unit of spend | Revenue ÷ Spend |
| VCR | Video completion rate | Completed views ÷ Starts |
| CPCV | Cost per completed view | Spend ÷ Completed views |
| Viewability | Share of measurable impressions that could be seen (MRC: 50% of pixels for 1 s display, 2 s video) | Viewable ÷ Measurable |
| IVT | Invalid traffic (bots, fraud) | Share of impressions flagged |
| Brand-unsafe | Impressions served next to unsafe content | Share of impressions flagged |
| Pacing % | Actual spend against expected spend to date | Actual ÷ (Budget × days elapsed ÷ flight days) |
| Required daily spend | Spend needed per remaining day to land the budget | Remaining budget ÷ remaining days |
| KPI index | Performance on one scale. 1.00 = on target | Lower-is-better KPIs: target ÷ actual. Higher-is-better KPIs: actual ÷ target |
| Weighted single KPI | One score per campaign or line item, combining KPI indices with weights from the brief | Σ (weight_k × KPI index_k), weights sum to 1. Proposal, see `decision_log.md` D-012 |
| Quadrant | Placement on pacing × performance | See section 3 |
| Learning phase | Time an algorithm needs after launch or edit | Playbook: about 50 events a week per ad set |
| Attribution window | Period after an impression or click in which a conversion counts | Set by the brief |
| Post-view conversion | Conversion after an impression without a click | Lower confidence |

## 2. Buying and platform terms

| Term | Meaning |
|---|---|
| Social | Buying attention inside platform apps (Meta, TikTok, Snapchat, LinkedIn, Pinterest). Platform auction, platform audiences |
| Search | Buying intent: a slot on search results (Google Ads, Microsoft Advertising). Keywords and match types |
| Programmatic | Buying individual impressions via exchanges (DV360, The Trade Desk, Amazon DSP). Open exchange, PMP, programmatic guaranteed |
| DSP | Demand-side platform used to buy programmatic media |
| SSP | Supply-side platform (exchange) selling publisher inventory |
| CM360 | Campaign Manager 360 (ad server). Floodlight is its conversion tag |
| IO | Insertion order: the signed contract, or DV360's budget container |
| Line item | DV360 unit that buys: targeting, bid, creative, budget |
| PMP / PG | Private marketplace deal / programmatic guaranteed |
| SDF | Structured Data File: bulk export of DV360 settings |
| CTV | Connected TV (streaming on a television) |
| Working media | Budget that buys media, after fees |
| Net vs gross | Whether budget includes agency, platform, data and verification fees |
| Flighting | Schedule of budget and activity over time (for example launch burst, sustain, final push) |
| Minimum viable spend | Lowest spend at which a channel's delivery and learning are reliable |

## 3. Four quadrants (pacing × performance)

| Quadrant | Pacing | Performance | Meaning | Default job |
|---|---|---|---|---|
| **Q1** | Good (90–110%) | Good (index ≥ 0.95) | Protect and scale | Scale in steps of 20% or less; watch frequency |
| **Q2** | Good | Low (index < 0.95) | Fix efficiency | Decompose CPM, CTR, CVR; fix creative, audience, bidding, supply |
| **Q3** | Low (< 90%) or over (> 110%) | Good | Unlock delivery | Broaden targeting, raise bids within brief, add inventory |
| **Q4** | Low or over | Low | Rebuild or reallocate | Check tracking and setup first; move budget to Q1 and Q3 (approved) |

Rules: a tracking break is not a quadrant (fix data first). A breached guardrail overrides a good KPI. Over-pacing is off-pace: re-pace first.

## 4. Guardrail defaults (from the CH031 IO workbook and playbook)

| Guardrail | Threshold | Applies to |
|---|---|---|
| Viewability (minimum) | ≥ 70% | Display, video, YouTube (not CTV) |
| IVT (maximum) | ≤ 2% | All line items |
| Brand-unsafe impressions (maximum) | ≤ 0.5% | All line items |
| Frequency cap | Per line item, per week (IO workbook) | Per line item |
| Pacing band | 90–110% | Per line item |
| Minimum data volume for a call | ≈ 30 conversions or ≈ INR 1,000 spend in the window (playbook uses $1,000; currency comes from the IO) | Per decision |
| Max budget change per step | 20% or less per ad set (playbook) | Optimization actions |

## 5. Terms used by the engine

| Term | Meaning |
|---|---|
| Strategy request | One planner request to build a plan from a brief |
| Strategy run | One execution of the strategy pipeline for a request |
| Optimization run | One execution of the optimization pipeline over a dataset version and window |
| Dataset version | One immutable upload of a set of campaign files, with checksums |
| Observed layer | What the engine saw in the data (with references) |
| Analysed layer | Calculations and comparisons performed |
| Proposed layer | The recommendation and its numbers |
| Justified layer | Why the proposal follows, with assumptions, confidence and risks |
| Assumption | A value not in the data, supplied by the brief, a default, or the model. Always labelled |
| Projected outcome | A forecast of what a proposal could deliver. Never mixed with observed values |
| Pushback | A reviewer's challenge to any layer of an output, with a reason code. Triggers a re-run of that step |
| Approval | A recorded decision by a human approver on a proposal |
| Feedback rating | Five-point rating on a run: very bad, bad, average, good, very good |
| Guardrail violation | A proposed or observed breach of a configured rule |
| Trace | The ordered record of the four layers, the model calls and the inputs for one run |
