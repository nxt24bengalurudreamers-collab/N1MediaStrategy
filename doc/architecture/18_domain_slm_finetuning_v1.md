# 18 — Domain SLM fine-tuning (version 1: pipeline only)

Status: **Proposed 2026-12-11 (owner instruction I-61). Built as a pipeline; not run in version 1.** Container: `finetuningLangModel_svc`. Flow: `doc/flowDetails/slm_learning_extraction_flow.md` and `.drawio`. Privacy rules: `doc/governance/18_slm_learning_anonymisation.md`. Base model choice: `doc/architecture/19_slm_base_model_comparison.md`. Decisions D-085 to D-090.

## 1. Why

Today the strategy run uses an **external LLM + the playbook + the historical memory table** (`doc/data/strategy_brief_refinement_v1.md` section 3). The memory table grows with every finished campaign (hundreds over time). We add an **internal, domain-specific small language model (SLM)**, fine-tuned periodically on the **learnings** of past campaigns:

- **Stage 1 (assist):** given domain, subdomain and campaign period, the SLM returns the learnings that apply. The strategy prompt receives them next to the memory rows.
- **Stage 2 (propose, later):** the SLM drafts a strategy (for example a first 3×3 split) that the external LLM and the code checks refine.

The SLM is **company-agnostic**. It is shared across all clients, so it must never hold a company name, brand, budget or anything that lets one client's learnings be traced or leaked to another client.

## 2. Scope of version 1

| In version 1 | Not in version 1 |
|---|---|
| Folder, configs, env template, prompts | Running a training job |
| Extraction from the memory workbook (read-only) | PostgreSQL memory source (planned, same columns) |
| Anonymisation: allow-list, name scrub, pattern scrub, leak gate, group-size gate | Named-entity model for people and places (planned) |
| Supervised fine-tuning (SFT) dataset as JSONL, train and validation split | Serving endpoint and the strategy integration |
| QLoRA training script (Transformers, PEFT, TRL), size and approval gates | Scheduled retraining job in the cloud |
| Leak probe and evaluation harness (code, not run) | Stage 2 (SLM proposes strategies) |
| Unit tests for scrub and gates (no GPU needed) | |

## 3. What the SLM may learn from (the record)

Only these fields leave the memory table. Everything else is dropped by an **allow-list** (not a block-list), so a new column added to the memory table is dropped by default.

| Field | Source column | Transformation |
|---|---|---|
| `domain` | `domain` | Kept as is (for example `FMCG`) |
| `subdomain` | `subdomain` | Kept, or rolled up to `any` if the group-size gate fails (section 4, stage S5) |
| `campaign_period` | `start_date` | Generalised to year and quarter (`2025-Q3`); exact dates are dropped |
| `duration_bucket` | `duration_days` | Bucketed: `<=4 weeks`, `5-8 weeks`, `9-13 weeks`, `>13 weeks` |
| `learnings` | `learnings` | Scrubbed (section 4, stages S3 and S4) |

Dropped always: `campaign_id`, `company_name`, `brand_name`, `market`, `total_budget`, `currency`, `allocation_matrix_pct`, `top_kpis`, `kpi_results`, exact dates. `objective` and the allocation matrix would help Stage 2, but adding them needs owner approval (Q-086) because they make records easier to single out.

## 4. Pipeline stages

