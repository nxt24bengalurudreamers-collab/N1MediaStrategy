# Value additions (standalone, not wired)

Two sub-services from the team-lead pitch (`UTM_and_Affiliate_Features_Team_Lead_Pitch 1.pdf`). Each runs on its own and does not import or change any of the four stable containers.

| Folder | What it does | Open the sample output |
|---|---|---|
| `utm_tracking_checker/` | Checks ad destination URLs against approved UTM naming rules, flags errors, suggests a fixed URL | `utm_tracking_checker/output/utm_check_report.html` |
| `affiliate_dashboard/` | Turns an affiliate-network export into partner KPIs, flags, tiers, proposed actions and a projected effect | `affiliate_dashboard/output/affiliate_dashboard.html` |

Each folder: `config/` (rules as JSON), `sample_data/`, `src/` (one Python file, standard library only), `output/`, `tests/`.

```
.venv\Scripts\python.exe valueAddition\utm_tracking_checker\src\utm_checker.py
.venv\Scripts\python.exe valueAddition\affiliate_dashboard\src\affiliate_pipeline.py
.venv\Scripts\python.exe -m pytest valueAddition\utm_tracking_checker\tests valueAddition\affiliate_dashboard\tests -q
```

Design: `doc/architecture/20_value_addition_utm_and_affiliate.md`. Flows: `doc/flowDetails/utm_tracking_checker_flow.drawio`, `doc/flowDetails/affiliate_dashboard_flow.drawio`.
