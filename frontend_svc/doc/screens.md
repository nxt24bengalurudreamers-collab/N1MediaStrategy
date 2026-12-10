# Screens (V1 demo)

Source: `doc/architecture/12_v1_demo_build_spec.md` section 4.

- **Sign in**: username and password. The token is kept in the browser session only.
- **Top bar**: product name, environment (switcher for platform admins only), user and role, log out. A banner
  reads "Synthetic demo data, AI proposes only, nothing is sent to an ad platform".
- **Strategy and Optimization tabs** (same layout):
  - Left column, top: use case, file picker (`.xlsx` for strategy, `.csv` for optimization), Upload and run.
  - Left column, under the upload: the stage strip (uploading, extracting, calling the LLM, parsing the output,
    validating, saved) polled from the run.
  - Left column, bottom: the AI output for the chosen version: budget bar, channel split or quadrant diagnosis,
    insertion orders or actions, guardrails, the four layers, and projections in a dashed box.
  - Right column: review and approval. Chat, with each reply's four layers and a "new plan version" tag. The
    top-right button opens the approval pop-up: Approve, or "Let me review once again" (closes, no call). After
    approval: Download Excel and a 1 to 5 rating.
- **Admin tab** (admins only): analytics, AI ops (LLM calls, providers, errors, fallbacks), governance (audit
  events, uploads with PII findings, approvals), users (list and create).
