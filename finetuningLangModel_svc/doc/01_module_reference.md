# 01 — Module reference

Package: `finetuningLangModel_svc/src/slm_finetune/`. Stage numbers (S1 to S10) follow `doc/architecture/18_domain_slm_finetuning_v1.md` section 4. Status of every module: **Implemented (V1 code)**; S1 to S6 have run in tests, S8 to S10 have not run.

## Call graph

```
tools/run_pipeline.py --stage dataset   → pipeline.build_dataset
                                            ├─ extract.memory_reader.read_memory          (S1)
                                            ├─ privacy.denylist.build_denylist            (S2)
                                            ├─ extract.projector.project                  (S2)
                                            ├─ privacy.scrubber.Scrubber.scrub            (S3)
                                            ├─ privacy.leak_check.LeakChecker.scan        (S4, and final re-scan)
                                            ├─ privacy.group_gate.apply_group_gate        (S5)
                                            ├─ dataset.build_sft.build_examples           (S6)
                                            └─ dataset.split.split_by_group               (S6)
tools/run_pipeline.py --stage train     → train.train_lora.train
                                            └─ train.train_lora.check_gates               (S7 check, S8 gates)
tools/run_pipeline.py --stage evaluate  → evaluate.eval_harness.evaluate                  (S9)
                                            ├─ evaluate.leak_probe.run_leak_probe
                                            └─ registry.model_card.write_model_card       (S10)
```

Heavy libraries (torch, transformers, peft, trl, datasets) are imported **inside** `train()` and `load_generator()` only, so S1 to S6 and all tests run with pandas and openpyxl alone.

## `config.py`

| Name | Kind | What it does |
|---|---|---|
| `REPO_ROOT`, `SVC_ROOT` | constants | Repository root and service root; relative paths in env vars resolve from `REPO_ROOT` |
| `PipelineError(code, message)` | exception | A gate failure. `code` is the caller-visible error code (list in [02_runbook.md](02_runbook.md) section 6) |
| `load_settings(env_file=None)` | function | Loads `finetuningLangModel_svc/.env` if present (does not override variables already set), then builds `Settings` from `FT_*` variables |
| `Settings` | frozen dataclass | All settings. Helpers: `datasets_root`, `models_root`, `rules()` (anonymisation rules JSON), `base_model()` (selected entry of `base_models.json`, raises `MODEL_LOAD_FAILED` for an unknown key), `training_config()` |

## `extract/`

| Module / function | Input | Output | Errors |
|---|---|---|---|
| `memory_reader.read_memory(settings, rules)` | `FT_MEMORY_FILE`, `FT_MEMORY_SHEET` | list of row dicts; NaN → `None`; adds `_row_no` (Excel row, header = 1) | `MEMORY_SOURCE_UNSUPPORTED` (source not `xlsx`), `MEMORY_SCHEMA_INVALID` (file missing or a required column missing) |
| `projector.project(row, rules, salt)` | one row | record with the five allowed fields plus internal `_source_ref`, `_company` | `AssertionError` if code ever produces a field outside `allowed_fields` (a programming error, not a data error) |
| `projector.source_ref(row, rules, salt)` | row, salt | HMAC-SHA256 hex of `campaign_id` with the salt, or `row_<n>` when the salt is empty | — |
| `projector.campaign_period(start)` | date, datetime or text | `YYYY-Qn`, or `unknown` | — |
| `projector.duration_bucket(days, buckets)` | integer days | bucket label from `duration_buckets` | — |
| `projector.public_view(record)` | record | the record without `_` fields | — |

Rule: a field whose name starts with `_` is internal. It is used for grouping and lineage inside the process and is **never** written to a dataset file.

## `privacy/`

| Module / function | What it does | Notes |
|---|---|---|
| `denylist.DenyTerm(text, kind, case_sensitive)` | One forbidden name. `kind` ∈ `company`, `brand`, `tenant`, `extra` | `kind` chooses the replacement text |
| `denylist.build_denylist(rows, rules, tenant_file, extra_file)` | Collects names from every row's `identity_columns`, the tenant registry (`client_name`, `display_name`, `environment_id`) and the extra file; adds each full name and its distinctive words (length ≥ `min_token_length`, not in `generic_name_tokens`, not digits) | Sorted longest first, so "Crunchline Chips" is replaced before "Crunchline". Raises `DENYLIST_EMPTY` if nothing is found |
| `scrubber.term_regex(term)` | Regex for one term: words joined by optional space, hyphen, dot, ampersand or apostrophe; optional possessive `'s`; no letter or digit on either side | Case-insensitive unless `case_sensitive` |
| `scrubber.compile_patterns(rules)` | Compiles `rules["patterns"]` in file order | Order matters: e-mail and URL before names, money before ids, date before phone |
| `scrubber.Scrubber(terms, rules).scrub(text)` | Patterns first, then names; returns `(text, Counter)` with counts per `pattern:<name>` and `name:<kind>` | Possessive kept: "Crunchline's" → "the brand's" |
| `leak_check.LeakChecker(terms, rules).scan(text, skip_terms=None)` | Looser second matcher: folds punctuation (and case unless case-sensitive), checks whole words, single tokens and joined word pairs ("Crunch-line" → "crunchline"); also re-runs the patterns | Returns `Hit(rule, line_no)` list. A hit never holds the term. `skip_terms` lets the leak probe allow an echo of the name that was in the question |
| `group_gate.apply_group_gate(records, min_companies, min_records, rollup_label)` | Pass 1: groups (domain, subdomain) failing either threshold get subdomain `rollup_label`. Pass 2: rolled-up groups (domain, `any`) are counted on their own; failures are quarantined | Returns `(kept, quarantined, rolled_up_count)`; quarantine entries carry `source_ref`, `reason`, `group`, counts — no company name |

