# Flow — Domain SLM: learning extraction, anonymisation and fine-tuning

Status: **Proposed 2026-12-11 (owner instruction I-61). Code written, not run (version 1).** Diagram: `doc/flowDetails/slm_learning_extraction_flow.drawio`. Design: `doc/architecture/18_domain_slm_finetuning_v1.md`. Privacy: `doc/governance/18_slm_learning_anonymisation.md`. Container: `finetuningLangModel_svc`.

## Trigger

An operator (ML engineer) runs the command line. There is no UI and no API in version 1.

```
python finetuningLangModel_svc/tools/run_pipeline.py --stage dataset
python finetuningLangModel_svc/tools/run_pipeline.py --stage train --dataset-version <ds-…>
python finetuningLangModel_svc/tools/run_pipeline.py --stage evaluate --model-version <slm-…>
```

Planned: a scheduled cloud job (monthly or every 50 new campaigns) runs `--stage dataset`; training waits for the human approval.

## Steps

| # | Step | Code | Reads | Writes | Gate / error exit |
|---|---|---|---|---|---|
| 1 | Read memory (read-only) | `extract/memory_reader.py` | `FT_MEMORY_FILE` (owned by `strategy_svc`) | — | Missing column → `MEMORY_SCHEMA_INVALID` |
| 2 | Build deny-list | `privacy/denylist.py` | All company and brand names in the table, `FT_TENANT_REGISTRY_FILE`, `FT_EXTRA_DENYLIST_FILE` | — | Empty → `DENYLIST_EMPTY` |
| 3 | Project to allow-list | `extract/projector.py` | `anonymisation_rules.json` (`allowed_fields`, `duration_buckets`) | — | — |
| 4 | Scrub learnings | `privacy/scrubber.py` | deny-list, `patterns`, `replacements` | — | — |
| 5 | Leak gate | `privacy/leak_check.py` | deny-list, patterns | quarantine entry | Hit → record quarantined (reason `DENYLIST_HIT` or `PATTERN_HIT`) |
| 6 | Group-size gate | `privacy/group_gate.py` | `FT_MIN_COMPANIES_PER_GROUP`, `FT_MIN_RECORDS_PER_GROUP` | quarantine entry | Subdomain small → roll up to `any`; domain small → quarantined (`GROUP_TOO_SMALL`) |
| 7 | Build SFT examples and split | `dataset/build_sft.py`, `dataset/split.py` | `prompts/sft_*.md` | `train.jsonl`, `val.jsonl`, `sample_for_review.jsonl`, `quarantine.jsonl`, `leak_report.json`, `manifest.json` under `FT_OUTPUT_ROOT/datasets/<dataset_version>/` | Final re-scan hits > 0 → `LEAK_CHECK_FAILED` (nothing written) |
| 8 | Human review | reviewer | the files of step 7 | `approval.json` | Not approved → stop; fix the source learnings and rebuild |
| 9 | Train gates | `train/train_lora.py` | `approval.json`, `manifest.json` | — | No approval or sha256 mismatch → `APPROVAL_MISSING` / `APPROVAL_MISMATCH`; too few records → `DATASET_TOO_SMALL` |
| 10 | Load base model | `train/train_lora.py` | `FT_BASE_MODEL_KEY` → `config/base_models.json` → Hugging Face Hub (External) into `HF_HOME` | model cache | Download or load fails → `MODEL_LOAD_FAILED` |
| 11 | QLoRA fine-tune (background GPU job) | `train/train_lora.py` | `config/training_lora.json` | adapter and checkpoints under `FT_OUTPUT_ROOT/models/<model_version>/` | Crash → resume from the last checkpoint (`--resume`); time limit `max_train_hours` stops and keeps the last checkpoint |
| 12 | Evaluate | `evaluate/leak_probe.py`, `evaluate/eval_harness.py` | adapter, `val.jsonl`, deny-list | `eval_report.json` | Probe hits > 0 or quality below base → `NOT_RELEASABLE` |
| 13 | Register | `registry/model_card.py` | manifest, eval report | `model_card.md`, `model_manifest.json` | Reviewer signs before serving (planned `approvals` row, subject `slm_model`) |

## Decision gates

| Gate | Yes | No |
|---|---|---|
| Required columns present? | Continue | Exit `MEMORY_SCHEMA_INVALID` |
| Deny-list empty? | Exit `DENYLIST_EMPTY` | Continue |
| Leak gate hit? | Quarantine the record | Continue |
| Subdomain group big enough? | Keep subdomain | Roll up to `any` |
| Domain group big enough? | Continue | Quarantine (`GROUP_TOO_SMALL`) |
| Final re-scan hits = 0? | Write dataset version | Exit `LEAK_CHECK_FAILED` |
| Approved and sha256 matches? | Continue to training | Stop |
| Records ≥ `FT_MIN_TRAIN_RECORDS`? | Train | Exit `DATASET_TOO_SMALL` |
| Base model loaded? | Train | Exit `MODEL_LOAD_FAILED` |
| Probe hits = 0 and quality ≥ base? | Register | `NOT_RELEASABLE` (keep playbook and memory retrieval) |

## Error shape

The command line prints one JSON line and exits with code 2 on a gate failure, 1 on an unexpected error:

```json
{"status": "failed", "stage": "dataset", "error_code": "LEAK_CHECK_FAILED", "message": "3 lines still match the deny-list after scrubbing", "dataset_version": null}
```

## Handoff downstream (planned)

`model_manifest.json` (model version, base model id, dataset version, eval summary) is what a serving job and `strategy_svc` read. Integration rules: `doc/architecture/18_domain_slm_finetuning_v1.md` section 9.
