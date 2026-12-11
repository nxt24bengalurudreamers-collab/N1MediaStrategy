# finetuningLangModel_svc / doc — developer documentation

Status: **Version 1: pipeline built, not run** (instructions I-61, I-62). Last updated 2026-12-11 (IST).

This folder holds the **service-level** documents a developer or ML engineer needs to work on the code: what each module does, how to run each stage, the exact file formats, every config key, and the tests. The **approved design** (why, gates, privacy policy, decisions) stays in the central `doc/` folder, so it has one home. When the two disagree, the central design wins and this folder is corrected.

## Read in this order

| # | Document | For |
|---|---|---|
| 01 | [01_module_reference.md](01_module_reference.md) | Every module and function: inputs, outputs, errors, which stage it serves |
| 02 | [02_runbook.md](02_runbook.md) | Set up, run each stage, approve a dataset, read the outputs, fix each error code, run on a cloud GPU |
| 03 | [03_artifact_formats.md](03_artifact_formats.md) | Exact shape of every file the pipeline writes, with examples |
| 04 | [04_config_reference.md](04_config_reference.md) | Every key in `config/*.json`, the prompts, and how to add a base model or a rule |
| 05 | [05_testing.md](05_testing.md) | What each test proves, how to run them, how to add a leak case |

## Central design (source of truth)

| Document | Holds |
|---|---|
| `doc/architecture/18_domain_slm_finetuning_v1.md` | Purpose, training record, stages S1 to S10, persistence, env vars, release gates, planned integration |
| `doc/architecture/19_slm_base_model_comparison.md` | Five Hugging Face candidates, scoring, selection (D-085) |
| `doc/governance/18_slm_learning_anonymisation.md` | Threats T1 to T9, controls, quarantine, sign-off, residual risks |
| `doc/flowDetails/slm_learning_extraction_flow.md` and `.drawio` | Step table and flowchart with gates and error exits |
| `doc/decisions/decision_log.md` D-085 to D-090 | Decisions (Proposed) |
| `doc/questions/domain_expert_questions.csv` Q-084 to Q-088 | Open questions for legal, data owner and media director |

## One-paragraph summary

The pipeline reads the historical memory table (owned by `strategy_svc`, read-only), keeps five allow-listed fields (domain, subdomain, campaign quarter, duration bucket, learnings), removes every company, brand and client name plus e-mails, URLs, money, dates and ids, re-checks the result with a second matcher, merges or sets aside groups with too few companies, and writes a versioned chat-format dataset. A reviewer approves the dataset; then a QLoRA job fine-tunes `Qwen/Qwen3-4B-Instruct-2507`; an evaluation step probes for leaks and compares quality against the untuned model before a model card is written. No step writes to a media platform, and no real client data enters until question Q-084 is answered.
