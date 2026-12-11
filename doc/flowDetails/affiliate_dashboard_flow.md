# Affiliate Marketing Dashboard flow

Status: **Proposed.** Sample pipeline implemented in `valueAddition/affiliate_dashboard/`; UI tab and API are Planned.
Flowchart: [affiliate_dashboard_flow.drawio](affiliate_dashboard_flow.drawio). Design: [20_value_addition_utm_and_affiliate.md](../architecture/20_value_addition_utm_and_affiliate.md).

1. **Input.** Today: `affiliate_pipeline.py --report <csv> --terms <csv>`. Planned: upload in an "Affiliate Marketing" tab → `POST /api/v1/value-add/affiliate/analyse`.
2. **Rules.** Read `config/affiliate_rules.json` (`AFFILIATE_RULES_PATH`).
3. **Gates.** Missing required columns → exit `MISSING_COLUMNS`. PII-like columns are dropped and logged. Bad rows are dropped and logged. No usable rows → exit `NO_USABLE_ROWS`.
4. **Aggregate.** Join partner terms; totals per partner and per day.
5. **KPIs.** Conversion, AOV, EPC, reversal, new-customer share, ROAS, ROI, estimated incremental ROAS (assumption).
6. **Flags.** Risk: high reversal, conversion outlier, click spike, over-contract commission. Note: trend decline, low new customers.
7. **Tiers.** Pause → Review → Scale → Optimise → Maintain (first match).
8. **Proposals and projection.** Actions per tier and flag; projected cost saved, revenue at risk and ROAS before → after, kept separate from observed numbers.
9. **Outputs.** Insights JSON (five blocks), partner CSV, daily CSV, HTML dashboard in `AFFILIATE_OUTPUT_DIR`.
10. **Human step.** The account lead approves actions and applies them in the affiliate network. The pipeline never writes to the network.
