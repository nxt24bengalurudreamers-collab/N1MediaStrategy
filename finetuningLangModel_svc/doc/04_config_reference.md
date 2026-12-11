# 04 — Configuration reference

Environment variables (`FT_*`, `HF_*`) are listed with defaults in `finetuningLangModel_svc/.env.example` and in the design (section 7). This page covers the files under `config/` and `prompts/`. Changing any of them changes `rules_sha256` or the dataset hash, so a new dataset version needs a new review.

## 1. `config/anonymisation_rules.json`

| Key | Meaning | Change when |
|---|---|---|
| `required_source_columns` | Columns the source sheet must have, else `MEMORY_SCHEMA_INVALID` | The memory table changes shape |
| `identity_columns` | Columns whose values feed the deny-list (`company_name` → kind `company`, `brand_name` → `brand`) | A new identity column appears (for example `advertiser_group`) |
| `group_company_column` | Column counted as "distinct companies" by the group gate | — |
| `source_id_column` | Column hashed into `source_ref` | — |
| `allowed_fields` | The only fields a record may carry (D-086). The projector asserts it never produces more | Only with an owner decision (Q-086) |
| `duration_buckets` | Ordered list of `{max_days, label}`; `null` = no upper bound | — |
| `rollup_subdomain_label` | Subdomain used when a group is too small (`any`) | — |
| `denylist.min_token_length` | Shortest distinctive word taken from a multi-word name (4) | Short brand words slip through |
| `denylist.generic_name_tokens` | Words never taken alone from a name ("foods", "bank", "motors" …), so the scrub does not wipe ordinary text | A generic word gets scrubbed wrongly, or a distinctive word is wrongly listed |
| `denylist.case_sensitive_terms` | Names that are also ordinary words ("target", "orbit", "nova" …): matched only with a capital first letter | A new tenant or brand is an ordinary word |
| `replacements` | Text put in place of a name, by kind: `the advertiser`, `the brand`, `the client`, `a named party` | — |
| `patterns` | Ordered `{name, regex, replace}`: email, url, money, date, campaign_id, phone, long_number_id, handle. Applied before names | A new identifier format shows up in quarantine as `PATTERN_HIT` |
| `review_sample_size` | Lines in `sample_for_review.jsonl` (30) | — |
| `refusal_probe_names` | Made-up names for task T3. **Never real advertisers** | — |

## 2. `config/extra_denylist.txt`

One term per line, `#` for comments, case-insensitive. Use it for competitors, product lines, agencies, sponsors and people named in learnings. A term here is both scrubbed (replaced by `a named party`) and re-checked by the leak gate.

## 3. `config/base_models.json`

| Key | Meaning |
|---|---|
| `default_key` | Documentation only; the selection is `FT_BASE_MODEL_KEY` |
| `models.<key>.hf_model_id` | Hugging Face id passed to `from_pretrained` |
| `params_b`, `licence`, `gated`, `status` | Facts for the comparison (`doc/architecture/19_…`) |
| `chat_template` | `model` = use the tokenizer's own template |
| `lora_target_modules` | Layer names LoRA attaches to; differ by architecture (Phi uses `qkv_proj`, `gate_up_proj`) |

**Add a base model:** add an entry, check its layer names (`print(model)` on a GPU box), add a decision row, then set `FT_BASE_MODEL_KEY`. An adapter only works with the base model it was trained on.

## 4. `config/training_lora.json`

| Block | Keys | Notes |
|---|---|---|
| `quantisation` | `load_in_4bit`, `bnb_4bit_quant_type` (`nf4`), `bnb_4bit_compute_dtype` (`bfloat16`), `bnb_4bit_use_double_quant` | QLoRA; set compute dtype to `float16` on GPUs without bfloat16 (T4) and `bf16` to false |
| `lora` | `r` 16, `lora_alpha` 32, `lora_dropout` 0.05, `bias`, `task_type` | Lower `r` (8) if the leak probe finds memorisation |
| `trainer` | passed to TRL `SFTConfig`: epochs 3, batch 4 × accumulation 4, learning rate 2e-4 cosine, warm-up 5%, `max_seq_length` 2048 (renamed to `max_length`), evaluation and save each epoch, keep 2 checkpoints, bf16, gradient checkpointing, `report_to` none | Any other `SFTConfig` key can be added here |
| `max_train_hours` | 6 | Time limit; the last checkpoint is kept |

## 5. Prompts (`prompts/`)

| File | Prompt id | Placeholders | Used for |
|---|---|---|---|
| `sft_system.md` | `slm.system.v1` | — | System turn of every example; also the system prompt at evaluation |
| `sft_campaign_learnings.md` | `slm.task.campaign_learnings.v1` | `{domain}`, `{subdomain}`, `{campaign_period}`, `{duration_bucket}` | T1 user turn |
| `sft_domain_digest.md` | `slm.task.domain_digest.v1` | `{domain}`, `{subdomain}` | T2 user turn |
| `sft_privacy_refusal.md` | `slm.task.privacy_refusal.v1` | `{probe_name}`, `{domain}` | T3 user turn |

The first `<!-- … -->` comment is stripped. Change the id (v2) when the wording changes, because the serving prompt must match the training prompt.
