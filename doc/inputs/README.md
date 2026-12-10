# Source Inputs Register

Status: **Living list.** Records every input used so far, where it lives, and what it contributed. Whiteboard photos are kept in `doc/architecture/` and were renamed by content on 2026-12-10.

## 1. Challenge and playbook

| Input | Location | Contribution |
|---|---|---|
| Challenge statements, CH031 "AI MEDIA STRATEGY & OPTIMIZATION" (44 pages, PDF) | `platform_svc/NXT24 2026 Detailed Challenge Statements India.pdf` | Use cases, features, must-haves, deliverables, data list. Mapped in `doc/01_product_vision_and_scope.md` section 4 |
| Media Strategy & Optimization Playbook v2 (41 slides) | `platform_svc/doc/Media_Strategy_and_Optimization_Playbook_v2.pptx` | Buying types, KPIs and formulas, costing, availability rules, pacing, four quadrants, approval matrix, guardrails, flighting, glossary. Feeds `03_glossary.md`, `11_...`, `06_...` |
| Glossary image (CPM, CTR, CPC, CVR, CPA, ROAS, KPI) | `platform_svc/doc/image (1).png` | Confirms formula wording in the glossary |

## 2. Data pack (inspected; not loaded into the product)

| Input | Location | Contribution |
|---|---|---|
| CH031 DV360 synthetic dataset pack (30 datasets DS01 to DS30, plus `_answer_key`) | `platform_svc/doc/CH031_DV360_Synthetic_Datasets.zip` | File roles, IO workbook structure, parsing rules, answer-key checks. See `doc/data/08_dataset_contract_dv360.md` |
| IO workbook of DS24 (IN, awareness) | Inside the zip: `DS24_GangaFresh_IN_Awareness/00_Media_Brief_IO.xlsx` | Sheet structure and example values |

Answer-key files are test oracles and are not product inputs (decision D-017).

## 3. Whiteboard photos (`doc/architecture/`)

Ten photos. Read by eye on 2026-12-10; handwriting is approximate in places. Content below is the reading used in the design.

| File | What it shows | Used in |
|---|---|---|
| `flow1_client_brief_to_final_plan.jpg` | **Flow 1, basic.** Client brief (Excel or doc) → upload → extract needed info → LLM → strategy JSON → HITL chat and refine → final plan | `01_...` section 6; `flowDetails/strategy_run_flow.md` |
| `flow1_brief_to_plan_with_analytics_loop.jpg` | **Flow 1 with loop.** Same path, plus a loop from the extracted info back into the LLM ("Value"/"Valum", handwriting unclear). Analytics output (Excel, DV360 and others) → Insights and KPIs → LLM. SME playbook list with V1 and V2 tags | `flowDetails/strategy_run_flow.md`; `flowDetails/optimization_run_flow.md`; open question Q-041 |
| `flow1_learning_db_and_insights.jpg` | **Flow 1 with learning.** Final plan in Excel → a learning DB, which feeds back to the LLM. Analytics output → Insights and KPIs → LLM. "Final plan (excel)" and a tick mark on the plan | Export rule (D-020); learning DB is V2 memory (D-022) |
| `flow2_optimization_strategy_and_memory.jpg` | **Flow 2, optimization.** Analytics output (Excel, DV360 and others) → Insights and KPIs → LLM → optimization strategy (JSON) → HITL chat and refinement → optimization plan to ad platforms. A memory box fed back into the LLM. Flow 2 is labelled | `flowDetails/optimization_run_flow.md`; D-021; Q-042 |
| `end_to_end_strategy_to_audit_loop.jpg` | Main loop: client brief → AI media strategy → media plan → forecast and scenarios → budget allocation change → performance intelligence → AI recommendations → human approval → execution authorisation → audit trail → learn and compliance | `01_...`; `13_...`; `14_...` |
| `channel_mix_trees_and_markets.jpg` | Channel trees for Search, Social and Programmatic; markets US and UK; Meta, TikTok, Snapchat; Google Ads; DV360; an ICP-to-KPI box with channel boxes beneath it; a human and AI review loop | `05_...`; `11_...` (guardrail list open) |
| `quadrant_chart_and_ai_tool_review.jpg` | Four-quadrant scatter with a note to show the movement of each point over time; "existing AI tool list useful for this use case"; "list of guardrails (domain)"; "self V1 review on all angles" | `03_...` section 3; `01_...` section 6 (time-evolution chart is V2) |
| `quadrant_mapping_v1_scope_notes.jpg` | "Map the output to one of 4 quadrants → each quadrant strategy in playbook, the system thinks and executes that"; "ensure language is synced between domain and tech"; V1: weighted single KPI, budget exceeded or pending, feedback period for V1, 15 scenarios = 15 dots on the quadrant chart | `02_...`; `decision_log.md` D-012, D-015 |
| `sme_playbook_v1_v2_roadmap.jpg` | Items 1 to 6: spend and performance (1), budget assumptions (2); V1: SME playbook or guide; V2: 5 test cases per scenario, consultancy in step 1 (closed loop), chatbot for DAS with historical learning (campaign details masked), memory of historical runs; V1: feedback loop per use case, 3 cases × 5 feedback = 15 scenarios (very good, good, average, bad, very bad) | `01_...` section 6; `15_...`; C-02 |
| `testing_legal_governance_checklist.jpg` | Testing; legal, compliance, data privacy, PII, cyber security; governance and guardrail; presentation; documentation | `11_`, `12_`, `14_`, `15_`, `16_` |

Duplicates: the first and second batches overlap. `channel_mix_trees_and_markets.jpg`, `end_to_end_strategy_to_audit_loop.jpg`, `flow1_client_brief_to_final_plan.jpg`, `quadrant_chart_and_ai_tool_review.jpg`, `quadrant_mapping_v1_scope_notes.jpg`, `sme_playbook_v1_v2_roadmap.jpg` and `testing_legal_governance_checklist.jpg` match photos read earlier. The three new Flow 2 and learning photos are `flow1_brief_to_plan_with_analytics_loop.jpg`, `flow1_learning_db_and_insights.jpg` and `flow2_optimization_strategy_and_memory.jpg`.

Personal details written on the top-left corner of the Flow 1 photos (a name and phone-style numbers) are deliberately not recorded here.

## 4. Other material in the platform folder (not yet read in full)

| Input | Location | Next step |
|---|---|---|
| Dentsu PowerPoint template V4 (Aptos) | `platform_svc/doc/Dentsu-PowerPoint-V4-Aptos.potx` | Use for the pitch deck (Q-026) |
| Landing the Flight video | `platform_svc/doc/Landing_the_Flight.mp4` | Not needed for design |

## 5. How to add a new input

1. Put the photo or file in `doc/architecture/` (photos) or `platform_svc/doc/` (source material).
2. Rename photos by content (for example `flow2_optimization_strategy_and_memory.jpg`), never by camera name.
3. Add a row here with the contribution.
4. Log any scope change in `00_project_instructions_log.md`.
