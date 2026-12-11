# Release readiness checklist pack

Status: **Adopted 2026-12-11** (owner instruction I-58, decision D-074). Gate model and the 90% ready threshold are proposed (D-075).

This folder holds what an enterprise release of the Media Strategy & Optimization Engine is checked against: legal, privacy and PII, data governance, security, access, AI governance, explainability, audit, operations, testing, resilience, vendors, release, documentation, accessibility and media-domain rules. Design and process: [`doc/governance/17_release_readiness_checklist.md`](../doc/governance/17_release_readiness_checklist.md).

## Layout

```
releaseChecklist/
  template/        reference copy, never filled in (16 workbooks, one per domain)
  runs/            one dated folder per assessment, filled in by reviewers
    2026-12-11_1530_IST_v1-demo/
      01_legal_and_contractual.xlsx ... 16_media_platform_and_brand_safety.xlsx
      00_run_summary.xlsx            roll-up made by summarize_run.py
  tools/
    new_run.py         creates a run folder from the template
    summarize_run.py   rolls a run up into 00_run_summary.xlsx
```

## Domains (template workbooks)

| File | Domain | Checks |
|---|---|---|
| `01_legal_and_contractual.xlsx` | Contracts, client permission for AI, data location and cross-border transfer, IP, AI law, advertising law | 19 |
| `02_data_privacy_and_pii.xlsx` | Masking before data reaches Dentsu, no PII in prompts, re-identification by column combination, DPIA, retention | 19 |
| `03_data_governance_and_quality.xlsx` | Ownership, classification, dataset versions, schema and quality checks, reference data, storage | 14 |
| `04_information_and_cyber_security.xlsx` | Threat model, OWASP and OWASP LLM Top 10, secrets, encryption, network, supply chain, pen test, incident response | 20 |
| `05_identity_access_and_tenant_isolation.xlsx` | SSO and MFA, server-side roles, tenant isolation, admin environment switch, access reviews | 13 |
| `06_ai_governance_and_guardrails.xlsx` | AI register, model and prompt control, schema validation, budget and constraint guardrails, no write-back, human approval | 20 |
| `07_explainability_and_four_layer_output.xlsx` | Observed, analysed, proposed, justified; observed vs projected kept apart; evidence links | 12 |
| `08_traceability_and_auditability.xlsx` | trace_id, llm_calls, audit_events, immutability, lineage from export to upload | 13 |
| `09_observability_operations_and_cost.xlsx` | Logs, metrics, alerts, SLOs, AI Ops view, runbooks, LLM and cloud cost caps | 14 |
| `10_testing_and_validation.xlsx` | Unit to end-to-end tests, PII, guardrail and isolation tests, red-team, evaluation set, UAT | 18 |
| `11_resilience_continuity_and_dr.xlsx` | RTO and RPO, backups in the legal region, restore tests, provider outage, rebuild from code | 10 |
| `12_third_party_and_llm_vendor_risk.xlsx` | Vendor assurance, LLM router restrictions, retention settings, model pinning, portability | 10 |
| `13_release_change_and_deployment.xlsx` | Versioning, change approval, CI/CD, environments, migrations, rollback, config validation | 14 |
| `14_documentation_and_training.xlsx` | Architecture, flows, API, config, user and admin guides, known limits, client note, training | 14 |
| `15_accessibility_and_user_experience.xlsx` | WCAG 2.2 AA, AI labelling, tenant banner, errors, confirmations, feedback | 10 |
| `16_media_platform_and_brand_safety.xlsx` | Read-only platform access, platform terms, brand safety and IVT, sensitive ad categories, client walls | 11 |

Each template workbook has a **README** sheet (scope and legends) and a **Checklist** sheet with the columns
`ID, Section, Check, Details (what good looks like), Priority, Gate, Owner, Evidence expected, Reference`.

- **Priority**: P0 blocker, P1 high, P2 medium, P3 low.
- **Gate**: the earliest release stage the check must pass at. `Demo` (synthetic data only), `Pilot` (named users, real data of consenting clients), `Production` (general availability). A run for a gate covers every check at or below it.

## Running an assessment

From the repository root (any Python with `openpyxl`):

```powershell
python releaseChecklist/tools/new_run.py --label v1-demo --gate Demo --assessor "Name or role" --release 1.0
```

This creates `releaseChecklist/runs/<YYYY-MM-DD_HHMM>_IST_<label>/`. Each copy adds to the Checklist sheet:

- **Status** (pick list): `Complete`, `Partially complete`, `Incomplete`, `Not applicable`. Blank means not yet assessed.
- **Comment**: where the evidence is, or what is missing, who owns it and by when. `Not applicable` needs a reason.
- **In scope** (formula): `Yes` when the check's gate is at or below the run's target gate.

and a **Summary** sheet with run details (ID, target gate, IST time, git branch and commit, assessor, release), counts by status and priority, readiness %, open P0 and P1, and a release signal:

| Signal | Rule |
|---|---|
| `BLOCKED` | any in-scope P0 is not Complete or Not applicable |
| `ASSESSMENT INCOMPLETE` | any in-scope check has no status |
| `READY` | readiness % (Complete ÷ (in scope − Not applicable)) ≥ threshold (default 90%) |
| `AT RISK` | otherwise |

When reviewers have filled the workbooks:

```powershell
python releaseChecklist/tools/summarize_run.py releaseChecklist/runs/<run folder>
```

writes `00_run_summary.xlsx` with an **Overview** (one row per domain plus a total), **Open items** (every open in-scope check, P0 first) and **Review gaps** (Complete without evidence, Not applicable without a reason).

## Rules

1. Never fill in the `template/` copy. Change checks only there, then start a new run.
2. Keep IDs stable (`LEG-01`, `PRV-03` ...). Never reuse a retired ID, so runs can be compared over time.
3. A run folder is a record. After sign-off, do not edit it; start a new run instead.
4. No secrets, credentials, personal data or client data in comments. Point to where the evidence is kept.
5. Regulatory references are pointers, not legal advice. Legal and the DPO confirm which laws apply per client and country.
