# Media Strategy & Optimization Engine

An AI-assisted engine that (1) turns a client brief and budget into a costed, cross-platform media plan (**Strategy**), and (2) reads live campaign data, explains spend and performance changes, and drafts optimization recommendations for **human approval** (**Optimization**). Challenge CH031, NXT24 2026.

**Current phase: 1, Design (80%).** No product code yet. Code starts only after the product owner approves the documented contract (Gate A). See `doc/02_development_philosophy_and_phases.md`.

## Start here

| If you want to... | Read |
|---|---|
| Understand every instruction given so far | `doc/00_project_instructions_log.md` |
| Understand the product and scope | `doc/01_product_vision_and_scope.md` |
| See how we work and what happens next | `doc/02_development_philosophy_and_phases.md` |
| See the architecture and containers | `doc/architecture/04_system_architecture.md` |
| Set configuration | `doc/architecture/06_config_env_vars.md` |
| See the data model | `doc/data/07_data_model_erd.md` |
| See the APIs | `doc/api/09_api_contract.md` |
| Deploy to the cloud | `doc/deployment/10_cloud_deployment_plan.md` and `deployement/README.md` |
| Check governance, guardrails and approvals | `doc/governance/` (files 11 to 16) |
| Answer the questions for domain people | `doc/questions/domain_expert_questions.csv` |
| See every document | `doc/DOC_INDEX.csv` |

## Folder map

```
.
├── CLAUDE.md                   bootstrap rules for AI agents (read first in any new chat)
├── AGENTS.md                   same rules, for other agents
├── README.md                   this file
├── req.txt                     Python requirements (to be finalised in Phase 2)
├── doc/                        all design documents, flowcharts, decisions, questions
│   ├── 00_project_instructions_log.md
│   ├── 01 to 03 product, philosophy, glossary
│   ├── architecture/           system design, AI layer, configuration
│   ├── data/                   data model and dataset contract
│   ├── api/                    API contract
│   ├── deployment/             cloud deployment plan
│   ├── governance/             guardrails, compliance, HITL, traceability, testing, suggestions
│   ├── flowDetails/            user flows (.md) with draw.io (.drawio)
│   ├── decisions/              decision log
│   ├── questions/              domain expert questions (CSV)
│   ├── inputs/                 source material register
│   └── progress/               progress notes
├── frontend_svc/               web UI (container)
├── platform_svc/               shared services (container); also holds the challenge PDF, playbook and dataset pack
├── strategy_svc/               UC-1 Strategy (container)
├── optimization_svc/           UC-2 Optimization (container)
└── deployement/                deployment assets: local compose, env templates, infra, pipelines, runbooks
```

Every folder has a README that says what belongs in it and what does not. Start with the README in the folder you are working in.

## Ground rules

1. Documents first; code follows the approved design.
2. Every AI output has four layers: observed, analysed, proposed, justified (why).
3. AI proposes; humans approve. Nothing changes a live campaign without an approval.
4. All configuration is in environment variables. No rebuild to change a model, threshold or endpoint.
5. Never commit secrets or client data.

## Status

| Item | Status |
|---|---|
| Design documents (Phase 1) | Drafted, awaiting Gate A |
| Draw.io flowcharts | 5 drawn (system context, strategy run, optimization run, recommendation lifecycle, feedback loop) |
| Domain questions | 40 in CSV, awaiting answers |
| Decisions | D-001 to D-019, all `Proposed` or `Open` |
| Product code | Not started (Phase 2) |

## V1 demo: run locally

Run these from the repository root in PowerShell (once, then each time):

```powershell
scripts\setup_local.ps1
scripts\run_backend.ps1
scripts\run_frontend.ps1
```

- The API runs on http://127.0.0.1:8000 and the UI on http://127.0.0.1:5190.
- Demo sign-in names: `admin` (platform admin), `nike.admin`, `nike.planner`, `target.admin`, `target.planner`. Their passwords are generated into `.env` by the setup script. `.env` is git-ignored.
- Tests: `.venv\Scripts\python.exe -m pytest tests -q`. They use the mock LLM and their own database.
- The design is in `doc/architecture/12_v1_demo_build_spec.md`. The plan document is in `doc/data/plan_json_contract_v1.md`.
