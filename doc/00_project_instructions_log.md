# 00 — Project Instructions Log

Status: **Living record.** Captures every working instruction the product owner has given in chat, so that any new chat or agent can pick up the same ground rules. Append new instructions at the bottom; never delete earlier ones. If an instruction is superseded, mark it `Superseded by I-xx` instead of removing it.

Last updated: 2026-12-11 (IST).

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
| I-37 | Deploy to GCP or AWS (either). The product owner approved the deployment design and any deployment choices the assistant makes. Create the Terraform and GitHub Actions files, and add the GCP option to the project documentation. | Deployment area accepted: `11_...`, D-010, D-024 to D-027. Files in `deployment/` and `.github/workflows/`. Approval covers deployment only; product code still waits for "start" and Gate A. Nothing committed or pushed unless asked. |
| I-36 | Write the Terraform and GitHub Actions scripts for build and deploy. | Phase 1 rule applies: design first. Written as `doc/deployment/11_build_and_deploy_pipeline.md`, `doc/flowDetails/build_deploy_flow.md` and `.drawio`, decision D-024. Terraform and workflow files wait for Gate A approval, then follow the approved design exactly. |

## H. Instructions added on 2026-12-10 (third round: version 1 build)

| ID | Instruction (paraphrased from chat) | How to apply |
|---|---|---|
| I-38 | Build **version 1 now**. The product owner has not read every document yet and asked us to "just go ahead". | Treated as the "start" signal for the V1 demo slice, under the Gate A waiver in D-028. Docs written in this round are the V1 contract. Product-owner review of the docs stays open. Any divergence updates the docs first. |
| I-39 | V1 front end has **two tabs**: **Strategy** and **Optimization**. An **Admin** tab is shown to admins only. | `frontend_svc`. See `architecture/12_v1_demo_build_spec.md` section 4. |
| I-40 | **Strategy** layout. Left half: top 20–30% is **upload** (an Excel file from the local machine). Below it: **stages** (uploading, extracting text, calling LLM, parsing LLM output). Below that: the **AI output** (strategy, splits, line items, insertion orders). Right half: **human-in-the-loop chat**. Top-right button **Approve strategy** opens a confirm pop-up with top-level highlights and two buttons, **Approve** and **Let me review once again** (closes the pop-up, does nothing). On approval, a **final Excel plan** is generated and a **Download** button appears. | Same layout is used for Optimization. |
| I-41 | Strategy input is the **client media brief** (Excel, `00_Media_Brief_IO.xlsx` in the CH031 pack). Two demo use cases are used for demo. The framework must be flexible enough to add more. | Demo use cases are configured, not hard-coded. See spec section 6. |
| I-42 | **Optimization** input is **one file** in V1 (multi-select later). From that file the engine builds **pivot tables** in the background, then runs the optimization analysis. Example: 15 days of campaign data produce the strategy for the next 15 days. The strategy appears bottom-left, with the same HITL chat on the right. The LLM can answer reasoning questions without a new JSON, or regenerate the full JSON when the human asks for a new split. Approval follows the same pop-up and download pattern. | See spec section 7. "Line number file number 2 to 10" is unclear; logged as question Q-054. |
| I-43 | **Storage** is configurable. A **single local-only folder** serves testing and demo when productionisation is not possible. Inside it: one subfolder per service, each with `input` and `output`. Cloud: files in **S3**, records in **Postgres**. The choice is set by environment variables. | `localOnly/` at repo root, git-ignored. See spec section 3. |
| I-44 | **Environments and admin.** Each client gets its own isolated environment (demo tenants: **Nike** and **Target**). A Dentsu consultant (admin) can **switch environments**. Roles: **end user** and **admin**. Admin tab shows analytics, AI ops and governance. Users and passwords are kept in a **data table**; V1 auth stays simple (no SSO). | See spec sections 5 and 8. Security depth is deferred; the audit and traceability trail is not. |
| I-45 | Cover **legal compliance, security, PII, traceability, observability, auditability and explainability** in the build, not only in docs. | Spec section 9 maps each concern to a V1 control and to the governance doc that owns it. |
| I-46 | When in doubt, follow an **earlier team engineering repository** for LLM configuration, provider failover, storage, database and front-end patterns. Its name is **not** recorded here (I-03, I-04). | Use its patterns. Describe them as team conventions, never by name. |
| I-47 | The **Dentsu** name stays canonical for the Dentsu GPT-compatible API. | Provider key `dentsu_gpt`. Variables from `06` (`LLM_*`). |

