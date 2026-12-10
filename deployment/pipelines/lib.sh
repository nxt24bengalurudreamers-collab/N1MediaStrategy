#!/usr/bin/env bash
# Shared helpers for the pipeline scripts. Runs on GitHub Actions Linux runners.
# Every value comes from environment variables (I-09). Nothing secret is printed.
set -euo pipefail

PIPE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$PIPE_DIR/../.." && pwd)"

PROJECT_NAME="${PROJECT_NAME:-media-engine}"
API_SERVICES=(platform strategy optimization)
ALL_SERVICES=(platform strategy optimization frontend)
SEVERITY_ORDER=(CRITICAL HIGH MEDIUM LOW)

log() { printf '[%s] %s\n' "$(date -u +%H:%M:%S)" "$*"; }

die() {
  printf '[%s] ERROR: %s\n' "$(date -u +%H:%M:%S)" "$*" >&2
  exit 1
}

need() {
  local v
  for v in "$@"; do
    [ -n "${!v:-}" ] || die "environment variable $v is not set"
  done
}

summary() {
  if [ -n "${GITHUB_STEP_SUMMARY:-}" ]; then
    printf '%s\n' "$*" >>"$GITHUB_STEP_SUMMARY"
  fi
}

# 12-character tag = first 12 characters of the commit SHA (doc 11 section 2).
short_tag() { printf '%s' "${1:0:12}"; }

# Names shared with Terraform (infra/aws/data_stores.tf, infra/gcp/compute.tf):
#   cluster / Cloud Run prefix : <project>-<env>
#   service                    : <project>-<env>-<svc>
#   migration task family / job: <project>-<env>-migrate-<svc>
cluster_name()  { printf '%s-%s' "$PROJECT_NAME" "$ENVIRONMENT"; }
service_name()  { printf '%s-%s-%s' "$PROJECT_NAME" "$ENVIRONMENT" "$1"; }
migrate_name()  { printf '%s-%s-migrate-%s' "$PROJECT_NAME" "$ENVIRONMENT" "$1"; }

# Image reference: <IMAGE_REGISTRY>/<container>:<tag>
image_ref() { printf '%s/%s:%s' "$IMAGE_REGISTRY" "$1" "$2"; }

# Tag part of an image reference (the text after the last colon).
tag_of() { printf '%s' "${1##*:}"; }

registry_login() {
  need IMAGE_REGISTRY CLOUD_PROVIDER
  local host="${IMAGE_REGISTRY%%/*}"
  case "$CLOUD_PROVIDER" in
    aws)
      need AWS_REGION
      aws ecr get-login-password --region "$AWS_REGION" |
        docker login --username AWS --password-stdin "$host" >/dev/null
      ;;
    gcp)
      gcloud auth configure-docker "$host" --quiet >/dev/null
      ;;
    *) die "CLOUD_PROVIDER must be aws or gcp" ;;
  esac
}

# Scan gate (G4). Reads a JSON object such as {"CRITICAL":0,"HIGH":2} on stdin.
# Fails when any finding is at or above the threshold.
severity_gate() {
  local svc="$1" threshold="$2" counts sev n i limit=-1
  counts="$(cat)"
  for i in "${!SEVERITY_ORDER[@]}"; do
    if [ "${SEVERITY_ORDER[$i]}" = "$threshold" ]; then limit=$i; fi
  done
  [ "$limit" -ge 0 ] || die "SCAN_FAIL_SEVERITY must be one of ${SEVERITY_ORDER[*]}"
  for i in $(seq 0 "$limit"); do
    sev="${SEVERITY_ORDER[$i]}"
    n="$(jq -r --arg s "$sev" '.[$s] // 0' <<<"$counts")"
    if [ "$n" -gt 0 ]; then
      die "$svc has $n $sev finding(s); threshold is $threshold (gate G4)"
    fi
  done
  log "$svc scan gate passed (threshold $threshold)"
}