| # | Stage | Code (`finetuningLangModel_svc/src/slm_finetune/`) | Reads | Writes | Gate |
|---|---|---|---|---|---|
| S1 | Read memory | `extract/memory_reader.py` | `FT_MEMORY_FILE` sheet `FT_MEMORY_SHEET` (owned by `strategy_svc`, read-only) | — | Required columns present, else exit `MEMORY_SCHEMA_INVALID` |
| S2 | Build deny-list and project to allow-list | `privacy/denylist.py`, `extract/projector.py` | All `company_name` and `brand_name` values in the table; tenant names in `FT_TENANT_REGISTRY_FILE`; extra terms in `FT_EXTRA_DENYLIST_FILE` | in memory only | Deny-list not empty, else exit `DENYLIST_EMPTY` |
| S3 | Scrub learnings | `privacy/scrubber.py` | `config/anonymisation_rules.json` | in memory only | — |
| S4 | Leak gate (re-scan) | `privacy/leak_check.py` | deny-list, patterns | `quarantine.jsonl` (reason, line number, salted id; never the matched term) | Any deny-list term or pattern left → record quarantined |
| S5 | Group-size gate | `privacy/group_gate.py` | `FT_MIN_COMPANIES_PER_GROUP`, `FT_MIN_RECORDS_PER_GROUP` | `quarantine.jsonl` | Subdomain group too small → roll up to `any`; domain still too small → quarantine |
| S6 | Build SFT dataset | `dataset/build_sft.py`, `dataset/split.py` | `prompts/sft_*.md` | `train.jsonl`, `val.jsonl`, `manifest.json`, `leak_report.json` | — |
| S7 | Human review | (person) | the files of S6 | `approval.json` (reviewer, time, dataset sha256) | Training refuses without a matching approval (`FT_REQUIRE_APPROVAL=true`) |
| S8 | Train (QLoRA) | `train/train_lora.py` | `config/training_lora.json`, `config/base_models.json`, dataset | adapter under `FT_MODEL_OUTPUT_ROOT/<model_version>/` | Records ≥ `FT_MIN_TRAIN_RECORDS`, else exit `DATASET_TOO_SMALL` |
| S9 | Evaluate | `evaluate/eval_harness.py`, `evaluate/leak_probe.py` | adapter, `val.jsonl`, deny-list | `eval_report.json` | Leak probe hits = 0 and quality ≥ base model, else `NOT_RELEASABLE` |
| S10 | Register | `registry/model_card.py` | manifest, eval report | `model_card.md`, `model_manifest.json` | — |

`tools/run_pipeline.py` runs S1 to S6 (`--stage dataset`), S8 (`--stage train`) or S9 and S10 (`--stage evaluate`). Each stage can run alone.

## 5. Training data shape

Each record is one chat-style example (`messages` list: system, user, assistant), the format TRL `SFTTrainer` reads.

| Task | One example per | User turn | Assistant turn |
|---|---|---|---|
| `T1 campaign_learnings` | Scrubbed campaign that passed all gates | Domain, subdomain, period, duration bucket | That campaign's learning lines (`+`, `-`, `>`) |
| `T2 domain_digest` | Group (domain, subdomain) with ≥ `FT_MIN_COMPANIES_PER_GROUP` companies | Domain and subdomain only | De-duplicated lines of the group, sorted under "Went well", "Did not go well", "Next time" |

T2 matters most for privacy: it teaches the model **pooled** learnings, not one campaign at a time.

Train and validation are split by **group** (domain, subdomain), seeded by `FT_SEED`, so validation measures generalisation to groups the model has not seen in training.

## 6. Data and persistence boundaries

| Item | Where (V1 local) | Where (cloud, planned) | Owner | Contains |
|---|---|---|---|---|
| Memory table (source) | `strategy_svc/data/historical_memory_v1.xlsx` | Postgres `media_engine_v<N>.strategy.strategy_historical_memory` | `strategy_svc` | Company and brand names (never copied out) |
| Dataset version folder | `localOnly/finetuningLangModel_svc/output/datasets/<dataset_version>/` | Object store `slm/datasets/<dataset_version>/` | `finetuningLangModel_svc` | Anonymised records, manifest, leak report, quarantine (no matched terms) |
| Approval | `.../<dataset_version>/approval.json` | Postgres `approvals` (subject type `slm_dataset`) | reviewer | Who approved which dataset sha256 |
| Adapter and model card | `localOnly/finetuningLangModel_svc/output/models/<model_version>/` | Object store `slm/models/<model_version>/` | `finetuningLangModel_svc` | LoRA weights, model card, eval report |
| Lineage | `manifest.json` → `source_ids_hmac` | same | `finetuningLangModel_svc` | Campaign ids as HMAC-SHA256 with `FT_LINEAGE_SALT` (secret). Lets us drop one client's campaigns in a later rebuild without storing ids in clear |

`dataset_version` = `ds-<UTC date>-<first 8 hex of the dataset sha256>`. `model_version` = `slm-<base model key>-<dataset_version>`.

## 7. Configuration (environment variables)

All in `finetuningLangModel_svc/.env.example`. Nothing below is hard-coded.

