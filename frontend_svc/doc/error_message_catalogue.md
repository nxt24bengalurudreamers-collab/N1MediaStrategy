# Error message catalogue (V1 demo)

Status: Draft (added 2026-12-11)
Checklist items covered: UXA-04, DGV-04 (support), DOC-03 (support)
Owner role: Platform developer (codes), product owner (user wording)

## 1. How errors reach the user

- Every API error has one envelope: `{"error": {"code", "message", "request_id", "trace_id", "details"}}` plus the `X-Request-Id` header (`platform_svc/src/platform_svc/api/http.py`).
- The UI turns it into `ApiError` (`frontend_svc/src/api/client.js`) and shows the message and the code in a red box (`frontend_svc/src/components/Alert.jsx`). For `PII_BLOCKED` it also lists the column names. Stack traces are never shown.
- Errors inside a background run do not come back as HTTP errors. The run ends `failed` or `needs_review` and the stage strip shows `CODE: message` (`StageStrip.jsx`).
- Source list: grep of `ApiError(`, `ProviderError(`, `NeedsReview(` and blocking checks in `platform_svc/src`, `strategy_svc/src`, `optimization_svc/src` on 2026-12-11. Cross-checked with `doc/api/09_api_contract.md` section 4.

"Message" below is the server text as written in code. "Plain meaning" and "What to do" are the suggested user wording.

## 2. HTTP errors (shown in a red box)

| HTTP | Code | Message (server) | Plain meaning | What the user should do |
|---|---|---|---|---|
| 401 | `UNAUTHENTICATED` | "invalid username or password" | Sign-in details wrong, or the account is inactive | Check the username and password. After repeated failures, ask an admin |
| 401 | `UNAUTHENTICATED` | "sign in required" / "session expired; sign in again" | No valid session | Sign in again. The UI returns to the sign-in page by itself |
| 403 | `FORBIDDEN` | "admin role required" | Admin page or action for a non-admin | Ask an admin |
| 403 | `FORBIDDEN` | "only admins can switch environments" / "this admin cannot switch to that environment" | Environment switch not allowed | Use your own environment; ask the platform admin |
| 403 | `FORBIDDEN` | "a client admin can add end users to their own environment only" | Client admin tried to add an admin or another tenant's user | Ask the platform admin |
| 404 | `NOT_FOUND` | "use case is not enabled for this environment" | The use case or campaign is not set up for this client | Pick another use case; ask the admin |
| 404 | `NOT_FOUND` | "campaign folder is not on the server" | The demo data folder is missing | Report to the platform team (`CAMPAIGN_FOLDERS_ROOT`) |
| 404 | `NOT_FOUND` | "run not found in this environment", "upload not found ...", "plan version not found", "no plan yet for this run", "environment not found", "stored object not found" | The item does not exist in your current environment | Check the environment in the top bar; start a new run |
| 409 | `STATE_CONFLICT` | "chat opens when a plan is ready (succeeded or needs_review)" | Chat before the run finished | Wait for the run to finish |
| 409 | `STATE_CONFLICT` | "only a succeeded run can be approved" | Approval on a running, failed or needs-review run | Wait, or ask in chat for a corrected version |
| 409 | `STATE_CONFLICT` | "this run is already approved" | Second approval | Nothing; download the file |
| 409 | `STATE_CONFLICT` | "the latest plan version is not valid; ask for a new version in chat" | Latest version failed checks | Ask in chat for a corrected version |
| 409 | `STATE_CONFLICT` | "username already exists" | Duplicate user | Choose another username |
| 409 | `STALE_PLAN_VERSION` | "a newer plan version exists; review it before approving" | The plan changed after the pop-up opened | Close the pop-up, review the latest version, approve again |
| 409 | `APPROVAL_REQUIRED` | "approve the plan before downloading the Excel file" | Download before approval | Approve first |
| 422 | `VALIDATION_FAILED` | "the request is not valid" (`details.fields`: field and rule, never the value) | A field breaks a rule (for example chat over 2,000 characters) | Shorten or correct the input |
| 422 | `VALIDATION_FAILED` | "the file is empty" / "the file is larger than N MB" | Upload size rule (`MAX_UPLOAD_MB`, default 25) | Use a non-empty file under the limit |
| 422 | `VALIDATION_FAILED` | "this upload belongs to another use case family" / "upload was made for a different use case" | Upload and run do not match | Upload again for the chosen use case |
| 422 | `VALIDATION_FAILED` | "role must be admin or end_user", "end users need an environment_id", "password must be at least 12 characters" | User form rules | Correct the form |
| 422 | `FILE_TYPE_NOT_ALLOWED` | "this use case accepts .xlsx, .xlsm" (also checked in the browser) | Wrong file type | Save the brief as Excel |
| 422 | `FILE_TYPE_NOT_ALLOWED` | "the file could not be read as a table" | The PII scan could not read the file | Re-save the file; check it opens in Excel |
| 422 | `ANSWER_KEY_FILE_REJECTED` | "files under _answer_key are test oracles and are not accepted" | Test answer file uploaded | Upload the brief, not an answer key |
| 422 | `PII_BLOCKED` | "the file holds direct identifiers and was not stored" (`details.columns`, `details.findings`) | Emails, phone numbers, card numbers or identifier columns found | Remove or mask the listed columns, then upload again. Never upload personal data |
| 422 | `BRIEF_INVALID` | "sheet 'X' is missing", "column 'X' missing in 'Y'", "header row not found", "'X' is not a number/date", "currency is not stated in the brief", "the folder has no media brief", "the folder holds more than one media brief" | Brief layout not as expected (optimization brief parser) | Fix the named sheet, column or cell |
| 422 | `BUDGET_MISMATCH` | "IO budgets do not add up to the total budget" / "line budgets do not add up to their IO budget" | Brief totals inconsistent | Fix the brief budgets |
| 429 | `RATE_LIMITED` | "too many failed logins; wait 10 minutes" | Lockout after `LOGIN_MAX_FAILURES` (default 5) | Wait 10 minutes or ask an admin |
| 500 | `INTERNAL_ERROR` | "internal error; the request id identifies the log entry" | Unexpected server error | Try again; report the time (IST) and the action. The UI does not show the request id yet |
| 500 | `INTERNAL_ERROR` | "no active environment is configured" | Set-up problem | Report to the platform team |
| 502 | `LLM_TIMEOUT`, `LLM_PROVIDER_ERROR`, `LLM_NOT_CONFIGURED` | "the model did not answer; the plan is unchanged" | Chat turn failed at the model | Send the message again later; the plan did not change |
| 400 | `VALIDATION_FAILED` | "invalid storage uri" / "unknown storage uri scheme" | Stored file path problem | Report to the platform team |

