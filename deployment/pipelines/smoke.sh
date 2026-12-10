#!/usr/bin/env bash
# Gate G7: smoke test through the public URL after a deploy.
#   1. Health of each API (GET /api/<svc>/v1/health) and the frontend (GET /).
#   2. UC-1 strategy run: create request, start run, poll, check the four trace layers.
#   3. UC-2 optimization run: NOT YET POSSIBLE. doc/api/09_api_contract.md has no endpoint that starts an
#      optimization run (gap G-API-1). The script stops here on purpose, so a deploy cannot pass silently.
# Env: SERVICE_URL, SMOKE_PROJECT_ID, SMOKE_DATASET_VERSION_ID
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

need SERVICE_URL SMOKE_PROJECT_ID SMOKE_DATASET_VERSION_ID
CURL=(curl -fsS --retry 6 --retry-delay 10 --retry-connrefused --max-time 30)

for svc in "${API_SERVICES[@]}"; do
  "${CURL[@]}" -o /dev/null "$SERVICE_URL/api/$svc/v1/health" || die "health failed for $svc (G7)"
  log "health ok: $svc"
done
"${CURL[@]}" -o /dev/null "$SERVICE_URL/" || die "frontend did not answer at / (G7)"
log "health ok: frontend"

# ---- UC-1: strategy run ----
payload="$(jq --arg p "$SMOKE_PROJECT_ID" --arg d "$SMOKE_DATASET_VERSION_ID" \
  '.project_id = $p | .dataset_version_id = $d' "$REPO_ROOT/deployment/scripts/smoke/uc1_request.template.json")"

request_id="$("${CURL[@]}" -X POST -H 'Content-Type: application/json' -d "$payload" \
  "$SERVICE_URL/api/strategy/v1/requests" | jq -r '.request_id')"
[ -n "$request_id" ] && [ "$request_id" != null ] || die "UC-1: request not created (G7)"

run="$("${CURL[@]}" -X POST -H 'Content-Type: application/json' -d '{}' \
  "$SERVICE_URL/api/strategy/v1/requests/$request_id/runs")"
run_id="$(jq -r '.run_id' <<<"$run")"
trace_id="$(jq -r '.trace_id' <<<"$run")"
[ "$run_id" != null ] && [ "$trace_id" != null ] || die "UC-1: run not started (G7)"
log "UC-1 run $run_id started"

# Poll up to 10 minutes. VERIFY the terminal status values against doc 09 (only "queued" is documented).
status=""
for _ in $(seq 1 60); do
  status="$("${CURL[@]}" "$SERVICE_URL/api/strategy/v1/runs/$run_id" | jq -r '.status')"
  case "$status" in
    completed | succeeded) break ;;
    failed | error) die "UC-1 run $run_id failed with status $status (G7)" ;;
  esac
  sleep 10
done
[ "$status" = completed ] || [ "$status" = succeeded ] || die "UC-1 run $run_id did not finish in 10 minutes (G7)"

# Four-layer check (I-18): every layer must hold at least one item.
traces="$("${CURL[@]}" "$SERVICE_URL/api/platform/v1/runs/$trace_id/traces")"
for layer in observed analysed proposed justified; do
  jq -e --arg l "$layer" '.layers[$l] | length > 0' <<<"$traces" >/dev/null ||
    die "UC-1 trace is missing the $layer layer (G7)"
done
log "UC-1 ok: four layers present"

# ---- UC-2: optimization run ----
die "UC-2 smoke not possible yet: doc/api/09_api_contract.md has no endpoint that starts an optimization run (gap G-API-1)."