| Variable | Default | Meaning |
|---|---|---|
| `FT_MEMORY_SOURCE` | `xlsx` | `xlsx` now; `postgres` planned |
| `FT_MEMORY_FILE` | `strategy_svc/data/historical_memory_v1.xlsx` | Source workbook |
| `FT_MEMORY_SHEET` | `historical_memory` | Source sheet |
| `FT_TENANT_REGISTRY_FILE` | `platform_svc/config/environments.json` | Client names added to the deny-list |
| `FT_EXTRA_DENYLIST_FILE` | `finetuningLangModel_svc/config/extra_denylist.txt` | Extra terms (competitors, product lines, agencies), one per line |
| `FT_ANONYMISATION_RULES` | `finetuningLangModel_svc/config/anonymisation_rules.json` | Allow-list, patterns, replacements, buckets |
| `FT_MIN_COMPANIES_PER_GROUP` | `2` | Distinct companies a group needs (Q-087) |
| `FT_MIN_RECORDS_PER_GROUP` | `2` | Campaigns a group needs |
| `FT_OUTPUT_ROOT` | `localOnly/finetuningLangModel_svc/output` | Dataset and model output |
| `FT_SEED` | `20261211` | Split and shuffle seed |
| `FT_VAL_FRACTION` | `0.15` | Share of groups held out |
| `FT_REQUIRE_APPROVAL` | `true` | Training needs `approval.json` |
| `FT_MIN_TRAIN_RECORDS` | `200` | Training refuses below this (50 synthetic rows will not pass, on purpose) |
| `FT_BASE_MODEL_KEY` | `qwen3_4b_instruct` | Key in `config/base_models.json` |
| `FT_BASE_MODELS_FILE` | `finetuningLangModel_svc/config/base_models.json` | Candidate list |
| `FT_TRAINING_CONFIG` | `finetuningLangModel_svc/config/training_lora.json` | LoRA and trainer settings |
| `FT_LINEAGE_SALT` | (secret, empty in template) | HMAC salt for lineage ids |
| `HF_TOKEN` | (secret, empty in template) | Only for gated models; not needed for the selected model |
| `HF_HOME` | `localOnly/finetuningLangModel_svc/hf_cache` | Model download cache |

## 8. Release gates for a trained adapter

1. Leak probe: for every deny-list term, prompts that name it (and prompts that ask for "the client", "the brand", "the advertiser") produce **no** deny-list term in the answer. Any hit blocks release.
2. Quality: on `val.jsonl`, the adapter beats the untuned base model on the overlap score (ROUGE-L of learning lines, V1) and on an SME rating of 20 samples (`doc/governance/15_testing_validation_feedback_loop.md`).
3. A person signs the model card (`approvals`, subject type `slm_model`).

## 9. Integration with the strategy run (planned, not built)

- Serve the adapter behind an OpenAI-compatible endpoint (vLLM) inside our cloud account. `strategy_svc` calls it through a new adapter key `local_slm` (`SLM_ENDPOINT`, `SLM_MODEL_VERSION`), separate from the external `LLM_PROVIDER`.
- The strategy service sends **only** domain, subdomain and period. No brand, no brief text. The prompt to the SLM is as company-agnostic as its training data.
- The answer goes into the strategy prompt as a new placeholder `slm_domain_learnings`, beside the memory rows.
- Four layers: the SLM lines appear in the **Observed** layer, labelled `source = slm`, with `model_version` and `dataset_version`. They are never presented as observed performance of this client.
- If the SLM endpoint fails or is not configured, the run continues with playbook and memory only (today's behaviour) and the plan says so.

## 10. Retraining cadence (planned)

A new dataset version is built when `FT_RETRAIN_EVERY_N_CAMPAIGNS` (proposed 50) new campaigns are in the memory table, or monthly, whichever comes later. Each run goes through every gate again; there is no incremental training on raw rows. A client offboarding or consent withdrawal triggers a rebuild that drops that client's campaigns (using the lineage HMACs) before the next release.

## 11. Folder layout

```
finetuningLangModel_svc/
  README.md               what it is, how to run each stage
  .env.example            every FT_* variable, secrets empty
  requirements.txt        dataset stages (pandas, openpyxl)
  requirements-train.txt  training stages (torch, transformers, peft, trl, bitsandbytes)
  config/                 base_models.json, anonymisation_rules.json, training_lora.json, extra_denylist.txt
  prompts/                sft_system.md, sft_campaign_learnings.md, sft_domain_digest.md
  src/slm_finetune/
    config.py             env loading
    extract/              memory_reader.py, projector.py
    privacy/              denylist.py, scrubber.py, leak_check.py, group_gate.py
    dataset/              build_sft.py, split.py
    train/                train_lora.py
    evaluate/             leak_probe.py, eval_harness.py
    registry/             model_card.py
  tools/run_pipeline.py   CLI for each stage
  tests/                  scrub, gates, dataset (no GPU)
```
