#!/usr/bin/env bash
# SIT layer: deployment and upgrade. These cases own a Compose project of their own.
#
#   KS_COMPOSE_FILE=/path/docker-compose.yml ./run_sit.sh
#
# The deployment is started, probed and torn down here; nothing is asserted against
# the instance under test, and `down -v` only ever targets KS_PROJECT_NAME.
set -euo pipefail
cd "$(dirname "$0")"

if [ -f ../.env ]; then
  set -a; . ../.env; set +a
fi

if [ ! -f fixtures/sentinel.md ]; then
  echo "generating fixtures"
  python3 fixtures/make_fixtures.py
fi

: "${KS_COMPOSE_FILE:?KS_COMPOSE_FILE must point at the compose file of the deployment the harness owns}"
PROJECT="${KS_PROJECT_NAME:-ks-sit}"

compose() { docker compose -p "$PROJECT" -f "$KS_COMPOSE_FILE" "$@"; }

cleanup() { compose down -v --remove-orphans >/dev/null 2>&1 || true; }
trap cleanup EXIT

echo "== SIT: cold start of project ${PROJECT}"
compose up -d --wait
docker compose -p "$PROJECT" -f "$KS_COMPOSE_FILE" ps

export KS_BASE_URL="${KS_BASE_URL:-http://localhost:8080}"
REPORT_DIR="${KS_REPORT_DIR:-reports}"
mkdir -p "$REPORT_DIR"
exec python3 -m pytest tests/test_deploy.py -m sit \
  --junitxml="${KS_JUNIT:-$REPORT_DIR/junit-sit.xml}" "$@"
