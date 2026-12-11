# 17 Release readiness checklist

Status: **Adopted 2026-12-11** (owner instruction I-58, decision D-074). Gate model and ready threshold: **Proposed** (D-075).

## 1. Purpose

One standard set of checks that every release of the engine is measured against, across legal, privacy, security, AI governance, explainability, audit, operations, testing, resilience, vendors, release, documentation, accessibility and media-domain rules. The pack lives in [`releaseChecklist/`](../../releaseChecklist/README.md).

## 2. Design

| Item | Decision |
|---|---|
| Template | `releaseChecklist/template/NN_<domain>.xlsx`, 16 workbooks, 231 checks. Sheets: `README` (scope, legends), `Checklist` |
| Template columns | `ID`, `Section`, `Check`, `Details (what good looks like)`, `Priority`, `Gate`, `Owner`, `Evidence expected`, `Reference` |
| IDs | Domain code + number (`LEG`, `PRV`, `DGV`, `SEC`, `IAM`, `AIG`, `EXP`, `AUD`, `OBS`, `TST`, `BCP`, `TPR`, `REL`, `DOC`, `UXA`, `MED`). Stable, never reused |
| Priority | P0 blocker, P1 high, P2 medium, P3 low |
| Gate | `Demo` (synthetic data), `Pilot` (named users, consenting clients' real data), `Production` (general availability). A run covers checks at or below its target gate |
| Run folder | `releaseChecklist/runs/<YYYY-MM-DD_HHMM>_IST_<label>/`, made by `tools/new_run.py`; never edited after sign-off |
| Run columns | Template columns plus `Status` (pick list: Complete, Partially complete, Incomplete, Not applicable; blank = not assessed), `Comment`, `In scope` (formula) |
| Run summary | `Summary` sheet per workbook (live formulas) and `00_run_summary.xlsx` per run (from `tools/summarize_run.py`: Overview, Open items, Review gaps) |
| Release signal | `BLOCKED` if an in-scope P0 is open; `ASSESSMENT INCOMPLETE` if any in-scope check is blank; `READY` if readiness % ≥ threshold (default 90%, editable per run); else `AT RISK` |

## 3. Flow

1. Release owner runs `new_run.py --label <name> --gate <Demo|Pilot|Production>`. The script stamps the IST time, git branch and commit.
2. Each domain owner (column `Owner`) fills `Status` and `Comment` for in-scope rows in their workbook.
3. Release owner runs `summarize_run.py <run folder>` and reviews `Open items` and `Review gaps`.
4. Product owner decides go or no-go. A `BLOCKED` signal means no release to that gate. The decision is recorded in `doc/decisions/decision_log.md`.
5. The run folder is committed as the record for that release.

## 4. How it relates to the other governance docs

The checks turn the designs in `11_` to `16_` and the hard rules in `CLAUDE.md` into testable items: four-layer output (EXP), no write-back and human approval (AIG), PII and masking (PRV), tenant isolation (IAM), traceability (AUD). Where a check cites a project document, that document is the design; the checklist only asks whether it is met.

## 5. Limits

- Regulatory references are pointers for reviewers, not legal advice. Legal and the DPO decide which laws apply per client and country (questions list, Q-078).
- The scripts only read and write the checklist workbooks. They do not inspect product code; evidence is judged by people.
