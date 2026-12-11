# Planner user guide (V1 demo)

Status: Draft (added 2026-12-11)
Checklist items covered: DOC-08 (support for UXA-02, UXA-06, EXP-06)
Owner role: Product owner (content), frontend developer (accuracy against the UI)

This guide describes the UI as built in `frontend_svc/src` on 2026-12-11. Screen summary: `frontend_svc/doc/screens.md`. Design: `doc/architecture/12_v1_demo_build_spec.md` section 4.

## 1. What the tool does and does not do

- It proposes a media strategy (Strategy tab) or a mid-flight optimization (Optimization tab). You review, discuss and approve.
- **AI proposes only.** Nothing is sent to DV360 or any ad platform. After approval you get an Excel file; people make any platform change by hand.
- V1 runs on **synthetic demo data** only. The yellow banner under the top bar says so on every screen (`App.jsx`, `Banner`).
- Every approval is recorded in the `approvals` table with your user id and a hash of the exact plan version you approved (`platform_svc/src/platform_svc/services/plan_runs.py`, `approve`).

## 2. Sign in and the screen

1. Open the UI (local demo: `http://127.0.0.1:5190`). Enter your username and password. Ask your admin for an account; passwords are never shown in the UI or in documents.
2. After 5 wrong passwords within 10 minutes (`LOGIN_MAX_FAILURES`, default 5), sign-in for that username is blocked until the failures are older than 10 minutes (`RATE_LIMITED`).
3. The top bar shows the product name, your **Environment** (client tenant, for example Nike or Target), your username and role, and **Log out**. A planner (role "End user") cannot change environment.
4. Tabs: **Strategy** and **Optimization**. (Admins also see **Admin**.)
5. Your session lasts `SESSION_TTL_HOURS` (default 8). When it expires, the next action returns you to the sign-in page.

Each tab has two columns: left (about 70%) for input, stages and AI output; right (about 30%) for **Review and approval** (`UseCaseWorkspace.jsx`).

## 3. Strategy flow, step by step

| Step | What you do | What happens |
|---|---|---|
| 1 | In **Upload**, choose a **Use case** (for example "Strategy: any client media brief (Excel)"). | The accepted types appear under the file field: `.xlsx`, `.xlsm` (`platform_svc/config/demo_use_cases.json`). |
| 2 | Choose the brief file and click **Upload and run**. | The file is checked for type and size (max `MAX_UPLOAD_MB`, default 25 MB), scanned for personal data, stored, and a run starts. A file with emails, phone numbers, card numbers or identifier columns is refused with `PII_BLOCKED` and the column names. |
| 3 | Watch **Stages**. | Uploading, Extracting text, Loading playbook and memory, Calling LLM, Parsing LLM output, Validating plan, Saved (`strategy_svc/src/strategy_svc/models/constants.py`). The strip updates every second. Provider, model, "(fallback used)" and the trace id show under the list. |
| 4 | Read **AI output**. | See section 5. |
| 5 | Ask questions or request changes in the **Review and approval** chat. | A question gets an answer. A change request can create a new plan version ("New plan version vN" tag). |
| 6 | Click **Approve strategy** (top right). | The approval pop-up opens (section 7). |
| 7 | After approval click **Download Excel**. | The file `strategy_final_plan_<run_id>.xlsx` downloads: your original brief sheets with changed cells in yellow (original value in a comment, reasoning columns), plus "AI Insertion Order Matrix" and "AI Line Items" (`strategy_svc/src/strategy_svc/export/excel.py`). |
| 8 | Rate the plan 1 to 5 and add an optional comment. | Stored in `feedback_ratings`. |

## 4. Optimization flow, step by step

| Step | What you do | What happens |
|---|---|---|
| 1 | In **Campaign folder**, choose a **Campaign** (DS01 to DS30). | No file is uploaded. The server reads the campaign folder (media brief plus CSV files). |
| 2 | Click **Select folder and run**. | Every CSV is scanned for personal data. A flagged file is **left out** of the run and listed (for example a change-history file whose "Changed By" column holds emails). The brief is not excluded. |
| 3 | Watch **Stages**. | Selecting campaign folder; Reading brief, SDF and dimension files; Building pivot tables; Analysing pacing and KPIs to date; Loading playbook and historical memory; Calling LLM; Parsing LLM output; Validating proposal; Saved (`optimization_svc/src/optimization_svc/models/constants.py`). |
| 4 | Read **AI output** in six numbered blocks. | 1 Analysis to date, 2 Is a strategy change necessary?, 3 Reasoning, 4 New assignment matrix, 5 Pivot KPIs by dimension, 6 Historical memory used (`OptimizationOutput.jsx`). |
| 5 | Chat, then click **Approve optimization**. | Same pop-up as Strategy. Approval also adds one row to the optimization memory. |
| 6 | Click **Download Excel**. | `optimization_final_plan_<run_id>.xlsx`: brief-layout sheets with the new full-flight budgets, then analysis, pivots, reasoning, four layers, sources and warnings, and the approval record. |