## I. Instructions added on 2026-12-10 (fourth round: LLM provider)

| ID | Instruction (paraphrased from chat) | How to apply |
|---|---|---|
| I-49 | Create the PostgreSQL database with a version suffix (`_v1` now, `_v2` for the next version), with a script that creates it and runs the migrations (the owner has PG admin). Write the Dockerfiles needed before deployment. | Database `media_engine_v1` by `deployment/db/create_database.ps1` (D-049). Dockerfiles at `<svc>_svc/Dockerfile`, build context repository root (D-050). Design in `doc/deployment/13_database_and_container_images.md`. |
| I-48 | We are supposed to use **OpenRouter**. OpenRouter is one more LLM adapter, alongside the Dentsu GPT-compatible gateway, AWS Bedrock and the other adapters (Google Vertex AI, mock). | Add an `openrouter` adapter (`12` section 10.2a; flow `flowDetails/llm_adapter_failover_flow`). Each container chooses its adapter by `LLM_PROVIDER`. Which adapter is the demo primary is proposed in D-048 (Q-060). Code waits for approval of these docs (Phase 1 rule). A data-processing check comes before any real client data (Q-061). |
| I-50 | Approved: the LLM adapter docs and code plan (I-48, D-047, D-048), and the database and container docs (I-49, D-049, D-050). | Accepted. Q-061 (processor check) still applies before any real client data goes to OpenRouter. |
| I-51 | Rename the display name "Human in the loop" to **"Review and approval"**. | Applied to the UI header and to doc titles and text. File names and the acronym HITL in identifiers are unchanged. |
| I-52 | The OpenRouter key is in the env file under the name `OpenRouter_APIkey`. Map the adapter to that name. | The adapter reads `OpenRouter_APIkey` (D-051). The key lives only in git-ignored `.env` files, never in docs or templates. |
| I-53 | Optimization input is a **campaign folder**: the user chooses the media brief and every flat CSV file of one campaign (server folder). Each CSV becomes a DataFrame. The KPI set is config per objective; every metric the files support is computed (brute force), and the model is told the suggested metrics. The model proposes insertion orders and line items; the planner chats, approves, and downloads them. Every object is traced by ID. Build without waiting for approval. | Design in `doc/data/optimization_campaign_folder_v1.md`; flow in `doc/flowDetails/optimization_run_flow.md`; decisions D-052 to D-056. The campaign data moved to `localOnly/general/inputs/...`; the optimization container reads it through `CAMPAIGN_FOLDERS_ROOT`. |
| I-54 | Use **OpenRouter for all LLM calls**, with the values supplied by the owner: `OPENROUTER_API_TYPE=openai`, `OPENROUTER_ENDPOINT`, `OPENROUTER_MODEL` and `OPENROUTER_API_KEY` (the key itself stays in git-ignored `.env` files). Learn the usage pattern from the team's earlier engineering conventions (I-03, I-46). | `platform_svc/src/platform_svc/llm/openrouter.py`; decision D-058. Mock remains for tests only. The key is never written to a tracked file or to these docs. |
| I-55 | Change the **frontend theme** to the palette of the team's flow diagrams. Layout: **left 70%** shows the strategy or optimization work (input, stages, AI output); **right 30%** is the chat (review and approval). | Plain CSS variables and a 7fr/3fr grid in `frontend_svc/src/styles/app.css`; decision D-057. |

## J. Instructions added on 2026-12-11 (strategy service: media brief refinement)

