#!/usr/bin/env bash
# Gates G5 to G6: run the three schema migrations (optional), then point all four services at one tag.
# Usage: deploy.sh <commit-sha-or-tag> <true|false>   (second argument = run migrations)
# Env:   CLOUD_PROVIDER, ENVIRONMENT, IMAGE_REGISTRY, PROJECT_NAME, and AWS_REGION or GCP_PROJECT_ID/GCP_REGION
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

TAG="$(short_tag "${1:?usage: deploy.sh <tag> <true|false>}")"
RUN_MIGRATIONS="${2:?usage: deploy.sh <tag> <true|false>}"
need IMAGE_REGISTRY CLOUD_PROVIDER ENVIRONMENT

# ---------- AWS (ECS Fargate) ----------

# Registers a new revision of a task definition family with a new image.
# $1 family, $2 container name, $3 image, $4 keep command (true for migrations, false for services)
aws_register_revision() {
  need AWS_REGION
  local family="$1" container="$2" image="$3" keep="$4" work
  work="$(mktemp -d)"
  aws ecs describe-task-definition --task-definition "$family" --region "$AWS_REGION" \
    --query taskDefinition --output json >"$work/td.json"
  jq --arg c "$container" --arg img "$image" --argjson keep "$keep" '
    {family, taskRoleArn, executionRoleArn, networkMode, requiresCompatibilities, cpu, memory,
     runtimePlatform, volumes, placementConstraints,
     containerDefinitions: (.containerDefinitions | map(
       if .name == $c then (.image = $img | if $keep then . else del(.command) end) else . end))}
    | with_entries(select(.value != null))' "$work/td.json" >"$work/new.json"
  aws ecs register-task-definition --cli-input-json "file://$work/new.json" --region "$AWS_REGION" \
    --query taskDefinition.taskDefinitionArn --output text
  rm -rf "$work"
}

aws_migrate() { # $1 service, $2 tag
  need AWS_REGION
  local svc="$1" arn net task code
  arn="$(aws_register_revision "$(migrate_name "$svc")" "$svc" "$(image_ref "$svc" "$2")" true)"
  net="$(aws ecs describe-services --cluster "$(cluster_name)" --services "$(service_name "$svc")" \
    --region "$AWS_REGION" --query 'services[0].networkConfiguration.awsvpcConfiguration' --output json)"
  task="$(aws ecs run-task --cluster "$(cluster_name)" --task-definition "$arn" --launch-type FARGATE \
    --network-configuration "{\"awsvpcConfiguration\": $net}" --region "$AWS_REGION" \
    --query 'tasks[0].taskArn' --output text)"
  [ -n "$task" ] && [ "$task" != None ] || die "run-task failed for migrate-$svc"
  log "migrate $svc: task $task"
  aws ecs wait tasks-stopped --cluster "$(cluster_name)" --tasks "$task" --region "$AWS_REGION" ||
    die "migrate-$svc did not stop in time (G5)"
  code="$(aws ecs describe-tasks --cluster "$(cluster_name)" --tasks "$task" --region "$AWS_REGION" \
    --query 'tasks[0].containers[0].exitCode' --output text)"
  [ "$code" = 0 ] || die "migrate-$svc exit code $code (G5). Live services unchanged."
}

aws_deploy_service() { # $1 service, $2 tag
  need AWS_REGION
  local arn
  arn="$(aws_register_revision "$(service_name "$1")" "$1" "$(image_ref "$1" "$2")" false)"
  aws ecs update-service --cluster "$(cluster_name)" --service "$(service_name "$1")" \
    --task-definition "$arn" --region "$AWS_REGION" --query service.serviceName --output text >/dev/null
}

aws_wait_stable() {
  need AWS_REGION
  local services=() s
  for s in "${ALL_SERVICES[@]}"; do services+=("$(service_name "$s")"); done
  aws ecs wait services-stable --cluster "$(cluster_name)" --services "${services[@]}" --region "$AWS_REGION" ||
    die "services not stable in time (G6). The circuit breaker rolls back a failed deploy."
}

# ---------- GCP (Cloud Run) ----------

gcp_migrate() { # $1 service, $2 tag
  need GCP_PROJECT_ID GCP_REGION
  local svc="$1" job exec_name ok
  job="$(migrate_name "$svc")"
  gcloud run jobs update "$job" --image "$(image_ref "$svc" "$2")" \
    --region "$GCP_REGION" --project "$GCP_PROJECT_ID" --quiet >/dev/null
  # VERIFY ON FIRST RUN: --format of the execute output and the succeededCount field.
  exec_name="$(gcloud run jobs execute "$job" --region "$GCP_REGION" --project "$GCP_PROJECT_ID" \
    --wait --quiet --format='value(metadata.name)')" || die "migrate-$svc failed to run (G5)"
  ok="$(gcloud run jobs executions describe "$exec_name" --region "$GCP_REGION" --project "$GCP_PROJECT_ID" \
    --format='value(succeededCount)')"
  [ "$ok" = 1 ] || die "migrate-$svc did not succeed (G5). Live services unchanged."
}

gcp_deploy_service() { # $1 service, $2 tag
  need GCP_PROJECT_ID GCP_REGION
  # Updating only the image keeps the configuration Terraform set. Cloud Run waits until the
  # new revision is ready; if it never becomes ready, traffic stays on the previous revision.
  gcloud run services update "$(service_name "$1")" --image "$(image_ref "$1" "$2")" \
    --region "$GCP_REGION" --project "$GCP_PROJECT_ID" --quiet >/dev/null
}

# ---------- main ----------

if [ "$RUN_MIGRATIONS" = true ]; then
  for svc in "${API_SERVICES[@]}"; do
    log "migrate $svc"
    case "$CLOUD_PROVIDER" in
      aws) aws_migrate "$svc" "$TAG" ;;
      gcp) gcp_migrate "$svc" "$TAG" ;;
      *) die "CLOUD_PROVIDER must be aws or gcp" ;;
    esac
  done
else
  log "migrations skipped (rollback or no schema change requested)"
fi

for svc in "${ALL_SERVICES[@]}"; do
  log "deploy $svc to $TAG"
  case "$CLOUD_PROVIDER" in
    aws) aws_deploy_service "$svc" "$TAG" ;;
    gcp) gcp_deploy_service "$svc" "$TAG" ;;
  esac
done

if [ "$CLOUD_PROVIDER" = aws ]; then
  log "waiting for services to become stable"
  aws_wait_stable
fi

summary "- deployed tag \`$TAG\` to \`$ENVIRONMENT\` on $CLOUD_PROVIDER (migrations: $RUN_MIGRATIONS)"