## 3. Run outcome codes (stage strip, `GET /runs/{run_id}` `error.code`)

| Run status | Code | Plain meaning | What the user should do |
|---|---|---|---|
| needs_review | `LLM_INVALID_OUTPUT` | The model's answer missed required parts after one repair | Ask in chat for a complete plan, or start a new run |
| needs_review | `BUDGET_EXCEEDED` | Allocations do not add up to the budget (or a negative line) | Ask in chat to keep the total exact |
| needs_review | `BUDGET_CHANGED` | Strategy plan changed the brief's total budget cell | Ask in chat to keep the client total |
| needs_review | `BUDGET_NOT_FOUND` | No total budget found in the brief | Add a "Total budget" label and value to the brief and upload again |
| failed | `LLM_TIMEOUT`, `LLM_PROVIDER_ERROR`, `LLM_NOT_CONFIGURED` | The model did not answer after retries and fallback | Try again later; admin checks AI Ops |
| failed | `UNSUPPORTED_FORMAT` | Strategy brief is not an Excel workbook | Upload `.xlsx` |
| failed | `BRIEF_INVALID` | Workbook cannot be read or has no values | Re-save the workbook in Excel |
| failed | `DATA_INVALID` | Optimization CSV not UTF-8, empty, or the creative delivery file is missing | Report to the platform team (demo data issue) |
| failed | `VALIDATION_FAILED` | Optimization run not started from a selected folder | Use **Select folder and run** |
| failed | `PLAYBOOK_MISSING`, `CONFIG_MISSING`, `MEMORY_MISSING`, `MEMORY_INVALID` | A configured file is missing or malformed | Report to the platform team |
| failed | `INTERRUPTED` | The service restarted during the run | Start the run again |
| failed | `INTERNAL_ERROR` | Unexpected pipeline error | Start again; report the trace id under Stages |

## 4. Browser-only codes (`client.js`, `Alert.jsx`)

| Code | When | What to do |
|---|---|---|
| `NETWORK_ERROR` | "The server could not be reached. Check that the backend is running." | Check the services are started (`start.bat`) |
| `HTTP_<status>` | The server answered without the envelope (for example a proxy error) | Try again; report |
| `UNEXPECTED` | A non-API error in the page | Reload the page |

## Gaps and open actions

1. Server messages are short and technical; only two codes have next-step text in the UI (`Alert.jsx` `CONFLICT_NOTES`). Proposal: move the "What to do" column into the UI. Owner: frontend developer, after approval.
2. Show the request id for 500 errors. Owner: frontend developer.
3. `BRIEF_INVALID` from the strategy extractor includes the Python exception type name. Owner: strategy developer.
4. Optimization schema checks cover required columns and dates; units and date ranges are not checked with named codes (DGV-04 Partial). Owner: optimization developer.
5. No OpenAPI error schema per route (DOC-03). FastAPI serves `/api/openapi.json` but error bodies are not described there.
