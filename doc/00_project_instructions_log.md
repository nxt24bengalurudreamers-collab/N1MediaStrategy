# 00 — Project Instructions Log

Status: **Living record.** Captures every working instruction the product owner has given in chat, so that any new chat or agent can pick up the same ground rules. Append new instructions at the bottom; never delete earlier ones. If an instruction is superseded, mark it `Superseded by I-xx` instead of removing it.

Last updated: 2026-12-10 (IST).

---

## A. Scope of this build

| ID | Instruction (paraphrased from chat) | How to apply |
|---|---|---|
| I-01 | Build a **Media Strategy & Optimization Engine**. Two use cases: **Strategy** (plan a media mix before launch) and **Optimization** (explain in-flight changes and propose updates for human approval). | Every doc and code decision maps to one of these two use cases or to the shared platform. |
| I-02 | Align on approach **before** solving the problem. Do not jump into code. | Docs first. No product code until the product owner says "start" and approves the documented contract. |
| I-03 | Take inspiration from one of the team's earlier engineering repositories for folder layout, agent files and documentation practice. (Name intentionally not recorded in this repo; see I-04.) | Reuse the *structure* (CLAUDE.md bootstrap, DOC_INDEX.csv, flowDetails, drawio flowcharts, progress tracking). |
| I-04 | **Never mention** where the inspiration came from. Nothing in this repo may name or link another repository or project that was used as a reference. | Keep the repo self-contained. Refer only to "our conventions" or to the documents in this repo. |

## B. Development philosophy

| ID | Instruction | How to apply |
|---|---|---|
| I-05 | Top-level philosophy: fix **~80%** first. Documentation → design → 80% working code → end-user validation → V2 PRD → refinement. | See `02_development_philosophy_and_phases.md`. |
| I-06 | The design document must carry **production-level detail**: API payloads, schema, table names, database names, primary keys, foreign keys, and more. | See `07_data_model_erd.md` and `09_api_contract.md`. |
| I-07 | Decide the **containers** at top level. The product owner has already created them and is open to changes. | Containers: `frontend_svc`, `platform_svc`, `strategy_svc`, `optimization_svc`, `deployement`. See `04_system_architecture.md`. |
| I-08 | Code in V1 must be **very simple and not robust**, doing the whole task at minimal level. | Scope for the 2-hour slice is in `01_product_vision_and_scope.md`. |
| I-09 | **Everything configurable through environment variables**, to avoid rebuilds. | See `06_config_env_vars.md`. No hard-coded model names, thresholds, budgets or endpoints. |
| I-10 | Only **one deployment folder** in the repo (`deployement/`), though extra folders are allowed when needed. | Deployment artefacts live in `deployement/`. |
| I-11 | The team is **not cloud experts**. The solution must be **end-to-end cloudifiable**; the assistant leads the deployment thinking. | See `doc/deployment/10_cloud_deployment_plan.md`. Prefer boring, well-documented managed services. |
| I-12 | Platform structuring and the AI design are brainstormed **in parallel** by the product owner. | Mark these areas as "proposal, to be reviewed" in `decision_log.md`. Do not treat them as final. |
| I-13 | Time budget is about **2 hours** for V1. Quick iteration. | Keep docs tight. Cut scope rather than quality of the core loop. |
| I-14 | Sequence: 80% documentation → 80% accurate code and prompts → validation by end users → V2 product requirements and feedback → refinement. | Tracked as phases in `02_development_philosophy_and_phases.md`. |

## C. Cross-cutting product must-haves ("what makes us stand out")

| ID | Instruction | How to apply |
|---|---|---|
| I-15 | Build a **testing framework**, proper **end-user validation and feedback** framework, and capture **internal subject-matter-expert (SME) opinion**, then close the loop into platform improvement. | `governance/15_testing_validation_feedback_loop.md`, `doc/flowDetails/feedback_loop_flow.drawio`. |
| I-16 | Cover **legal compliance, data privacy, PII, security and data security**, with approval gates. | `governance/12_compliance_privacy_security.md`. |
| I-17 | Cover **traceability, auditability, explainability, observability** and **AI ops** analytics. Every AI output must carry traces and reasoning. | `governance/14_traceability_explainability_observability.md`. |
| I-18 | AI output is layered into **four** parts, not three: (1) **what it observed**, (2) **what it analysed**, (3) **what it proposes**, (4) **why it proposes it**. | Stored as `reasoning_traces` with a `layer` column. See `14_...` and `05_ai_agent_and_llm_layer.md`. |
| I-19 | Include **pushback** (users challenge the AI at any layer) and **human-in-the-loop approval** before anything proceeds. | `governance/13_hitl_pushback_approval.md`, `doc/governance/recommendation_lifecycle.drawio`. |
| I-20 | Build the **complete product**, not only the core feature: API documentation, entity-relationship diagrams, and other aspects. | `doc/api/`, `doc/data/`, `doc/governance/16_suggested_additions.md`. |
| I-21 | Give **suggestions** on what more a comprehensive product needs. | `governance/16_suggested_additions.md`. |
| I-22 | **Governance and guardrails** must not be missed. | `governance/11_governance_guardrails.md`. |
| I-23 | Anything needed from **domain people** goes into a **CSV** so the product owner can collect answers and return them. | `doc/questions/domain_expert_questions.csv`. |