Only one run per tab can be active. Start another when the current one finishes.

## 5. How to read the AI output

Every block carries a coloured badge that says which layer it belongs to (`Badge.jsx`):

| Badge | Meaning | Example |
|---|---|---|
| **observed** | Data the model saw: brief values, delivery to date, memory rows, source files | Budget total, spend to date, pivot KPIs |
| **analysed** | Calculations done by code: pacing %, KPI index, guardrail result | Pacing, unallocated budget |
| **proposed** | The recommendation with its numbers | Insertion order matrix, line items, new remaining budget |
| **justified** | Why: reasoning, assumptions, confidence, risks, what would change the answer | Justification table, Reasoning block |
| **projected, assumption-based** (dashed box) | Forecasts. Kept apart from observed numbers on purpose | Projections box |

- The **Four layers** section at the bottom of each plan opens each layer in full.
- **Budget** bar: total (observed), allocated (proposed), unallocated (analysed). Code checks that allocations stay within the total; a plan that breaks this is not approvable.
- Strategy: the **Channel split journey** shows client brief, first AI proposal (v1), current version and the change against the client split.
- Optimization: block 2 shows the model's verdict and the code signal, and says whether they agree. If they differ, read the reasoning.
- **Version** selector (top right of AI output): earlier versions stay readable. "(invalid)" marks a version that failed the checks; "(changed)" marks a version made from a chat request.
- **"This plan needs review"** (yellow box): the run ended in `needs_review` (for example the model broke the budget). Approval is not available. Use the chat to ask for a corrected version; a valid new version makes the run approvable again.

## 6. Using the chat

- The chat opens when the run finishes (status Succeeded or Needs review). It closes after approval.
- Ask "why" questions, push back on a number, or give context the model cannot know (client decision, recent news).
- Each assistant reply has a **Four layers** fold-out.
- Enter sends; Shift+Enter adds a new line. Maximum 2,000 characters per message (server rule).
- If the model does not answer, you see an error and **the plan is unchanged**. Try again.

## 7. The approval pop-up

- **Approve strategy / Approve optimization** opens a dialog with: plan version, budget total and allocated, open warnings, channel split (Strategy) or number of actions (Optimization), and up to five highlights.
- Focus starts on **Let me review once again**, the safe choice. It closes the dialog and changes nothing. Escape does the same.
- **Approve** records your approval for that exact version. If a newer version appeared meanwhile, you get `STALE_PLAN_VERSION`; review the latest version and approve again.
- Approval is your decision and your responsibility. Check the numbers, the warnings and the reasoning first.

## 8. Do's and don'ts

| Do | Don't |
|---|---|
| Use the synthetic demo briefs and campaign folders. | Upload real client files in V1. |
| Check observed numbers against the source before approving. | Treat projections as results. They are assumptions. |
| Read warnings and the "differs from the model" note. | Approve a plan you have not read. |
| Write chat messages about media, budgets and the plan. | Type personal data in chat: names, emails, phone numbers, user or device ids. **Chat text is not scanned** and is sent to the model and stored (`chat_messages`). |
| Report a wrong or odd answer with the trace id shown under Stages. | Copy plan numbers into DV360 without the approved Excel file. |
| Log out when you finish. | Share your password or account. |

## 9. When something goes wrong

Messages show what happened and an error code (for example `PII_BLOCKED`). See `frontend_svc/doc/error_message_catalogue.md` for what each code means and what to do.

## Gaps and open actions

1. No way to cancel a running run from the UI (UXA-05). Open.
2. The approval comment field exists in the API (`ApprovalIn.comment`) but the pop-up does not send one. Owner: product owner to decide.
3. Chat text is not scanned for personal data before it reaches the model (PRV support). Owner: platform developer.
4. `.xlsm` files are accepted for Strategy; see `doc/compliance/docs_known_limitations_v1.md`.
5. Screenshots are not yet included. Owner: frontend developer, before Pilot.
6. Guide not yet reviewed by a planner (UXA-08).
