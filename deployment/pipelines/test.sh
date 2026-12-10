#!/usr/bin/env bash
# Gate G1: unit and API tests for the four containers, then the pack checks against the answer keys.
# Fails closed: a container without tests cannot ship.
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

for svc in "${API_SERVICES[@]}"; do
  dir="$REPO_ROOT/${svc}_svc"
  [ -d "$dir/tests" ] || die "$dir/tests not found. Every container needs tests before it can ship (G1)."
  log "tests: $svc"
  if [ -f "$dir/requirements.txt" ]; then
    python -m pip install --quiet -r "$dir/requirements.txt"
  fi
  (cd "$dir" && python -m pytest -q)
done

frontend="$REPO_ROOT/frontend_svc"
[ -f "$frontend/package.json" ] || die "$frontend/package.json not found (G1)."
log "tests: frontend"
(cd "$frontend" && npm ci --no-audit --no-fund && npm test --if-present)

# Pack checks: numeric pipeline against the DS24 answer keys (Phase 2 harness, D-017).
checks="$REPO_ROOT/deployment/scripts/pack_checks.py"
[ -f "$checks" ] || die "pack checks harness not written yet ($checks). Phase 2 work (G1)."
log "pack checks"
python -I "$checks"

summary "- G1 tests and pack checks passed"