| ID | Instruction (paraphrased from chat) | How to apply |
|---|---|---|
| I-56 | The strategy service takes a **media brief** as input. Each format gets its own text extractor; V1 is **Excel only**: every worksheet becomes one **DataFrame** and all text goes to the model. The model gives **one suggestion** that combines its own knowledge, the **whole playbook** and a **historical memory table** fetched by **domain** (first round: a simple domain match placed in the prompt as a dynamic placeholder). Create a **synthetic historical memory table** of **50 campaigns**: company, brand, domain, subdomain, campaign id, period (start, end, duration), allocation matrix (9 elements), top KPIs, KPI values achieved, and **learnings of 5 to 10 lines** (what went well and what did not). Pipeline in three stages: AI refinement, **review and approval chat** (a Dentsu planner adds context or redirections, the model refines or not), final output. Outputs: (1) the **refined media brief**, same worksheets and cells, changed values plus new cells with the **reasoning (3 to 6 lines)**; (2) an **insertion-order matrix** 3×3 (search, social, programmatic × awareness, consideration, conversion) as percentages (sum 100) and as budget (sum = total budget from the brief), with a justification for each of the 9 cells and the 6 totals; (3) **line items**, 2 per insertion order, split by geography, device and creative, each with a 3 to 6 line domain justification. A brief with N worksheets gives N + 2 worksheets. Use the simplified DS01 pack for testing. Build in the four top-level containers; the archive is reference only. Keep it simple. | Design `doc/data/strategy_brief_refinement_v1.md`; flow `doc/flowDetails/strategy_run_flow.md` and `.drawio`; decisions D-060 to D-065. Code in `strategy_svc` and `frontend_svc`. Test data `localOnly/general/inputs/CH031_DV360_Synthetic_Datasets/DS01_NorthwindSnacks_US_Awareness_simplified`. |


## K. Instructions added on 2026-12-11 (optimization version 2, parked)

| ID | Instruction (paraphrased from chat) | How to apply |
|---|---|---|
| I-57 | Write **version 2** of optimization as **documentation only**, clearly named as version 2 and **not to be touched anytime soon**. V2 shows **graphs** once the KPIs and insights are analysed: KPI planned, KPI achieved, current pace, current performance and more. The chat is no longer fixed in the right 30%: it is an **openable chat at the bottom right**; when open it pushes the content to the left 70%; it can be **minimised** so the planner can study the graphs. The model gives **three strategies or optimizations instead of one**. Add any other V2 ideas from the whiteboard photos and the docs. **No coding.** | `doc/architecture/17_v2_parked_optimization_insights_and_three_options.md`; flow `doc/flowDetails/v2_parked_optimization_insights_flow.md` and `.drawio`; decisions D-066 to D-073 (Proposed); questions Q-068 to Q-077. File names carry `v2_parked`. No code, config, prompt or migration changes until the owner reopens V2. |

## L. Instructions added on 2026-12-11 (enterprise release-readiness checklist)

| ID | Instruction (paraphrased from chat) | How to apply |
|---|---|---|
| I-58 | Create a robust **enterprise release checklist** covering legal, compliance, PII, data privacy, data security, traceability, observability, auditability, explainability, guardrails, governance, testing, validation, documentation, cybersecurity and anything else missing. One Excel workbook per area with sub-sections, priority and details, kept untouched in a **template folder**. Each assessment is a new **date-timestamped folder** whose copies add **Status** (complete, partially complete, incomplete) and **Comment**. Examples: names and email ids are masked before data reaches Dentsu; no column combination can expose a person; data is hosted in the country where it originated. Five to ten files plus more sections as needed. The hackathon presentation will include it (the team handles the slides). | `releaseChecklist/` (template, runs, tools); design `doc/governance/17_release_readiness_checklist.md`; decisions D-074, D-075. |

## M. Instructions added on 2026-12-11 (optimization version 1 finalization)

