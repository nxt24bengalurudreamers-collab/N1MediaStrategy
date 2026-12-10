# Chat Handoff — Media Strategy & Optimization Engine

Date: 2026-12-10 (IST). Purpose: everything to carry into the next chat. Read this file first, then `CLAUDE.md`, then `doc/00_project_instructions_log.md`.

---

## 1. What the project is

- Challenge CH031, "AI MEDIA STRATEGY & OPTIMIZATION" (NXT24 2026).
- Two use cases:
  - **UC-1 Strategy (Flow 1):** client brief (Excel, docx or PDF) → upload → extract needed info → LLM → strategy JSON → HITL chat and refine → final plan (Excel).
  - **UC-2 Optimization (Flow 2):** analytics output (Excel, DV360 and others) → insights and KPIs → LLM → optimization strategy JSON → HITL chat and refine → optimization plan to ad platforms (manual apply in V1).
- Product name in docs: "Media Strategy & Optimization Engine".
- Current phase: **Phase 1, documentation-first (80% design).** No product code. Code starts only after the product owner says "start" and approves the design (**Gate A**).

## 2. Working rules set by the product owner (binding)

Full list with IDs: `doc/00_project_instructions_log.md` (I-01 to I-35). The ones that matter most:

- Docs first. Fix about 80% of design before code. Then 80% code, then end-user validation, then V2 PRD, then refinement.
- Design docs must carry production detail: API payloads, schema, table and database names, primary and foreign keys.
- Everything configurable is an environment variable. No rebuilds to change a model, threshold or endpoint.
- Four-layer AI output, never fewer: observed, analysed, proposed, justified (why).
- Pushback at any layer, and human approval before anything changes live.
- Cover legal, privacy, PII, security, traceability, auditability, explainability, observability, governance and guardrails.
- Domain-people questions go in a CSV the owner can take and return.
- Never name the inspiration repository (an earlier synthetic research engine project) in any file in this repo.
- Photos go in `doc/architecture/` and are renamed by content.
- Keep the repo self-contained.

## 3. Repository state (as of close)

Path: `C:\project_files\MediaStrategy_Optimization_nxt24_26`

| Area | What is there |
|---|---|
| Root | `CLAUDE.md` (bootstrap rules), `AGENTS.md`, `README.md`, `.gitignore` (merged; keeps `*.mp4` and `*.potx`), `req.txt` (empty), `start.bat` (empty, not mine), `archive/` (this file) |
| `doc/` | 00 instruction log; 01 product scope; 02 philosophy and phases; 03 glossary; `DOCUMENTATION_LAYOUT.md`; `DOC_INDEX.csv` (43 rows, all resolve); `decisions/decision_log.md` (D-001 to D-023); `questions/domain_expert_questions.csv` (44 questions, 15 P0); `architecture/` (04 system, 05 AI layer, 06 env vars, `system_context.drawio`, 10 whiteboard photos renamed by content); `data/` (07 ERD and table specs, 08 dataset contract); `api/09_api_contract.md`; `deployment/10_cloud_deployment_plan.md`; `governance/` (11 guardrails, 12 compliance, 13 HITL, 14 traceability, 15 testing and feedback, 16 suggestions, `recommendation_lifecycle.drawio`); `flowDetails/` (strategy, optimization and feedback flows, each `.md` and `.drawio`); `inputs/README.md` (source register); `progress/2026-12-10_progress.md`; a README in every doc subfolder |
| `frontend_svc/`, `platform_svc/`, `strategy_svc/`, `optimization_svc/` | Service README and subfolder READMEs (src, prompts, config, migrations, tests, tools, fixtures, doc). No code yet. `platform_svc/` also holds the challenge PDF, playbook, dataset zip, Dentsu PowerPoint template and video |
| `deployment/` | Subfolders with READMEs: env, infra (modules, envs/dev, envs/demo), pipelines, scripts, runbooks. No runnable files yet |
| `tools/` and `.github/workflows/` | READMEs only. `tools/answer_key_harness/` is the test-only harness design |

Git: the repo is a git repository with one commit ("Initial commit") and staged files. **Nothing was committed by me.**

## 4. Decisions proposed (all awaiting Gate A)

