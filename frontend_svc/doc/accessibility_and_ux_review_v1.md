# Accessibility and UX review (V1 demo)

Status: Draft (added 2026-12-11)
Checklist items covered: UXA-01, UXA-02, UXA-03, UXA-04, UXA-05, UXA-06, UXA-07, UXA-08, UXA-09, UXA-10
Owner role: Frontend developer (fixes), product owner (acceptance)

## 1. Method and limits

- Desk review on 2026-12-11 (IST) of `frontend_svc/index.html`, `frontend_svc/src/**/*.jsx` and `frontend_svc/src/styles/app.css` against WCAG 2.2 AA.
- Contrast ratios computed with the WCAG 2.x relative-luminance formula from the CSS variables in `app.css` (`:root`).
- **Not done:** screen-reader test (NVDA, JAWS, VoiceOver), keyboard walk-through in a browser, axe or Lighthouse scan, 400% zoom and 320 px reflow test, user test. Results below are from code only; anything that needs a browser is marked "Not verified".

## 2. Colour contrast (WCAG 1.4.3 text 4.5:1; 1.4.11 non-text 3:1)

| Pair (where used) | Foreground | Background | Ratio | Result |
|---|---|---|---|---|
| Body text on page | `--c-text` #1f2937 | `--c-bg` #f5f5f5 | 13.46 | Pass |
| Body text on panels | #1f2937 | #ffffff | 14.68 | Pass |
| Muted text, hints, labels | `--c-muted` #5b6474 | #ffffff | 5.97 | Pass |
| Muted text on page / table header / note box | #5b6474 | #f5f5f5 / #f8f9fb / #f4f6f9 | 5.47 / 5.66 / 5.51 | Pass |
| Primary button, top bar text | #ffffff | `--c-brand` #2f5597 | 7.32 | Pass |
| Secondary button, selected tab | #2f5597 | #ffffff | 7.32 | Pass |
| "Environment" label in top bar | #d5e0ee | #2f5597 | 5.48 | Pass |
| Demo banner | `--c-warn` #7a5a0c | `--c-warn-bg` #fff2cc | 5.71 | Pass |
| **Error alert text** (`.alert-error`, 13 px) | `--c-danger` #b85450 | `--c-danger-bg` #f8cecc | **3.32** | **Fail** |
| **"Very necessary" verdict** | #b85450 | #f8cecc | **3.32** | **Fail** |
| Stage error, "Not working" heading | #b85450 | #ffffff | 4.75 | Pass |
| Success status, approved bar | `--c-ok` #3f6b2a | `--c-ok-bg` #d5e8d4 | 4.88 | Pass |
| Running / queued status, tag | #1d4ed8 | #e8f0fb / #eef3fb | 5.84 / 6.02 | Pass |
| Layer badges observed / analysed / proposed / justified | layer colours | badge tints | 6.37 / 5.54 / 6.09 / 5.65 | Pass |
| Projected badge | #666666 | #ffffff | 5.74 | Pass |
| Focus ring on light surfaces | `--c-focus` #2563eb | #ffffff / #f5f5f5 | 5.17 / 4.74 | Pass |
| **Focus ring in the top bar** (Log out, environment select) | #2563eb | #2f5597 | **1.42** | **Fail** (1.4.11) |
| **Input, select, textarea border** | #aab3c2 | #ffffff | **2.11** | **Fail** (1.4.11, the border is the only boundary) |

Disabled buttons (`opacity: 0.45`) are exempt.

## 3. Semantics, keyboard and focus

| Topic | Evidence | Result |
|---|---|---|
| Page language | `index.html` `lang="en"` | Pass |
| Form labels | `label htmlFor` on login, upload, user form, feedback; chat textarea has an `sr-only` label (`Login.jsx`, `UploadPanel.jsx`, `UsersPanel.jsx`, `FeedbackBar.jsx`, `ChatThread.jsx`); environment select has `aria-label` (`TopBar.jsx`) | Pass |
| Buttons vs divs | Every action is a `<button>` or form submit; no click handlers on `div` or `span` found | Pass |
| Images and alt text | No `<img>` in `src`; budget bar is `role="img"` with an `aria-label` (`PlanSections.jsx`) | Pass |
| Tabs | Main tabs and admin sub-tabs use `role="tablist"`, `role="tab"`, `aria-selected`, `aria-controls`, `role="tabpanel"` (`App.jsx`, `AdminPanel.jsx`). No arrow-key handling; each tab is a Tab stop | Partial |
| Pivot tabs (Optimization block 5) | `role="tablist"` without a label; tabs have no `aria-controls` and the table is not a `tabpanel` (`OptimizationOutput.jsx`) | Fail (4.1.2) |
| Tables | `th scope="col"` and `scope="row"`; matrices have `caption` (`DataTable.jsx`, `StrategyPlan.jsx`) | Pass |
| Rating | `fieldset` with `legend`, native radios (`FeedbackBar.jsx`) | Pass |
| Four layers | Native `details` / `summary` (keyboard operable) | Pass |
| Focus visible | `:focus-visible { outline: 3px solid var(--c-focus) }` | Pass, except contrast in the top bar (section 2) |
| Approval dialog | `role="dialog"`, `aria-modal="true"`, `aria-labelledby`; focus starts on the safe button; Escape closes (`ApproveModal.jsx`). **No focus trap**, background not made inert, focus not returned to the Approve button on close | Partial (2.4.3) |
| Errors announced | `ErrorAlert` uses `role="alert"`; success notes use `role="status"` (`Alert.jsx`, `HitlPanel.jsx`) | Pass |
| Chat updates | Chat log `aria-live="polite"` (`ChatThread.jsx`) | Pass |
| **Run progress announced** | Stage strip has no live region; stage changes and run completion are not announced (`StageStrip.jsx`) | Fail (4.1.3) |
| Headings | `h1` only on the sign-in page; the app starts at `h2`. No skip link | Partial (best practice) |
| Colour not the only cue | Status badges and layer badges carry text; deltas carry a sign and "pts" | Pass |
| Reflow | Two columns stack below 1000 px; tables scroll sideways (`app.css` media queries) | Not verified at 320 px |
| Target size 2.5.8 | Buttons have 7 px padding; rating radios are native size inside a label | Not verified |
| Timing 2.2.1 | Session ends after `SESSION_TTL_HOURS` (default 8) with no warning | Partial; impact low for a demo |

