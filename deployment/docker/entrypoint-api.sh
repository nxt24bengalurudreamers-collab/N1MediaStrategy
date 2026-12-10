#!/bin/sh
# Entrypoint for the three API images (platform, strategy, optimization).
#   migrate : apply the database migrations once and exit. ECS runs this with command ["migrate"]
#             (deployment/infra/aws/compute.tf); Cloud Run jobs run it the same way (deploy.sh, gate G5).
#   serve   : start the API with uvicorn on $PORT (default 8000). This is the default command.
set -eu

APP_MODULE="${APP_MODULE:?APP_MODULE is not set (for example platform_svc.main:app)}"
PORT="${PORT:-8000}"

case "${1:-serve}" in
  migrate)
    exec python -c "from platform_svc.common.settings import get_settings; from platform_svc.common.db import get_engine, migrate; print('migrations applied now:', migrate(get_engine(get_settings())))"
    ;;
  serve)
    exec uvicorn "$APP_MODULE" --host 0.0.0.0 --port "$PORT"
    ;;
  *)
    echo "usage: entrypoint-api.sh migrate|serve" >&2
    exit 2
    ;;
esac