| ID | Instruction (paraphrased from chat) | How to apply |
|---|---|---|
| I-59 | Finalize **optimization version 1** and fill the documentation (Markdown and draw.io: ERD, API list, payload samples, flows). Test input: the simplified DS01 folder. Pipeline input: the finalized media brief (strategy output) with insertion orders and line items, SDF, and in v1 only **creative, device and geography** files. Build **pivot tables per dimension** (no merging of geography, device, creative, gender) and their KPIs, then the LLM. **Programmatic (DV360) only.** Outputs: (1) analysis to date (budget used and left, splits by strategy and funnel layer, what works and what does not); (2) is a change necessary: **very necessary / can optimize / no need**; (3) **5–10 lines of reasoning** backed by KPI numbers, the playbook and the historical memory; (4) the new assignment matrix of insertion orders and line items. Then **human-in-the-loop chat** (real-time client input), approval, and an **optimized strategy file**. **Historical memory table** (brand, domain, subdomain, period, KPI situation, reason, action, verbose reasoning, checkpoint day such as day 7 or 15), **40–50 synthetic rows**, fetched by similar domain; **one new row after every approved run**. Show the output in major blocks as in the whiteboard images. "No need to wait for my document approval. Continue with the code." | Design `doc/data/optimization_v1_pipeline.md`, memory `doc/data/optimization_memory_v1.md`, flows `doc/flowDetails/optimization_v1_flow.*` and `optimization_v1_review_memory_flow.*`; decisions D-076 to D-084. Code in `optimization_svc`, `platform_svc` (playbook reader, brief vertical, approval hook) and `frontend_svc` (`OptimizationOutput.jsx`). Approval waiver for these docs given by the owner. |
| I-60 | Keep **robust documentation of the API, the database and everything developed**, and make **traceability, explainability, observability, governance, guardrails and auditability** robust. | `doc/governance/19_optimization_v1_controls.md` (control → code → evidence → test); `doc/api/09_api_contract.md`, `doc/api/api_payload_samples_v1.md`, `doc/data/07_data_model_erd.md`, `doc/data/erd_media_engine_v1.drawio`, `doc/data/data_dictionary_v1.md`. Applies to every future change. |

## N. Instructions added on 2026-12-11 (domain small language model)

| ID | Instruction (paraphrased from chat) | How to apply |
|---|---|---|
| I-61 | Add an **internal, domain-specific small language model (SLM)**, fine-tuned periodically on the **learnings** of past campaigns, as a value addition on top of the challenge. It assists the strategy now and may propose strategies later. It keeps **only domain, subdomain, campaign time and learnings**: no company, no brand, no company details, because one model serves many companies and one company's learnings must not leak to another. In the folder `finetuningLangModel_svc`, create subfolders, configs, docs, designs and basic code; shortlist 3 to 5 Hugging Face models with a comparison table and pick one; build the extraction pipeline. **Version 1 is built, not run.** | Design `doc/architecture/18_domain_slm_finetuning_v1.md`; models `doc/architecture/19_slm_base_model_comparison.md`; privacy `doc/governance/18_slm_learning_anonymisation.md`; flow `doc/flowDetails/slm_learning_extraction_flow.md` and `.drawio`. Decisions D-085 to D-090 (Proposed). Questions Q-084 to Q-088. No real client data enters the pipeline until Q-084 is answered. |

## O. Instructions added on 2026-12-11 (front-end refresh and data-backed answers)

| ID | Instruction (paraphrased from chat) | How to apply |
|---|---|---|
| I-62 | Refresh the front end: remove the demo banner; put Strategy, Optimization and Admin in the blue top bar; user shown as a round avatar with initials that opens profile and log out; more modern, less mundane UI; four-layer labels not as old pills; four layers realigned; do not touch the stage strip; remove the channels × stages card; strategy channel moves against the client brief on the right of the executive summary; campaign folder card compact with the run button beside the picker; remove "no cross-dimension merge"; memory shows domain only (no brand, no subdomain) with checkpoint, verdict, situation, action; fix the empty guardrail rows; proposed changes numeric (amount, from, to) with each item's justification beside it; pin the "Proposed optimization" heading; chat input floats; chat answers greetings in kind; the planner's instructions take priority; channel split justifications data-backed. | `frontend_svc/src` (TopBar, App, FourLayers, OptimizationOutput, StrategyPlan, PlanSections, UploadPanel, ChatThread, styles); prompts `strategy_plan.md`, `strategy_chat.md`, `optimization_plan.md`, `optimization_chat.md`; `optimization_svc/.../payload.py` MEMORY_FIELDS. Screens in `frontend_svc/doc/screens.md`. Decisions D-093, D-094. |

## P. Instructions added on 2026-12-11 (presentation: platform uniqueness)

