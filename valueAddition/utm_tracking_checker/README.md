# Smart UTM Tracking Checker (sample sub-service)

Checks whether ad destination URLs carry correct UTM tags and suggests the fixed URL. Rule-based; no LLM, database or network.

- **Input**: `sample_data/campaign_urls.csv` (`row_id, platform, campaign_name, ad_group, ad_name, destination_url`) or one URL with `--url`.
- **Rules**: `config/naming_rules.json` (allowed values, aliases, platform defaults, campaign pattern, approved domains).
- **Output** (`output/`): `utm_check_results.csv`, `utm_check_summary.json` (observed, analysed, proposed, justified), `utm_check_row_details.json`, `utm_check_report.html`.

```
python src/utm_checker.py
python src/utm_checker.py --url "https://www.northwindsnacks.com/?utm_source=Google&utm_medium=CPC" --platform "Google Ads" --campaign-name northwind_us_awareness_202612 --ad-name rsa_brand_03
```

Environment variables: `UTM_RULES_PATH`, `UTM_INPUT_PATH`, `UTM_OUTPUT_DIR`. Design and flow: `doc/architecture/20_value_addition_utm_and_affiliate.md`, `doc/flowDetails/utm_tracking_checker_flow.drawio`.