Full detail: `doc/decisions/decision_log.md`.

- D-001 one engine with two use cases sharing the platform.
- D-002 four containers as created; `platform_svc` holds shared services.
- D-003 one PostgreSQL database, one schema per container (`platform`, `strategy`, `optimization`).
- D-004 AI proposes only; no write-back in V1 or V2 without a new decision (`FEATURE_WRITEBACK=false`).
- D-005 shared code copied into each container at build time in V1.
- D-006 four-layer reasoning record in `reasoning_traces`.
- D-007 polymorphic links (`target_type` + `target_id`) validated by the app.
- D-008 all arithmetic in code; LLM explains and proposes within limits.
- D-009 V1 uses file uploads, no live connectors.
- D-010 Terraform; target AWS ECS Fargate, RDS, ALB, S3, Secrets Manager (cloud choice still open).
- D-011 API paths `/api/<svc>/v1/…`; fixed error envelope.
- D-012 weighted single KPI: 0.6 primary + 0.3 secondary + 0.1 guardrail health (weights to confirm).
- D-013 mock LLM only in local and dev.
- D-014 the pack is synthetic; legal gates G-A to G-E apply before real client data.
- D-015 feedback scale 1 (very bad) to 5 (very good); 15-scenario set.
- D-016 auth stub in V1; OIDC later.
- D-017 answer key is a test oracle only; the product never reads it.
- D-018 approval matrix and thresholds from the playbook, configurable, to be confirmed.
- D-019 timeline conflict recorded (see C-01).
- D-020 Excel export of final strategy plan and optimization plan in V1 (`FEATURE_EXPORT_XLSX=true`).
- D-021 optimization follows Flow 2 (insights → LLM → optimization strategy JSON → HITL → plan).
- D-022 learning DB and memory are V2; V1 keeps no memory table.
- D-023 brief upload accepts `.xlsx`, `.docx`, `.pdf` (briefs); IO workbooks `.xlsx`.

## 5. Open conflicts (need the product owner)

| ID | Conflict |
|---|---|
| C-01 | Challenge asks for a 24-hour prototype; owner plans about 2 hours for V1. Which is the target? (Q-035) |
| C-02 | Whiteboard says "3 use cases × 5 feedback = 15 scenarios"; the product has 2 use cases. What is the third? (Q-034) |
| C-03 | Folder name. The owner renamed `deployement/` to `deployment/`. Docs still say `deployement/` in many places. Which name stays? (Q-036) |

## 6. Domain questions to send (`doc/questions/domain_expert_questions.csv`)

44 rows. The P0 ones block Gate A. Highlights:

- Users and markets (Q-001, Q-002); which decisions the strategy outputs (Q-003); KPI per objective (Q-004).
- Privacy regimes and LLM data terms (Q-005, Q-006); approved LLM provider and region (Q-007); identity provider (Q-008).
- Cloud account, region and approved services (Q-009, Q-010).
- Rule confirmations: pacing band and KPI index threshold (Q-013); approval matrix (Q-014); restricted categories (Q-017); AI impact assessment (Q-025).
- Retention (Q-022); governance steward (Q-040).
- New from the second round: whether the loop in Flow 1 is V1 refinement or V2 learning (Q-041); whether Flow 2 pushes to ad platforms or stays manual (Q-042); accepted brief formats (Q-043); Excel layouts for the two plans (Q-044).

## 7. Whiteboard and challenge facts to keep

