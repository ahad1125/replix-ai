#!/bin/sh
set -e

celery -A app.core.celery_app worker -B -s /tmp/celerybeat-schedule --pool=solo --loglevel=info &
CELERY_PID=$!

trap 'kill -TERM $CELERY_PID 2>/dev/null || true' INT TERM

exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}"