## 4. Checklist status

| ID | Check | Status | Evidence and reason |
|---|---|---|---|
| UXA-01 | WCAG 2.2 AA conformance | Partial | Good semantics (section 3). Fails: error-alert contrast 3.32, top-bar focus ring 1.42, input border 2.11, pivot tabs ARIA, no focus trap, progress not announced. No assistive-technology audit. |
| UXA-02 | AI content labelled | Implemented | Panel titled "AI output" (`PlanOutput.jsx`); layer badges on every block (`Badge.jsx`); projections in a dashed "projected, assumption-based" box (`PlanSections.jsx`); chat speaker "Assistant" vs "You"; export sheets "AI Insertion Order Matrix", "AI Line Items", changed brief cells filled yellow with the original value in a comment (`strategy_svc/src/strategy_svc/export/excel.py`). Small gap: chat speaker says "Assistant", not "AI assistant". |
| UXA-03 | Tenant and demo banner always visible | Implemented | Top bar shows the environment on every screen (`TopBar.jsx`); banner "Synthetic demo data · AI proposes only · nothing is sent to an ad platform" on every screen including sign-in (`App.jsx`). Top bar stays in place while the main area scrolls (`.app-shell` 100vh). Banner text is fixed in code, not driven by config. |
| UXA-04 | Clear error messages | Partial | Envelope code and message shown; no stack traces (`http.py` 500 handler; `Alert.jsx`). Next-step text exists for `STATE_CONFLICT` and `STALE_PLAN_VERSION` only. Server messages are short and technical. The 500 message refers to a request id that the UI does not display. `BRIEF_INVALID` can include a Python exception type name (`strategy_svc/.../ingest/extractors.py`). See `error_message_catalogue.md`. |
| UXA-05 | Stage progress and cancel | Partial | Stage strip with status per stage, polled every second (`StageStrip.jsx`, `useRunState.js`). No cancel route or button. |
| UXA-06 | Confirmation before approve and export | Implemented | Pop-up with version, budget, warnings, channel split or action count, highlights; "Let me review once again" closes with no call (`ApproveModal.jsx`). Export is only possible after approval (`APPROVAL_REQUIRED`). |
| UXA-07 | Feedback captured | Partial | 1 to 5 rating and optional comment, stored in `feedback_ratings`, audited `feedback_recorded` (`FeedbackBar.jsx`, `routes_platform.py`). Only offered after approval; the API's `reason_code` is not offered in the UI; no rating per chat reply. |
| UXA-08 | Usability test with planners | Missing | No session notes found. |
| UXA-09 | Supported screens and browsers listed | Missing | No support list. Layout breakpoint at 1000 px exists. |
| UXA-10 | Locale formats | Missing | Numbers fixed to `en-US` (`format.js` `formatNumber`); dates use the browser locale; currency shown as a code next to the number. |

## 5. Suggested fixes (for a later approved change)

1. Darken `--c-danger` to about #9b2c2c or lighten the alert background so text reaches 4.5:1.
2. Use a white or yellow focus ring inside `.topbar`.
3. Darken the input border to at least #8a94a6 (about 3:1; check after change).
4. Add a focus trap and focus return to `ApproveModal.jsx`.
5. Add `role="status"` / `aria-live="polite"` to a short run-status line in `StageStrip.jsx`.
6. Fix the pivot tab ARIA or render plain buttons with `aria-pressed`.
7. Show the request id in `ErrorAlert` for `INTERNAL_ERROR`.

## Gaps and open actions

1. Run an automated scan (axe) and a keyboard and screen-reader pass in Chrome and Edge. Owner: frontend developer.
2. Decide supported browsers and laptop resolutions (UXA-09). Owner: product owner.
3. Plan one usability session with two planners before Pilot (UXA-08). Owner: product owner.
4. Locale formatting decision per client (UXA-10, Production gate). Owner: product owner.
5. Section 5 fixes need an approved documentation change before code (CLAUDE.md docs-first rule).