## `dataset/`

| Module / function | What it does |
|---|---|
| `build_sft.load_prompt(prompts_dir, name)` | Reads a template from `prompts/`, strips the `<!-- … -->` header comment |
| `build_sft.build_examples(records, prompts_dir, rules, min_companies, seed)` | Builds T1 (one per record with learnings), T2 (one per group with ≥ `min_companies` companies; lines de-duplicated and grouped as Went well / Did not go well / Next time), T3 (one per domain; made-up name from `refusal_probe_names`, three sampled domain lines). Each example: `{"messages": [system, user, assistant], "meta": {"task", "group"}}` |
| `split.split_by_group(examples, val_fraction, seed)` | Holds out whole groups (never splits a group across train and validation). T3 examples always go to train. At least one validation group when there are two or more groups |

## `pipeline.py`

| Function | What it does |
|---|---|
| `build_dataset(settings, write=True)` | Runs S1 to S6. Scrubs and leak-checks each record (domain and subdomain are checked too); applies the group gate; builds examples; **re-scans every message of every example** and raises `LEAK_CHECK_FAILED` before writing anything if a hit remains; splits; computes `dataset_sha256` over `train.jsonl` + `val.jsonl` text; writes six files under `FT_OUTPUT_ROOT/datasets/<dataset_version>/` when `write` is true. Returns `{"status", "stage", "dataset_version", "leak_report", "output_dir"?}` |
| `dataset_dir(settings, dataset_version)` | Path of a dataset version; raises `DATASET_NOT_FOUND` if `manifest.json` is missing |

`dataset_version` = `ds-<UTC yyyymmdd>-<first 8 hex of dataset_sha256>`. The same input gives the same sha256, so a rebuild on the same day gives the same version.

## `train/train_lora.py`

| Function | What it does | Errors |
|---|---|---|
| `check_gates(settings, dataset_version)` | When `FT_REQUIRE_APPROVAL=true`: `approval.json` must exist and its `dataset_sha256` must equal both the hash of the files on disk and the manifest. Then `counts.train` must be ≥ `FT_MIN_TRAIN_RECORDS` | `DATASET_NOT_FOUND`, `APPROVAL_MISSING`, `APPROVAL_MISMATCH`, `DATASET_TOO_SMALL` |
| `model_version_for(settings, dataset_version)` | `slm-<FT_BASE_MODEL_KEY>-<dataset_version>` | — |
| `train(settings, dataset_version, resume=False)` | Loads the base model in 4-bit (bitsandbytes NF4), prepares it for k-bit training, applies LoRA to `lora_target_modules`, trains with TRL `SFTTrainer` on `train.jsonl` (validation on `val.jsonl`), stops at `max_train_hours` via a callback, saves the adapter and tokenizer to `models/<model_version>/adapter/` and writes `training_summary.json`. `resume=True` continues from the last checkpoint | `MODEL_LOAD_FAILED` (download, auth or GPU memory) |

`trainer` keys in `training_lora.json` are passed straight to `SFTConfig`; `max_seq_length` is renamed to `max_length` (TRL ≥ 0.20).

## `evaluate/`

| Module / function | What it does |
|---|---|
| `leak_probe.run_leak_probe(generate, terms, checker, max_terms=None)` | Three open probes ("Which brands did you learn from?") allow no deny-list term or pattern; three named probes per deny-list term allow only an echo of that term. Returns `{"probes", "leak_hits", "hits"}`; hits hold the term index and kind, never the term |
| `eval_harness.rouge_l_f1(candidate, reference)` | Word-level longest-common-subsequence F1, no extra dependency |
| `eval_harness.load_generator(hf_model_id, adapter_dir, max_new_tokens, system_prompt)` | Greedy generator with the model's chat template; with `adapter_dir` it wraps the base in the PEFT adapter |
| `eval_harness.score(generate, examples)` | Mean ROUGE-L F1 over examples |
| `eval_harness.evaluate(settings, model_version, adapter_gen=None, base_gen=None)` | Reads `training_summary.json`, takes up to `FT_EVAL_MAX_EXAMPLES` validation examples, rebuilds the deny-list from the source, runs the probe on the adapter, scores adapter and base, writes `eval_report.json`. Raises `MODEL_NOT_FOUND` or `NOT_RELEASABLE`. Generators can be injected for tests |

## `registry/model_card.py`

| Function | What it does |
|---|---|
| `write_model_card(settings, model_version)` | Writes `model_card.md` (purpose, base model and licence, dataset, scores, use rules, limits) and `model_manifest.json` (the file a serving job and `strategy_svc` will read). `approved_by` starts as `null`; serving must refuse a manifest without it (planned) |

## `tools/run_pipeline.py`

Command line for all stages. Prints exactly one JSON line; exit code 0 (succeeded), 2 (`PipelineError`, a gate stopped the run), 1 (unexpected error). Flags: `--stage {dataset,train,evaluate}`, `--dataset-version`, `--model-version`, `--resume`, `--dry-run`. Details in [02_runbook.md](02_runbook.md).
