# 02 — Runbook

How to set up and run each stage, approve a dataset, read the results, and fix each error code. All commands run from the **repository root**. Version 1: the dataset stage has been run on synthetic data; train and evaluate have not been run.

## 1. Set up

| Need | Dataset stage (S1 to S6) | Train and evaluate (S8 to S10) |
|---|---|---|
| Python | 3.11 or later | 3.11 or later |
| Packages | `finetuningLangModel_svc/requirements.txt` | `finetuningLangModel_svc/requirements-train.txt` |
| Hardware | any laptop | one CUDA GPU, 16 to 24 GB (NVIDIA L4 or better); about 30 GB disk for the model cache |
| Network | none | Hugging Face Hub once, to download the base model into `HF_HOME` |

```powershell
Copy-Item finetuningLangModel_svc/.env.example finetuningLangModel_svc/.env
```

```powershell
.venv\Scripts\python.exe -m pip install -r finetuningLangModel_svc/requirements.txt
```

Then edit `finetuningLangModel_svc/.env` (git-ignored). Set `FT_LINEAGE_SALT` to a long random secret before any real data: without it, lineage is disabled and quarantine entries use source row numbers. `HF_TOKEN` is only needed for gated models (not for the selected Qwen model). Variables already set in the shell win over the `.env` file.

## 2. Build a dataset (S1 to S6)

Check every gate first without writing anything:

```powershell
.venv\Scripts\python.exe finetuningLangModel_svc/tools/run_pipeline.py --stage dataset --dry-run
```

Then write the dataset version:

```powershell
.venv\Scripts\python.exe finetuningLangModel_svc/tools/run_pipeline.py --stage dataset
```

Output (one line, shortened):

```json
{"status": "succeeded", "stage": "dataset", "dataset_version": "ds-20261210-66423142",
 "leak_report": {"rows_read": 50, "records_kept": 48, "quarantined_records": 2, "subdomains_rolled_up": 27, "final_rescan_hits": 0},
 "output_dir": "…/localOnly/finetuningLangModel_svc/output/datasets/ds-20261210-66423142"}
```

What to look at, in this order:

1. `leak_report.json` — `final_rescan_hits` must be 0 (the pipeline refuses to write otherwise). A large `quarantined_records` means the source learnings need cleaning or the group thresholds are too strict for the data.
2. `quarantine.jsonl` — each held-back record with its reason (section 5).
3. `sample_for_review.jsonl` — 30 random training examples to read by eye.

File formats: [03_artifact_formats.md](03_artifact_formats.md).

## 3. Approve a dataset (S7, human step)

The reviewer (data owner or media director, per Q-084) reads the three files above and checks every sample line against `doc/governance/18_slm_learning_anonymisation.md` (no names, no distinctive tactic that points at one client, Q-088). Then they create `approval.json` **in the dataset folder**, copying `dataset_sha256` from `manifest.json`:

```json
{"dataset_version": "ds-20261210-66423142",
 "dataset_sha256": "664231426f383009765e9dbb163e155958d585f1d363e6177eedb688e0c8c159",
 "approved_by": "reviewer name or id",
 "approved_at": "2026-12-11T10:30:00+05:30",
 "notes": "30-line sample read; no names; two quarantined rows accepted"}
```

Any change to `train.jsonl` or `val.jsonl` after approval breaks the hash and training stops with `APPROVAL_MISMATCH`. Planned: the approval becomes a row in the platform `approvals` table (subject type `slm_dataset`).

## 4. Train (S8)

```powershell
.venv\Scripts\python.exe -m pip install -r finetuningLangModel_svc/requirements-train.txt
```

```powershell
.venv\Scripts\python.exe finetuningLangModel_svc/tools/run_pipeline.py --stage train --dataset-version ds-20261210-66423142
```

- The gates run first: approval present and matching, at least `FT_MIN_TRAIN_RECORDS` (200) training records. **The 50 synthetic campaigns give 58 training records, so this stops with `DATASET_TOO_SMALL` on purpose.** To smoke-test the training code on a GPU with synthetic data only, set `FT_MIN_TRAIN_RECORDS=10` and `FT_REQUIRE_APPROVAL=false` in the shell for that one run; never ship an adapter trained that way.
- Training is a long background job. It checkpoints each epoch and stops itself after `max_train_hours` (in `config/training_lora.json`), keeping the last checkpoint.
- After a crash or a time-limit stop, continue with `--resume` (same command plus `--resume`).
- Output: `FT_OUTPUT_ROOT/models/slm-<base key>-<dataset_version>/` with `adapter/`, `checkpoints/`, `training_summary.json`.

