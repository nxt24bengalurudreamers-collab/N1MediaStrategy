# UTM Tracking Checker flow

Status: **Proposed.** Sample pipeline implemented in `valueAddition/utm_tracking_checker/`; UI tab and API are Planned.
Flowchart: [utm_tracking_checker_flow.drawio](utm_tracking_checker_flow.drawio). Design: [20_value_addition_utm_and_affiliate.md](../architecture/20_value_addition_utm_and_affiliate.md).

1. **Input.** Today: `utm_checker.py --input <csv>` or `--url <url> --platform <p>`. Planned: paste or upload in a "UTM Tracking Checker" tab → `POST /api/v1/value-add/utm/check`.
2. **Rules.** Read `config/naming_rules.json` (`UTM_RULES_PATH`).
3. **Gate.** No `destination_url` column → exit `NO_URL_COLUMN`.
4. **Per URL.** Parse; invalid → `URL_INVALID` (manual). Upgrade http, check domain, move tags out of `#`, normalise case, spaces and aliases, fuzzy-match unknown values, infer missing tags from the platform or campaign name, enforce platform consistency, campaign pattern and `utm_content` = ad name.
5. **Across URLs.** Duplicate rows, one campaign tagged several ways, two ads sharing `utm_content`.
6. **Score and status.** 100 − 25 per error − 8 per warning; pass / warn / fail.
7. **Four layers and outputs.** CSV, JSON summary, row details, HTML report in `UTM_OUTPUT_DIR`.
8. **Human step.** A planner reviews suggested URLs and updates the ad platform by hand. The checker never writes to a platform.