- **Flow 1 (basic):** client brief → upload → extract needed info → LLM → strategy JSON → HITL chat and refine → final plan.
- **Flow 1 with loop and learning:** a loop from extracted info back to the LLM (label handwritten as "Value" or "Valum", meaning unclear); final plan (Excel) feeds a learning DB; analytics output → insights and KPIs → LLM.
- **Flow 2:** analytics output (Excel, DV360 and others) → insights and KPIs → LLM → optimization strategy → HITL → optimization plan to ad platforms; memory box fed back to the LLM.
- **V1 items on whiteboard:** weighted single KPI; budget exceeded or pending; feedback period for V1; 15 scenarios as dots on the quadrant chart; SME playbook or guide.
- **V2 items on whiteboard:** five test cases per scenario; consultancy in step 1 (closed loop); masked chatbot with historical learning; memory of historical runs; time-evolution quadrant chart.
- **Challenge must-haves:** allocations within budget; explanations linked to data; assumptions labelled; observed separate from projected; human approval before live changes; approval history.
- **Playbook rules to keep:** pacing band 90 to 110%; KPI index good at 0.95 or above; viewability ≥ 70%; IVT ≤ 2%; brand-unsafe ≤ 0.5%; step size ≤ 20% per change; minimum data volume about 30 conversions or about 1,000 spend; four quadrants Q1 to Q4; TikTok not available in India.
- **Dataset pack:** 30 datasets DS01 to DS30 across 10 markets; `_answer_key/` is a test oracle only; DS24 is Ganga Fresh, IN, awareness, INR 5,220,000, 30-day flight.

## 8. Whiteboard photos (`doc/architecture/`, renamed by content)

- `flow1_client_brief_to_final_plan.jpg`
- `flow1_brief_to_plan_with_analytics_loop.jpg`
- `flow1_learning_db_and_insights.jpg`
- `flow2_optimization_strategy_and_memory.jpg`
- `end_to_end_strategy_to_audit_loop.jpg`
- `channel_mix_trees_and_markets.jpg`
- `quadrant_chart_and_ai_tool_review.jpg`
- `quadrant_mapping_v1_scope_notes.jpg`
- `sme_playbook_v1_v2_roadmap.jpg`
- `testing_legal_governance_checklist.jpg`

Handwriting is uncertain in three places (the loop label, what Flow 2 sends to ad platforms, and the brief formats). These are questions Q-041 to Q-043. Personal details written on the Flow 1 photos are deliberately not recorded anywhere.

## 9. Things to check before or at the next start

1. **Git staged the dataset pack and the answer key.** Three files under `doc/data/CH031_DV360_Synthetic_Datasets/…/_answer_key/` are staged, along with the zip and the extracted CSVs. The answer key should not ship in the product repo. Decision pending: unstage, or keep. I did not change the index.
2. **The dataset pack sits inside `doc/data/`.** It should move out of `doc/`. Pending.
3. **`C:\c` is a leftover folder.** My first scaffold run wrote into `C:\c\project_files\…`. I moved the content and removed that copy. The empty `C:\c` folder could not be deleted (system-protected); delete it by hand.
4. **The README in `deployment/`** came from the scaffold. Docs still reference `deployement/` (see C-03).
5. **Duplicate photos:** the first and second batches overlap. Seven of the ten match earlier reads.
6. **The `deployment/`, `start.bat`, `req.txt` and the `.gitignore` root file** were partly created or changed outside my work. Check before relying on them.

## 10. Next steps (in order)

1. Product owner reviews `doc/` and answers the P0 questions; resolves C-01, C-02, C-03; decides on the answer-key staging.
2. Gate A: product owner approves the design (or requests changes, logged in `decision_log.md`).
3. Phase 2 (after "start"): scaffold the service folders for real (`src`, `migrations`, Dockerfiles, compose file, env templates), then the numeric pipeline checked against the DS24 answer key, then UC-1 and UC-2 slices with four-layer traces, approval and Excel export, then deploy the same images to dev.
4. Phase 3: SMEs rate the 15 scenarios; V2 PRD from feedback.

## 11. Conventions for the next chat

- Read `CLAUDE.md`, then `doc/00_project_instructions_log.md`, then `doc/DOC_INDEX.csv`.
- Any change to a document under `doc/` updates `DOC_INDEX.csv` in the same change.
- Every `.drawio` is one flow per file, with a legend and explicit error exits.
- New decisions go to `decision_log.md` as Proposed. New domain questions go to the CSV.
- Progress notes go in `doc/progress/YYYY-MM-DD_progress.md`.
- Do not commit or push without asking.
- Do not mention the inspiration repository by name anywhere in this repo.

## 12. Memory notes in the assistant's memory folder

- `feedback_docs_first_no_code_until_approved.md` — working rules.
- `project_media_strategy_engine.md` — project state and open conflicts.
- `MEMORY.md` — index of the two above.
