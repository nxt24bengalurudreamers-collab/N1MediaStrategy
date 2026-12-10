#!/usr/bin/env bash
# Gate G9 for the demo workflow.
#   promote  : the tag must exist in the registry AND be the tag currently live in dev on all four services.
#   rollback : the tag must exist in the registry. No live-tag rule, because rollback goes back in time.
# Usage: check_tag.sh <tag> <promote|rollback>
# Runs in the dev GitHub Environment, so ENVIRONMENT must be dev.
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

TAG="$(short_tag "${1:?usage: check_tag.sh <tag> <promote|rollback>}")"
MODE="${2:?usage: check_tag.sh <tag> <promote|rollback>}"
need IMAGE_REGISTRY CLOUD_PROVIDER ENVIRONMENT
[ "$ENVIRONMENT" = dev ] || die "check_tag.sh must run against dev (ENVIRONMENT=$ENVIRONMENT)"

tag_exists() { # $1 service
  case "$CLOUD_PROVIDER" in
    aws)
      aws ecr describe-images --repository-name "$PROJECT_NAME/$1" --image-ids "imageTag=$TAG" \
        --region "$AWS_REGION" >/dev/null 2>&1
      ;;
    gcp)
      gcloud artifacts docker images describe "$(image_ref "$1" "$TAG")" --project "$GCP_PROJECT_ID" \
        --format='value(image_summary.digest)' >/dev/null 2>&1
      ;;
  esac
}

live_tag_of() { # $1 service -> prints the tag currently running in dev
  case "$CLOUD_PROVIDER" in
    aws)
      local td image
      td="$(aws ecs describe-services --cluster "$(cluster_name)" --services "$(service_name "$1")" \
        --region "$AWS_REGION" --query 'services[0].taskDefinition' --output text)"
      image="$(aws ecs describe-task-definition --task-definition "$td" --region "$AWS_REGION" \
        --query 'taskDefinition.containerDefinitions[0].image' --output text)"
      tag_of "$image"
      ;;
    gcp)
      tag_of "$(gcloud run services describe "$(service_name "$1")" --region "$GCP_REGION" \
        --project "$GCP_PROJECT_ID" --format='value(spec.template.spec.containers[0].image)')"
      ;;
  esac
}

for svc in "${ALL_SERVICES[@]}"; do
  tag_exists "$svc" || die "tag $TAG is not in the registry for $svc"
done
log "tag $TAG exists for all four containers"

if [ "$MODE" = promote ]; then
  for svc in "${ALL_SERVICES[@]}"; do
    live="$(live_tag_of "$svc")"
    [ "$live" = "$TAG" ] || die "$svc is running $live in dev, not $TAG. Promote only the tag live in dev (G9)."
  done
  log "tag $TAG is live in dev on all four services"
elif [ "$MODE" != rollback ]; then
  die "mode must be promote or rollback"
fi

summary "- G9 passed: tag \`$TAG\` ($MODE)"
