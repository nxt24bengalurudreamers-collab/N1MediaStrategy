# 05 — Testing

No GPU and no model download. Tests cover stages S1 to S7 and the training gates; training and evaluation code is not exercised in version 1.

## 1. Run

```powershell
.venv\Scripts\python.exe -m pytest finetuningLangModel_svc/tests -q
```

The folder is also in the root `pytest.ini`, so a full `pytest` run includes it. Last run 2026-12-11: **12 passed**.

## 2. What each test proves

| File | Test | Proves |
|---|---|---|
| `test_scrubber.py` | `test_denylist_has_full_names_and_distinctive_words_only` | Full names and distinctive words are listed; generic words ("Foods", "Chips", "Beverages") are not |
| | `test_names_and_possessives_are_replaced` | Upper-case, possessive and hyphenated forms are replaced with the right neutral words |
| | `test_common_word_tenant_matches_only_capitalised` | "missed target" stays; "Target asked" becomes "the client asked" |
| | `test_patterns_replace_identifiers_and_keep_percentages` | E-mail, URL, money, DV360 id, campaign id and date are replaced; "9%" stays |
| `test_leak_check.py` | `test_variants_the_scrubber_misses_are_caught` | "Crunch-line" and "NORTHBAY" are caught, with the right line number |
| | `test_hit_report_never_contains_the_term` | Hits carry the rule, not the name |
| | `test_clean_text_passes` | Scrubbed text gives no false hit |
| | `test_skip_terms_allow_echo_of_the_probed_name` | The leak probe can allow the name that was in its own question |
| `test_group_gate.py` | `test_small_subdomain_rolls_up_and_small_domain_is_quarantined` | Pass 1 rolls up, pass 2 quarantines a one-company group, quarantine has no company |
| `test_dataset_build.py` | `test_dataset_has_no_company_or_brand_and_only_allowed_fields` | End to end on the 50 synthetic campaigns: no company, brand or campaign id in any output file; no identity column names; `final_rescan_hits` 0; lineage is HMAC; examples are system/user/assistant |
| | `test_planted_brand_in_learnings_is_scrubbed` | A brand and an e-mail planted into the learnings do not reach any output file |
| | `test_training_refuses_small_or_unapproved_dataset` | Training stops with `APPROVAL_MISSING` without a reviewer's approval |

Fixtures (`conftest.py`): `rules` (the real rules file), `small_rows` (three made-up companies and brands), `tenant_file` (a "Target" tenant), `settings` (output in a temp folder, a test salt).

## 3. Adding a leak case

When a reviewer or the quarantine report finds a name or format that slipped through:

1. Add a failing test in `test_scrubber.py` (should be replaced) or `test_leak_check.py` (should at least be caught), using made-up names only.
2. Fix `config/anonymisation_rules.json` (pattern, generic or case-sensitive word) or the code.
3. Rebuild the dataset; the new `rules_sha256` forces a new review.

Never put a real client name in a test.

## 4. Not covered yet

- `train.train_lora.train`, `evaluate.eval_harness.load_generator` and the real leak probe run (need a GPU). Planned: a GPU smoke test with a tiny model and `FT_MIN_TRAIN_RECORDS=10`.
- `evaluate()` with injected fake generators (possible today without a GPU; planned).
