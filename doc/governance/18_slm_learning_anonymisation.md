# 18 — Domain SLM: learning anonymisation and cross-client leakage

Status: **Proposed 2026-12-11 (owner instruction I-61).** Design: `doc/architecture/18_domain_slm_finetuning_v1.md`. Flow: `doc/flowDetails/slm_learning_extraction_flow.md`. Parent policy: `doc/governance/12_compliance_privacy_security.md`. Decisions D-086 to D-089.

## 1. Rule

The domain SLM is shared by every client. **Nothing that identifies a company, a brand, a person or a single campaign may enter its training data, its prompts, or its answers.** One client's learnings must not be traceable to that client when the model serves another client.

## 2. Threats and controls

| # | Threat | Example | Control | Stage |
|---|---|---|---|---|
| T1 | Direct identifier in a column | `company_name`, `brand_name`, `campaign_id` | **Allow-list** of five fields; every other column dropped, including new ones | S2 |
| T2 | Name inside the learnings text | "Crunchline's creator videos beat the benchmark" | Deny-list scrub: every company and brand in the **whole** table (not only this row), every tenant name, extra terms; full names and their distinctive words; replaced by neutral words ("the brand", "the advertiser") | S2, S3 |
| T3 | Other identifiers in text | e-mail, URL, phone, DV360 or campaign ids, money amounts with currency, people's names after "by", "per", "@" | Regex patterns in `anonymisation_rules.json`; money → `[amount]`; ids → `[id]` | S3 |
| T4 | Scrub missed something | New brand spelling, possessive, hyphenated form | **Leak gate** re-scans scrubbed text with the deny-list (case and punctuation folded) and the patterns. A hit quarantines the record; it is never auto-fixed | S4 |
| T5 | Re-identification by rare group | Only one company runs "Telecom app" campaigns, so the subdomain points at it | **Group-size gate**: (domain, subdomain) needs ≥ `FT_MIN_COMPANIES_PER_GROUP` distinct companies and ≥ `FT_MIN_RECORDS_PER_GROUP` campaigns; else subdomain rolls up to `any`; if the domain still fails, quarantine | S5 |
| T6 | Exact dates or budgets single out a campaign | Start 2025-09-25, budget 412,300 USD | Dates → year and quarter; duration → bucket; budget, currency and market dropped | S2 |
| T7 | Model memorises one campaign's wording | The model repeats a unique sentence that a client recognises | T2 digest examples pool lines across companies; LoRA rank kept small; **leak probe** before release | S6, S9 |
| T8 | Inference prompt carries client data | Strategy sends the brief to the SLM | Strategy sends only domain, subdomain, period (design `18_...` section 9). Masking rule of `12_...` applies | Serving (planned) |
| T9 | Withdrawn consent | A client leaves and asks that its data stop being used | Lineage HMACs let a rebuild drop that client's campaigns; the next adapter replaces the old one | Retraining |

## 3. Quarantine report (what a reviewer sees)

`quarantine.jsonl`, one line per held-back record:

```json
{"source_id_hmac": "3f9c…", "reason": "DENYLIST_HIT", "field": "learnings", "line_no": 3, "rule": "denylist"}
{"source_id_hmac": "a01b…", "reason": "GROUP_TOO_SMALL", "group": "Consumer electronics/any", "companies": 1}
```

The matched term is **never** written, so the report itself holds no names. The reviewer resolves a `DENYLIST_HIT` by fixing the source learnings in the memory table (owned by `strategy_svc`) or by adding a generic replacement, then rebuilds.

## 4. Leak report

`leak_report.json` per dataset version: counts per stage (read, kept, scrubbed lines, replacements per rule, quarantined per reason, groups rolled up), the deny-list size (count only), and `final_rescan_hits` which **must be 0**. A non-zero value stops the pipeline with `LEAK_CHECK_FAILED`.

## 5. Human sign-off

Before training, a reviewer (data owner or media director, Q-084) reads the leak report, the quarantine list and a random sample of 30 records (`sample_for_review.jsonl`) and writes `approval.json`:

```json
{"dataset_version": "ds-20261211-1a2b3c4d", "dataset_sha256": "…", "approved_by": "…", "approved_at": "2026-12-11T10:30:00+05:30", "notes": "…"}
```

Training compares `dataset_sha256` with the files on disk and refuses on mismatch (`APPROVAL_MISMATCH`).

## 6. Tests

| Test | File | Checks |
|---|---|---|
| Name scrub | `finetuningLangModel_svc/tests/test_scrubber.py` | Full names, single distinctive words, possessives and case variants are replaced; generic words ("Foods", "Bank") are not |
| Patterns | same | E-mail, URL, ids and money are replaced; percentages are kept |
| Leak gate | `tests/test_leak_check.py` | A record with a planted brand is quarantined; the report omits the term |
| Group gate | `tests/test_group_gate.py` | Single-company subdomain rolls up; single-company domain is quarantined |
| End to end | `tests/test_dataset_build.py` | On the synthetic table: no output line contains any company or brand; `final_rescan_hits = 0` |

## 7. Residual risks (accepted for version 1, to review)

- Regex patterns do not catch every person or place name. A named-entity pass (for example Presidio) is planned.
- A group of two companies still narrows the field. `FT_MIN_COMPANIES_PER_GROUP` may need to be 3 or more for real data (Q-087).
- Learnings can describe a distinctive tactic that a competitor could recognise without any name. The SME sample review is the control; Q-088 asks where the line is.
- Using derived learnings from one client's campaigns to serve another client needs a contract basis (Q-084). **No real client data enters this pipeline until that is answered.**
