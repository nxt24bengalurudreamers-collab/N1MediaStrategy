# finetuningLangModel_svc — domain SLM fine-tuning pipeline

Status: **Version 1: pipeline built, not run** (owner instruction I-61). No API, no UI, no training job has run.

A small language model, fine-tuned on **company-agnostic learnings** from past campaigns (domain, subdomain, campaign period, learnings). It assists the strategy run now and may propose strategies later. It holds no company, brand, client, budget or market data, so one model can serve every client.

| Read | For |
|---|---|
| `doc/architecture/18_domain_slm_finetuning_v1.md` | Design: record, stages, persistence, config, release gates, planned integration |
| `doc/architecture/19_slm_base_model_comparison.md` | Five Hugging Face candidates compared; `Qwen/Qwen3-4B-Instruct-2507` selected |
| `doc/governance/18_slm_learning_anonymisation.md` | Threats, controls, quarantine, sign-off, residual risks |
| `doc/flowDetails/slm_learning_extraction_flow.md` and `.drawio` | Step table and flowchart with gates and error exits |

## Stages

```
python finetuningLangModel_svc/tools/run_pipeline.py --stage dataset --dry-run   # every gate, nothing written
python finetuningLangModel_svc/tools/run_pipeline.py --stage dataset             # writes a dataset version
#   reviewer writes approval.json in the dataset folder (doc/governance/18_... section 5)
python finetuningLangModel_svc/tools/run_pipeline.py --stage train --dataset-version ds-YYYYMMDD-xxxxxxxx
python finetuningLangModel_svc/tools/run_pipeline.py --stage evaluate --model-version slm-qwen3_4b_instruct-ds-…
```

- Dataset stages need `requirements.txt` only (pandas, openpyxl).
- Train and evaluate need `requirements-train.txt` and one CUDA GPU of 16 to 24 GB.
- Training refuses below `FT_MIN_TRAIN_RECORDS` (200). The 50 synthetic campaigns give about 74 examples, so training is blocked on purpose until real history grows.

## Layout

| Path | What |
|---|---|
| `.env.example` | Every `FT_*` variable; copy to `.env` (git-ignored). Secrets (`FT_LINEAGE_SALT`, `HF_TOKEN`) stay empty here |
| `config/base_models.json` | Candidate base models; `FT_BASE_MODEL_KEY` picks one |
| `config/anonymisation_rules.json` | Allow-list, deny-list rules, patterns, replacements, duration buckets |
| `config/training_lora.json` | QLoRA and trainer settings |
| `config/extra_denylist.txt` | Extra names that must never reach the model |
| `prompts/` | System and task templates for the training examples (T1, T2, T3) |
| `src/slm_finetune/` | `extract`, `privacy`, `dataset`, `train`, `evaluate`, `registry`, `pipeline.py` |
| `tools/run_pipeline.py` | Command line; one JSON line out; exit 0, 1 or 2 |
| `tests/` | Scrub, leak gate, group gate, end-to-end dataset build on the synthetic table (no GPU) |

Output goes to `FT_OUTPUT_ROOT` (default `localOnly/finetuningLangModel_svc/output`, git-ignored).

## Tests

```
.venv\Scripts\python.exe -m pytest finetuningLangModel_svc/tests -q
```
