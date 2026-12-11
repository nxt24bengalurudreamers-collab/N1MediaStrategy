# Flow — Optimization v1 review chat, approval, memory write and optimized strategy file

Status: **Accepted 2026-12-11 (I-59).** Diagram: `doc/flowDetails/optimization_v1_review_memory_flow.drawio`. Design: `doc/data/optimization_v1_pipeline.md` section 10; memory: `doc/data/optimization_memory_v1.md`. Run flow before this: `doc/flowDetails/optimization_v1_flow.md`.

## Steps

| # | UI action | API (method, path) | Handler | Writes | Error exit |
|---|---|---|---|---|---|
| 1 | Planner asks, pushes back or adds client context | `POST /api/optimization/v1/runs/{run_id}/chat` `{message}` → `{message_id, reply, layers{observed, analysed, proposed, justified}, regenerated, plan_version, warnings}` | `plan_runs.post_chat` → `services.chat.run_chat` | `chat_messages` (user, assistant with layers), `llm_calls`, `trace_links` `replied_to`, `replied_with`, `answered_by`, `audit_events` `chat_turn` | 409 `STATE_CONFLICT` (no plan yet), 502 provider error (plan unchanged), 404 |
| 2 | (explain only) | same | `regenerate_plan=false` | as above; version unchanged | invalid JSON → reply "plan unchanged", warning `invalid_chat_output` |
| 3 | (change) | same | Missing blocks carried over from version n; missing lines keep current amounts; planner message becomes the first reasoning line; strict check → one repair → lenient; `assemble`; `checks` | `plan_versions` n+1 (`parent_version`, `change_request`), `reasoning_traces` ×4, `trace_links` `produced_by`, `cites_memory`, `created_version`, `audit_events` `plan_regenerated` | incomplete → previous version stays; blocking failure → version invalid, run `needs_review` (approval blocked until a valid version) |
| 4 | Click **Approve strategy** | `POST /runs/{run_id}/approval/preview` → `{plan_version, highlights, budget{total, allocated, unallocated}, warnings}` | `plan_runs.approval_preview` | — | 409 `STATE_CONFLICT` (run not succeeded or latest invalid) |
| 5 | Click **Approve** in the pop-up ("Let me review once again" closes it) | `POST /runs/{run_id}/approval` `{plan_version, decision: "approve", comment?}` → 201 `{approval_id, plan_version, export{file_name, download_url}, memory_id}` | `plan_runs.approve` → `export.excel.build_optimization_xlsx` → `routes.on_approved` → `memory.add_from_run` | `approvals` (plan sha256), `final_plan_<run>.xlsx`, `runs.approval_status`, `optimization_memory` +1, `trace_links` `approved_as`, `exported_as`, `added_memory`; `audit_events` `plan_approved`, `export_created`, `memory_row_added` | 409 `STALE_PLAN_VERSION`, 409 already approved; memory step failure → `post_approval_failed` audited, approval stands |
| 6 | Click **Download** | `GET /runs/{run_id}/export` → `.xlsx` | `plan_runs.export` | `audit_events` `export_downloaded` | 409 `APPROVAL_REQUIRED` |
| 7 | People apply the changes in DV360 | — (outside the engine) | — | — | — |

## Decision gates

| Gate | Yes | No |
|---|---|---|
| Run has a version and is `succeeded` or `needs_review` | call the model | 409 |
| Chat JSON valid | use answer | "plan unchanged" reply |
| `regenerate_plan` | build version n+1 | explain only |
| New proposal passes strict (or lenient after repair) checks | assemble | previous version stays current |
| Blocking budget checks | valid version, run `succeeded` | invalid version, `needs_review` |
| Latest version valid and run succeeded | approval allowed | 409 |
| Approved | download | 409 `APPROVAL_REQUIRED` |

## What the memory row keeps

Brand, domain, subdomain, market, objective, flight, checkpoint day (day N of M), budget position, KPI snapshot per line, situation, action taken (budget moves, settings, dimension actions), reasoning lines, planner notes (chat messages and approval comment), verdict, approver, run, approval and version ids. Later runs of the same environment and domain read it.