## D. Documentation and working rules

| ID | Instruction | How to apply |
|---|---|---|
| I-24 | Record **all instructions from this chat** as documentation, so that new chats do not miss them. | This file. `CLAUDE.md` points to it, so every new agent session reads it. |
| I-25 | Flowcharts are drawn in **draw.io** (`.drawio`). Markdown holds the rest. | One flow per `.drawio` file. Each node short and action-oriented. Decision gates are diamonds with Yes/No edges. |
| I-26 | Keep docs and code in sync. Documentation is the approved design contract. | Change docs first, then get approval, then change code. |
| I-27 | Work in a **flat, indexed** doc layout with a `DOC_INDEX.csv`. | See `DOCUMENTATION_LAYOUT.md`. |
| I-28 | When the product owner says it is a hackathon statement, the **official challenge statement** is the source of truth for scope. | Challenge CH031 ("AI Media Strategy & Optimization Engine") is referenced in `01_product_vision_and_scope.md`. |

## E. Inputs and pending items

| ID | Instruction | Status |
|---|---|---|
| I-29 | Whiteboard **photos** and more will be shared. Wait for them where needed. | Four+ photos are already in `platform_svc/doc/architecture_And_Design/`. More expected. Register in `doc/inputs/README.md`. |
| I-30 | Start the **first round of thinking** now (photos can be added later). | Done in this round. See `doc/inputs/README.md` for what was read. |
| I-31 | The product owner has a **shared dataset zip** and **challenge PDF** in `platform_svc`. | Recorded in `doc/data/08_dataset_contract_dv360.md` and `doc/inputs/README.md`. |

## F. Open conflicts raised during alignment

| ID | Conflict | Owner to resolve |
|---|---|---|
| C-01 | Challenge says "working prototype within **24 hours**"; product owner says about **2 hours** left for V1. | Product owner. Plan assumes the 2-hour slice and the 24-hour deliverable are separate milestones. |
| C-02 | Whiteboard says "**3 use cases × 5 feedback = 15 scenarios**"; the product has **2** use cases (Strategy, Optimization). | Product owner: is the third use case the Diagnose/Quadrant flow, a Pre-launch QA flow, or something else? |
| C-03 | Folder name `deployement` looks like a typo of `deployment`. | Product owner: keep as-is or rename. Docs currently use `deployement/`. |

## G. Instructions added on 2026-12-10 (second round)

| ID | Instruction | How to apply |
|---|---|---|
| I-32 | New whiteboard photos are placed in `doc/architecture/`. Review them and rename each by its content. | Done. Ten photos renamed by content (see `doc/inputs/README.md` section 3). Future photos follow the same rule. |
| I-33 | The challenge use case is "AI MEDIA STRATEGY & OPTIMIZATION" (CH031). | Product name in docs stays "Media Strategy & Optimization Engine"; the challenge title is quoted where the challenge is cited. |
| I-34 | Flow 1 (strategy) and Flow 2 (optimization) on the whiteboard are the basis of the run flows. Strategy and optimization each end in a plan file (Excel export) after HITL chat and refinement. | Reflected in `01_...` section 3, `06_...` (export flag), `09_...` (export endpoints), and the optimization flow. Decision D-020, D-021. |
| I-35 | Learning DB and memory feed back into the LLM. | V2 (historical memory) per whiteboard; design kept in `05_...` section 7. Decision D-022. |
| I-36 | Write the Terraform and GitHub Actions scripts for build and deploy. | Phase 1 rule applies: design first. Written as `doc/deployment/11_build_and_deploy_pipeline.md`, `doc/flowDetails/build_deploy_flow.md` and `.drawio`, decision D-024. Terraform and workflow files wait for Gate A approval, then follow the approved design exactly. |
