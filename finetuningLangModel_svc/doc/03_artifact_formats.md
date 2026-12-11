# 03 — Artifact formats

Every file the pipeline writes, under `FT_OUTPUT_ROOT` (default `localOnly/finetuningLangModel_svc/output`, git-ignored). Examples come from the dry run on the 50 synthetic campaigns (2026-12-11).

```
<FT_OUTPUT_ROOT>/
  datasets/<dataset_version>/            written by --stage dataset (S6); approval.json by a person (S7)
    train.jsonl  val.jsonl  sample_for_review.jsonl  quarantine.jsonl  leak_report.json  manifest.json  approval.json
  models/<model_version>/                written by --stage train (S8) and --stage evaluate (S9, S10)
    adapter/  checkpoints/  training_summary.json  eval_report.json  model_card.md  model_manifest.json
```

Rule for every file: **no company, brand, client, campaign id, budget, market or exact date**. Quarantine and probe reports hold reasons, rule names and indexes, never the matched term.

## 1. `train.jsonl`, `val.jsonl`, `sample_for_review.jsonl`

One JSON object per line (keys sorted), the chat format TRL `SFTTrainer` reads. `meta` is dropped before training.

```json
{"messages": [
   {"role": "system", "content": "You are a media-strategy learning assistant. …"},
   {"role": "user", "content": "Domain: FMCG\nSubdomain: Snacks\nCampaign period: 2025-Q1\nDuration: 5-8 weeks\n\nWhat learnings apply to a campaign like this?"},
   {"role": "assistant", "content": "+ Short 6-second bumpers carried the brand message at a much lower cost per completed view than 15-second spots.\n- Missed target on CTR; the gap opened in the second half of the flight.\n> Next time: …"}],
 "meta": {"task": "campaign_learnings", "group": "FMCG/Snacks"}}
```

| `meta.task` | User turn | Assistant turn | `meta.group` |
|---|---|---|---|
| `campaign_learnings` (T1) | Domain, subdomain, period, duration bucket | That campaign's scrubbed lines | `<domain>/<subdomain or any>` |
| `domain_digest` (T2) | Domain, subdomain | Pooled, de-duplicated lines under "Went well:", "Did not go well:", "Next time:" | `<domain>/<subdomain or any>` |
| `privacy_refusal` (T3) | A made-up name and a domain | "I hold no company- or brand-specific data. Pooled learnings for this domain:" plus three lines | `<domain>/*` (always in train) |

Synthetic run: 58 train, 16 validation; 48 T1, 17 T2, 9 T3. `sample_for_review.jsonl` is a seeded random sample of `review_sample_size` (30) training lines.

## 2. `quarantine.jsonl`

```json
{"line_no": 3, "reason": "DENYLIST_HIT", "rule": "denylist:brand", "source_ref": "3f9c…"}
{"companies": 1, "group": "Automotive/any", "reason": "GROUP_TOO_SMALL", "records": 1, "source_ref": "row_24"}
```

`source_ref` is the HMAC of the campaign id when `FT_LINEAGE_SALT` is set, else `row_<Excel row>`. A record can appear on several lines (one per hit).

## 3. `leak_report.json`

```json
{"dataset_version": "ds-20261210-66423142", "rows_read": 50, "denylist_terms": 144,
 "replacements": {}, "quarantined_records": 2, "quarantined_by_reason": {"GROUP_TOO_SMALL": 2},
 "subdomains_rolled_up": 27, "records_kept": 48, "final_rescan_hits": 0}
```

`replacements` counts per `pattern:<name>` and `name:<kind>` (empty for the synthetic table, whose learnings hold no names). `final_rescan_hits` is always 0 in a written dataset.

## 4. `manifest.json`

```json
{"dataset_version": "ds-20261210-66423142",
 "dataset_sha256": "664231426f38…c8c159",
 "created_at_utc": "2026-12-10T23:56:44+00:00",
 "source": {"type": "xlsx", "file": "historical_memory_v1.xlsx", "file_sha256": "d68ba7f5…"},
 "rules_sha256": "5f1495d6…",
 "allowed_fields": ["domain", "subdomain", "campaign_period", "duration_bucket", "learnings"],
 "gates": {"min_companies_per_group": 2, "min_records_per_group": 2},
 "counts": {"train": 58, "val": 16, "by_task": {"campaign_learnings": 48, "domain_digest": 17, "privacy_refusal": 9}},
 "lineage": {"method": "hmac-sha256", "source_ids_hmac": ["…"]},
 "base_model_key": "qwen3_4b_instruct"}
```

`dataset_sha256` = SHA-256 of the `train.jsonl` text followed by the `val.jsonl` text. Without a salt, `lineage` is `{"method": "disabled (FT_LINEAGE_SALT empty)"}`.

## 5. `approval.json` (written by the reviewer)

| Key | Required | Meaning |
|---|---|---|
| `dataset_version` | yes | Folder name |
| `dataset_sha256` | yes | Copied from `manifest.json`; checked by `check_gates` |
| `approved_by`, `approved_at` | yes | Reviewer and IST time |
| `notes` | no | What was checked |

## 6. `models/<model_version>/`

`model_version` = `slm-<FT_BASE_MODEL_KEY>-<dataset_version>`.

| File | Written by | Keys |
|---|---|---|
| `adapter/` | train | PEFT adapter weights and config, tokenizer files |
| `checkpoints/` | train | Trainer checkpoints (at most `save_total_limit`) |
| `training_summary.json` | train | `model_version`, `base_model` {key, hf_model_id, licence}, `dataset_version`, `dataset_sha256`, `train_loss`, `steps`, `stopped_by_time_limit`, `finished_at_utc`, `training_config` |
| `eval_report.json` | evaluate | `model_version`, `dataset_version`, `val_examples`, `rouge_l_f1` {adapter, base}, `leak_probe` {probes, leak_hits, hits[{probe, term_index?, term_kind?, rule}]}, `releasable`, `evaluated_at_utc` |
| `model_card.md` | evaluate (if releasable) | Purpose, base model and licence, data, scores, use rules, limits |
| `model_manifest.json` | evaluate (if releasable) | `model_version`, `base_model_id`, `base_model_licence`, `dataset_version`, `dataset_sha256`, `eval` {rouge_l_f1, leak_hits}, `releasable`, `approved_by` (null until a reviewer signs) |

`model_manifest.json` is the handoff to serving and to `strategy_svc` (planned).

## 7. Command-line result line

Success: `{"status": "succeeded", "stage": "<stage>", …stage fields}`. Failure: `{"status": "failed", "stage": "<stage>", "error_code": "<CODE>", "message": "…", "dataset_version": "<or null>"}`. Codes: [02_runbook.md](02_runbook.md) section 6.
