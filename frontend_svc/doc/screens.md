# Screens (V1 demo)

Source: `doc/architecture/12_v1_demo_build_spec.md` section 4.

- **Sign in**: username and password. The token is kept in the browser session only.
- **Top bar** (one row, I-62): product name; the section tabs **Strategy**, **Optimization** and **Admin** (admins
  only); and a round **avatar with the user's initials**. Clicking the avatar opens the account menu: name, role
  and **Log out**. The environment (client) is not shown and cannot be switched from the UI. There is no demo
  banner.
- **Strategy and Optimization tabs** (same layout):
  - Top row, side by side (each half of the main area): **Upload** and **Stages**. One minimize button on
    either panel collapses both to their headers.
    - Upload (strategy): a drop zone beside the "Upload and run" button (drag and drop, or click to browse). There is no use-case picker: the use
      case is the first one whose accepted file types match the chosen file. A file no use case accepts is
      refused with the accepted types listed. Optimization keeps the campaign picker, sized to its content with
      "Select folder and run" next to it (the server reads the campaign folder; nothing is uploaded).
    - The top row is capped at 28 percent of the work area (compact padding).
    - Stages: beside the heading, a pulsing chip names the stage running now (for example "Uploading"); then the stage strip (uploading, extracting, calling the LLM, parsing the output, validating, saved)
      polled from the run, run status and trace id. A spinner shows on the running stage and in the header
      while the run is active. The LLM provider and model name are not shown.
  - Below: **Proposed strategy** (Strategy tab) or **Proposed optimization** (Optimization tab). The section
    heading stays pinned while the output scrolls. Only the latest plan version is shown; there is no version picker in V1. Order:
    - Executive summary at the top. Strategy: the confidence score (0 to 100, agreement between the proposed and
      the client channel split, banded High, Medium or Low), total budget and largest channel on the left; on the right, one
      card per channel (search, social, programmatic) with its move in points against the client brief, the client
      and current shares, and a bar comparing them. Optimization: the verdict, checkpoint, spent, remaining, pacing,
      line items on KPI target, confidence, and the lead summary line.
    - Charts. Strategy: donuts of the proposed share by channel and by funnel stage. Optimization: donuts of
      the remaining budget by funnel stage, baseline beside proposed, and a bar chart of each line item's KPI
      index to date against target (100 percent line; direction-adjusted so higher is better), flagged on or
      off target. Hover shows the slice share, or the target and actual values.
    - Strategy channel split journey: hover (or focus) a number in the AI proposal or Current column to see the
      model's reasoning for that share.
    - Optimization: **Proposed changes** right after the executive summary, in two lists. **Needs increase**
      (red: needs attention) holds the line items whose remaining budget goes up; **Can decrease** (blue: budget
      released) holds those whose remaining budget goes down. Each row shows the line item, two numbers (remaining
      budget now → proposed), the signed change, and its justification beside it. Each list shows the largest
      changes first, at most `VITE_OPT_TOP_CHANGES` rows (default 4), fewer when fewer lines change, with "top n of m"
      when some are left out (they stay in the assignment matrix). Amounts come from the plan's line-item numbers;
      nothing is re-allocated. Then settings changes and dimension actions, each with its evidence.
      The new assignment matrix shows one card per insertion order: name and stage, remaining before and
      after, the change and the new flight budget in the header; below, a fixed-column table of its line items
      (original, spent, remaining now, proposed, change, new flight), with each line's reason and settings under
      its name.
      The guardrails table shows the metric, the rule (for example "≥ 70%"), what it applies to, the result, and the
      failing line items or the note. Historical memory shows only domain, checkpoint, verdict, situation and
      action (no brand, company or subdomain). Then "What is working and what is not", the analysis, verdict, reasoning, new assignment
      matrix, pivots and memory. Strategy: split journey, matrices, justifications, line items, **Timing (ML
      forecast)** (badges "proposed" and "projected": the adopted flight dates, days of week, dayparts, devices and
      geographies with the reason; the three models side by side with their best start, uplift and holdout R²;
      strongest and weakest value per segment; "ML forecast unavailable" when the step did not run; doc
      `doc/architecture/21_ml_timing_forecast_v1.md`), brief changes, memory.
    - The four layers, always shown (not collapsible): one full-width card per layer (observed, analysed,
      proposed, justified) with a coloured left edge and a one-line hint. Inside a layer, each top-level item
      (for example dataset, source files, line items, campaign pacing) is a sub-heading; lists of records show as
      compact tables, flat objects as small fact tiles, lists of text as bullets. Layer labels throughout are small
      coloured eyebrow text with a dot, not pills.
    - V1: output that failed validation (for example, shares not summing to 100) is shown as returned, under a
      warning that lists the failed checks; approval stays blocked. If the output cannot be laid out, it is
      shown as raw JSON.
  - **Review and approval** is closed by default: a floating chat-icon button at the bottom right opens it as the
    right 30 percent column (upload and stages then take 35 percent each). Its close button minimizes it again;
    the chat keeps its state. Inside: chat bubbles (planner on the right, assistant on the left), suggestion
    chips when the chat is empty, each reply's four layers shown directly under it (hidden only when the reply has
    none, for example a greeting) and a "new plan version" tag. The message box floats at the bottom of the column. While the model is answering, a "Thinking..." bubble with a spinner shows and the Send button
    spins. The approve button opens the approval pop-up: Approve, or "Let me review once again" (closes, no
    call). After approval: Download Excel and a 1 to 5 rating.
- **Admin tab** (admins only), restyled per D-101 (same API): a pill sub-tab bar; each view opens with a blue hero
  header and KPI tiles. **Analytics**: runs, approvals, LLM calls, fallbacks, average latency, feedback stars; ring
  meters (runs approved, LLM success, fallback share), runs-by-use-case donut, runs-by-status bars. **AI Ops**:
  success rate, p95 latency, input and output volume; calls by purpose (count and average latency), provider-mix
  donut, errors by code (or a "no errors" state), latency timeline (fallback and error bars coloured), call log with
  filter chips (all, issues only, per purpose). **Governance**: audit events, uploads scanned, PII findings,
  approvals; activity by event family, top actions, audit timeline with family filter, upload cards with PII
  findings and SHA-256, approval cards with plan SHA-256. **Users**: list and create (unchanged).
