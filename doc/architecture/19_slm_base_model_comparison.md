# 19 — Domain SLM: base model comparison

Status: **Proposed 2026-12-11 (owner instruction I-61). Version 1: design and pipeline only, not run.** Parent design: `doc/architecture/18_domain_slm_finetuning_v1.md`. Decision D-085.

## 1. What the base model must do

The domain small language model (SLM) is fine-tuned on **company-agnostic learnings** (domain, subdomain, campaign period, learnings text). It must:

1. Follow instructions and return short structured text or JSON (learning lines, later a draft 3×3 split).
2. Fine-tune cheaply with LoRA or QLoRA on one GPU of 16 to 24 GB.
3. Carry a licence that allows **commercial use across many clients**, with no user-count cap and no gating that blocks a cloud build.
4. Handle the markets in the memory table (US, UK, IN, DE, FR, JP, AU, CA, SG, BR): English first, other languages a plus.
5. Run for inference on one small GPU, or on CPU in a quantised form, inside our cloud account (no client learnings leave it).

## 2. Candidates (Hugging Face)

Figures are from the public model cards as known on 2026-12-11. **Check each model card and licence again before the first training run** (Q-085).

| # | Model id (Hugging Face) | Size | Context | Licence | Strengths for us | Weaknesses for us | QLoRA memory (approx.) |
|---|---|---|---|---|---|---|---|
| 1 | `Qwen/Qwen3-4B-Instruct-2507` | 4.0 B | 256 K | Apache-2.0 | Strong instruction following and JSON; multilingual; long context fits playbook plus memory; first-class support in Transformers, PEFT, TRL and vLLM; no gating | Larger than 3 B models, so slower on CPU | about 10 to 14 GB |
| 2 | `microsoft/Phi-4-mini-instruct` | 3.8 B | 128 K | MIT | Good reasoning per parameter; very permissive licence; long context | Weaker on non-English markets; fewer community fine-tune recipes | about 10 to 13 GB |
| 3 | `meta-llama/Llama-3.2-3B-Instruct` | 3.2 B | 128 K | Llama 3.2 Community Licence (gated) | Large ecosystem; many fine-tune recipes | Gated download; licence adds attribution and an acceptable-use policy and a large-user clause; legal review needed for cross-client use | about 8 to 12 GB |
| 4 | `google/gemma-3-4b-it` | 4.3 B | 128 K | Gemma Terms of Use (gated) | Good quality per size; multilingual; image input possible later | Gated; custom terms with a prohibited-use policy; vision tower adds weight we do not need | about 11 to 15 GB |
| 5 | `HuggingFaceTB/SmolLM3-3B` | 3.1 B | 64 K | Apache-2.0 | Fully open training recipe and data (best transparency for audits); small; fast | Lower quality than Qwen3-4B on structured output; younger ecosystem | about 8 to 11 GB |

## 3. Scoring (1 = poor, 5 = best)

Weights reflect our needs: licence and privacy first, then output quality, then cost.

| Criterion | Weight | Qwen3-4B-Instruct-2507 | Phi-4-mini-instruct | Llama-3.2-3B-Instruct | gemma-3-4b-it | SmolLM3-3B |
|---|---|---|---|---|---|---|
| Licence fit for cross-client commercial use | 25% | 5 | 5 | 3 | 3 | 5 |
| Instruction following and JSON output | 20% | 5 | 4 | 4 | 4 | 3 |
| Fine-tune ecosystem (PEFT, TRL, recipes) | 15% | 5 | 4 | 5 | 4 | 4 |
| Multilingual coverage of our markets | 10% | 5 | 3 | 4 | 5 | 3 |
| Training and serving cost | 15% | 4 | 4 | 5 | 3 | 5 |
| Transparency (open data and recipe) | 15% | 3 | 3 | 3 | 3 | 5 |
| **Weighted score** | 100% | **4.55** | 4.00 | 3.90 | 3.55 | 4.25 |

## 4. Choice for version 1

**Selected: `Qwen/Qwen3-4B-Instruct-2507`** (decision D-085, Proposed).

- Apache-2.0: one model can serve every client with no per-client licence question.
- Best structured output in the group, which we need for learning lines now and draft splits later.
- Fits QLoRA on one 24 GB GPU (for example an NVIDIA L4: AWS `g6.xlarge`, GCP `g2-standard-8`).

**Runner-up: `HuggingFaceTB/SmolLM3-3B`**, if an audit asks for a model whose training data is fully open, or if serving must run on CPU.

The model is chosen by `FT_BASE_MODEL_KEY` (default `qwen3_4b_instruct`), which looks up `finetuningLangModel_svc/config/base_models.json`. No model id is written in code. Changing the base model needs a new decision row and a new training run; adapters do not carry across base models.

## 5. What would change the choice

- Legal finds a problem with Apache-2.0 weights trained on data of unknown origin → move to SmolLM3-3B (open data).
- The SLM must run on CPU only in production → SmolLM3-3B or a smaller Qwen3 (1.7 B) at 4-bit.
- Quality on the held-out set is below the base model with retrieval only (gate in `18_...` section 8) → keep retrieval (V1 strategy flow) and do not ship the adapter.
