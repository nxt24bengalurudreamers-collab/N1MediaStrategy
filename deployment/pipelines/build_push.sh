#!/usr/bin/env bash
# Gates G2 to G4: build the four images, push them, and run the scan gate.
# Usage: build_push.sh <commit-sha>
# Env:   CLOUD_PROVIDER, IMAGE_REGISTRY, SCAN_FAIL_SEVERITY, and AWS_REGION (aws) or GCP_PROJECT_ID/GCP_REGION (gcp)
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

TAG="$(short_tag "${1:?usage: build_push.sh <commit-sha>}")"
need IMAGE_REGISTRY CLOUD_PROVIDER SCAN_FAIL_SEVERITY
registry_login

scan_aws() { # $1 service, $2 tag
  need AWS_REGION
  local repo="$PROJECT_NAME/$1"
  aws ecr wait image-scan-complete --repository-name "$repo" --image-id "imageTag=$2" --region "$AWS_REGION" ||
    die "scan did not complete for $repo:$2 (G4)"
  aws ecr describe-image-scan-findings --repository-name "$repo" --image-id "imageTag=$2" --region "$AWS_REGION" \
    --query 'imageScanFindings.findingSeverityCounts' --output json |
    severity_gate "$1" "$SCAN_FAIL_SEVERITY"
}

scan_gcp() { # $1 service, $2 image reference with tag
  need GCP_PROJECT_ID GCP_REGION
  local base="${2%:*}" digest counts
  digest="$(gcloud artifacts docker images describe "$2" --project "$GCP_PROJECT_ID" --format='value(image_summary.digest)')"
  [ -n "$digest" ] || die "could not read the digest for $2 (G4)"
  # Artifact Registry scans on push. Waiting a fixed time is the V1 approach.
  # VERIFY ON FIRST RUN: replace with a scan-status check once the output format is confirmed.
  log "waiting ${SCAN_WAIT_SECONDS:-300}s for Artifact Registry scan of $1"
  sleep "${SCAN_WAIT_SECONDS:-300}"
  counts="$(gcloud artifacts docker images list-vulnerabilities "$base@$digest" --project "$GCP_PROJECT_ID" --format=json |
    jq -c '[.[].vulnerability.effectiveSeverity] | group_by(.) | map({(.[0]): length}) | add // {}')"
  severity_gate "$1" "$SCAN_FAIL_SEVERITY" <<<"$counts"
}

for svc in "${ALL_SERVICES[@]}"; do
  ctx="$REPO_ROOT/${svc}_svc"
  [ -f "$ctx/Dockerfile" ] || die "$ctx/Dockerfile not found. Product code is not written yet (Phase 2)."
  img="$(image_ref "$svc" "$TAG")"

  log "build $img"
  # Context is the repository root: the Dockerfile copies platform_svc (shared library) into every image (decision D-050).
  docker build --pull -f "$ctx/Dockerfile" -t "$img" "$REPO_ROOT"

  log "push $img"
  docker push "$img" >/dev/null

  case "$CLOUD_PROVIDER" in
    aws) scan_aws "$svc" "$TAG" ;;
    gcp) scan_gcp "$svc" "$img" ;;
  esac
  summary "- built and pushed \`$img\`"
done