| ID | Instruction (paraphrased from chat) | How to apply |
|---|---|---|
| I-63 | Make slide-ready images (flowchart blocks) that show what we do for PII, legal, compliance and data privacy (slide 1), data security and cyber security (slide 2), then traceability, observability, auditability and explainability (slide 3, bullets if a flowchart does not fit). Add 10–20 likely judge questions (easy, medium, challenging) with top-level answer hints as Excel, and a 16-section outline. Governance guardrails must include per-user and per-client token and cost limits set by the admin. | Files in `presentation/uniqueness/`. Each claim is marked built or designed, checked against code. Usage quotas proposed as guardrail G-21 in `doc/governance/11_governance_guardrails.md` (decision D-095, Proposed); no code until approved. |

## Q. Instructions added on 2026-12-11 (optimization proposed changes as increase / decrease)

| ID | Instruction (paraphrased from chat) | How to apply |
|---|---|---|
| I-64 | In optimization, show proposed changes as **increase and decrease** rather than moves from one line item to another. One section lists the line items that need an **increase**, marked **red** (they need attention); another lists those that **decrease**, in a colour that is neither red nor green. Each row: line item, two numbers (current and next budget) and the justification. **Top 4** each; fewer when fewer change. | `frontend_svc/src/components/OptimizationOutput.jsx` (`budgetShifts`, `ShiftList`), `.shift-*` styles in `app.css`, `VITE_OPT_TOP_CHANGES` in `frontend_svc/.env.example`; screens `frontend_svc/doc/screens.md`; pipeline `doc/data/optimization_v1_pipeline.md` §11. Decision D-096 (supersedes D-093). |
| I-65 | **Tighten the optimization prompt** so each line item's justification matches its own direction and amount (increase lines say why more, decrease lines say why less). | Prompt `optimization.v4` rule 10 and the chat prompt; strict repair check and post-reconcile alignment in `optimization_svc/src/optimization_svc/services/proposal.py`; doc `doc/data/optimization_v1_pipeline.md` §7. Decision D-097. |

## R. Instructions added on 2026-12-11 (value additions: UTM checker and affiliate dashboard; admin restyle)

| ID | Instruction (paraphrased from chat) | How to apply |
|---|---|---|
| I-66 | From the team-lead pitch PDF in `valueAddition/`, build the **two ideas** (Smart UTM Tracking Checker, Affiliate Marketing Dashboard) as **sub-services in two subfolders**, each with sample data, a sample pipeline and a sample output, rule-based or AI-based. **Do not touch the existing services** or the stable version, and **do not wire to the front end yet**. Add simple, clear documentation, preferably draw.io. Wiring follows only after the owner approves. Separately, make the Admin **Analytics, AI Ops and Governance** views look better. | Sub-services in `valueAddition/utm_tracking_checker/` and `valueAddition/affiliate_dashboard/` (standard library only, own config, data, output, tests). Design `doc/architecture/20_value_addition_utm_and_affiliate.md`; flows `doc/flowDetails/utm_tracking_checker_flow.*` and `affiliate_dashboard_flow.*`. Decisions D-098 to D-100 (Proposed), D-101 (admin restyle, front end only). Questions Q-089 to Q-092. |

## S. Instructions added on 2026-12-11 (ML and deep learning in the strategy service)

| ID | Instruction (paraphrased from chat) | How to apply |
|---|---|---|
| I-67 | Add **machine learning and deep learning** to the mostly-LLM strategy service, so the pipeline mixes ML/DL, rules and LLM. Build a **synthetic history** (about **1,000 rows**, **20 to 25 columns**: domain, subdomain, start date, day of week, time of day, device, gender, geography and more) and a **forecast** that says "start on a different date, but not too far off". Values extracted from the media brief feed the model; its output goes with the prompt to the LLM, which folds it into the strategy (a multi-agent system). Suggest the **top 2 to 3 models** and **build all of them**; recommend a **neural network** for timing, line items or optimization. Expose the ML as a **tool**, but call it first as a **deterministic fixed pipeline step in parallel**. **Keep it only if it adds about 5 to 10 seconds; drop it if it adds 30 to 60.** The owner said to go ahead with the coding while reading the suggestions. | Design `doc/architecture/21_ml_timing_forecast_v1.md`; flow `doc/flowDetails/ml_timing_forecast_flow.md` and `.drawio`. Code `strategy_svc/src/strategy_svc/ml/`. Measured 2.7 to 4.8 s added per run, so kept (D-104). Decisions D-102 to D-106 (Proposed). Question Q-093. |