Rough cost for planning: a 4 B model, about 1,000 examples of up to 2,048 tokens, 3 epochs on one L4 is in the range of one to two hours.

## 5. Evaluate and register (S9, S10)

```powershell
.venv\Scripts\python.exe finetuningLangModel_svc/tools/run_pipeline.py --stage evaluate --model-version slm-qwen3_4b_instruct-ds-20261210-66423142
```

Loads the base model twice (with and without the adapter), runs the leak probe on the adapter, scores both on up to `FT_EVAL_MAX_EXAMPLES` validation examples, writes `eval_report.json`. If releasable, writes `model_card.md` and `model_manifest.json`. A reviewer then sets `approved_by` in `model_manifest.json` (planned: an `approvals` row, subject type `slm_model`). The SME rating of 20 samples is done separately (`doc/governance/15_testing_validation_feedback_loop.md`).

## 6. Error codes and what to do

The command prints `{"status": "failed", "stage": …, "error_code": …, "message": …}` and exits 2 (gate) or 1 (`UNEXPECTED`).

| Error code | Stage | Cause | Fix |
|---|---|---|---|
| `MEMORY_SOURCE_UNSUPPORTED` | dataset | `FT_MEMORY_SOURCE` is not `xlsx` | Use `xlsx`; the PostgreSQL reader is planned |
| `MEMORY_SCHEMA_INVALID` | dataset | File missing, or a column in `required_source_columns` missing | Check `FT_MEMORY_FILE`, `FT_MEMORY_SHEET` and the sheet header |
| `DENYLIST_EMPTY` | dataset | No company, brand or tenant names found | The source has no identity columns filled; do not continue, a deny-list is mandatory |
| `LEAK_CHECK_FAILED` | dataset | A name or pattern survived into a built example (nothing was written) | Find the line with a debugger or by adding the term to a test (05_testing.md section 3); fix the scrub rule or the source learnings |
| `DATASET_NOT_FOUND` | train, evaluate | No `manifest.json` for that version | Check `--dataset-version` and `FT_OUTPUT_ROOT` |
| `APPROVAL_MISSING` | train | No `approval.json` | Do section 3 |
| `APPROVAL_MISMATCH` | train | Hash in `approval.json` differs from the files or the manifest | Files changed after approval: rebuild, review and approve again |
| `DATASET_TOO_SMALL` | train | Fewer than `FT_MIN_TRAIN_RECORDS` training records | Wait for more campaigns in the memory table |
| `MODEL_LOAD_FAILED` | train | Unknown `FT_BASE_MODEL_KEY`, download or auth failure, or not enough GPU memory | Check the key in `config/base_models.json`, network, `HF_TOKEN` for gated models, GPU size |
| `MODEL_NOT_FOUND` | evaluate | No `training_summary.json` for that model version | Train first; check `--model-version` |
| `NOT_RELEASABLE` | evaluate | Leak-probe hits > 0, or adapter scores below the base model | Do not serve. Read `eval_report.json`; for leaks, tighten the dataset and lower LoRA rank or epochs; for quality, keep the playbook-and-memory route |
| `UNEXPECTED` | any | Any other exception | Read the message; exit code 1 |

## 7. Quarantine reasons

| Reason | Meaning | Usual fix |
|---|---|---|
| `DENYLIST_HIT` | A company, brand, client or extra name was still found after scrubbing (often a spelling variant) | Correct the learnings in the memory table (owned by `strategy_svc`), or add the variant to `config/extra_denylist.txt` so the scrubber replaces it |
| `PATTERN_HIT` | An e-mail, URL, id, money amount or date survived | Usually a format the regex does not replace but the re-scan finds; adjust the pattern in `anonymisation_rules.json` |
| `GROUP_TOO_SMALL` | Even after merging to `(domain, any)`, fewer than the minimum companies or campaigns | Expected for rare domains; they come back when more campaigns arrive |

## 8. Running in the cloud (planned)

Same commands in a container on a GPU instance: AWS `g6.xlarge` (L4 24 GB) or GCP `g2-standard-8` (L4). Read the memory table from PostgreSQL (planned reader), write `FT_OUTPUT_ROOT` to the object store prefix `slm/`, keep `FT_LINEAGE_SALT` and `HF_TOKEN` in the secret manager. The dataset stage can run on a schedule; training starts only after approval. Deployment conventions: `doc/deployment/10_cloud_deployment_plan.md`.
