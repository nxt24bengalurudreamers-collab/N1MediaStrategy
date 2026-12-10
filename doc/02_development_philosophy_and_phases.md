# 02 — Development Philosophy and Phases

Status: **Proposal for alignment.** Source: product owner instructions I-05, I-06, I-08, I-13, I-14 (see `00_project_instructions_log.md`).

## 1. Philosophy

1. **80% first.** Get 80% of the design right before writing code. Get 80% of the code right before polishing.
2. **Documentation is the contract.** Docs describe the approved behaviour. Code follows docs. Any divergence means the doc changes first, then the code.
3. **Production-level detail early.** API payloads, schema, table and database names, primary and foreign keys, and container boundaries are decided in Phase 1, not discovered in Phase 2.
4. **Configuration over code.** Models, thresholds, budgets, endpoints and feature switches live in environment variables. Changing them must not require a rebuild.
5. **Thin slice, end to end.** Prefer one complete path (upload → analyse → recommend → approve → audit) over many half-built features.
6. **Validate with users early.** End-user and SME feedback decides V2, not our assumptions.
7. **Cloud-ready from day one.** Every container is built, configured and deployed the same way locally and in the cloud.

## 2. Phases

| Phase | Goal | Output | Time (proposed) | Gate to next |
|---|---|---|---|---|
| **0. Alignment** (done) | Agree approach, containers, use cases | Instruction log, this doc set, challenge mapping | ~30 min | Product owner reviews |
| **1. Design (80%)** | Production-level design: scope, architecture, data model, API, deployment, governance, flows | Docs in `doc/`, `.drawio` flows, questions CSV, decision log | ~60 min | **Gate A**: product owner approves the contract |
| **2. Build (80%)** | Thin vertical slice in the four containers, configured by env vars, deployed to dev | Working UC-1 and UC-2 with four-layer traces, approvals, feedback | ~60 min | **Gate B**: demo works on the 3 DS24 scenarios |
| **3. Validate** | End users and SMEs rate outputs on 15 scenarios (3 use cases × 5 ratings) | Ratings, comments, divergence list | Parallel with Phase 2 wrap-up and after | Feedback triaged |
| **4. V2 PRD** | Write version 2 product requirements from feedback | `doc/` V2 PRD, updated decision log | After validation | Product owner approves |
| **5. Refine** | Fix, tune prompts and thresholds, add V2 features | Updated docs first, then code | Ongoing | Regression tests green |

Timing above is a plan, not a promise. The challenge text asks for a 24-hour prototype. Open question C-01 in `00_project_instructions_log.md` asks which milestone the 2-hour slice is meant to hit.

## 3. Working agreement per phase

### Phase 1 — Design (80%)

- Write docs first. Use `DOCUMENTATION_LAYOUT.md` for placement and naming.
- Every flow gets its own `.drawio` file (one flow per file).
- Every doc is listed in `doc/DOC_INDEX.csv`.
- Domain questions go to `doc/questions/domain_expert_questions.csv`. The product owner collects answers and returns them.
- Decisions go to `doc/decisions/decision_log.md` as `Proposed`. Accepted after Gate A.

### Phase 2 — Build (80%)

- Implement exactly what the approved docs say. Divergence means a doc update first.
- Keep code simple. No premature robustness. Every knob is an env var.
- Each container has its own `.env.example` in `deployement/env/`.
- Test against the answer keys in the CH031 dataset pack for the numeric pipeline.
- Run the local stack with one command from `deployement/`.
- Deploy to one dev environment (cloud) using the same images.

### Phase 3 — Validate

- Use the 15-scenario set: 3 use cases × 5 feedback ratings (very bad, bad, average, good, very good), per whiteboard. See `15_testing_validation_feedback_loop.md`.
- SMEs rate, comment, and tag reasons. Ratings feed the improvement backlog.

### Phase 4 — V2 PRD

- Consolidate feedback, unresolved gaps, and whiteboard V2 items (memory of historical runs, masked-data chatbot, consultancy in step 1, test cases per scenario).
- Output: `doc/` V2 PRD with a decision log update.

## 4. Roles (proposed)

| Role | Who (to confirm) | Responsibility |
|---|---|---|
| Product owner | Sudhanva (hackathon lead) | Scope, approvals, domain liaison |
| Domain SME (media planning) | To be named (see CSV) | Playbook rules, rating scenarios |
| Engineering (containers) | Team | Build per approved docs |
| Deployment lead | Assistant leads design; team executes | `deployement/` and cloud setup |
| Governance and legal | To be named (see CSV) | Approve data use, PII, AI policy |
| End-user validators | Planners and account leads (to be named) | Ratings and feedback |

## 5. Definition of done

- **Phase 1 done:** every doc in `DOC_INDEX.csv` exists and reads as a contract, every flow has a `.drawio`, API and ERD are complete for V1, deployment plan is runnable on paper, and the questions CSV is sent to domain people.
- **Phase 2 done:** UC-1 and UC-2 run on the DS24 pack, each output shows four layers, approval and rejection are recorded, the answer-key checks pass, and the stack runs locally and on dev.
- **Phase 3 done:** all 15 scenarios rated, divergences listed, top issues in the backlog.

## 6. Change control

- Documents are edited in place when the approved design changes. Each change is logged in `decision_log.md`.
- Changes that alter behaviour, data or API need fresh product-owner approval before code changes.
