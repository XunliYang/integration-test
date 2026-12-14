#!/usr/bin/env bash
# FIT layer: integration correctness against a running deployment.
#
#   ./run_fit.sh                     # P0 + P1
#   KS_MARKERS="p0 or p1 or p2" ./run_fit.sh   # add the three P2 cases
#   ./run_fit.sh -k retrieval        # narrow down while debugging
set -euo pipefail
cd "$(dirname "$0")"

if [ -f ../.env ]; then
  set -a; . ../.env; set +a
fi

if [ -z "${KS_BASE_URL:-}" ] && [ -z "${KS_API_URL:-}" ]; then
  echo "KS_BASE_URL (or KS_API_URL) must be set -- see ../.env.template" >&2
  exit 2
fi

if [ ! -f fixtures/sentinel.md ]; then
  echo "generating fixtures"
  python3 fixtures/make_fixtures.py
fi

MARKERS="${KS_MARKERS:-p0 or p1}"
echo "== FIT run: markers '${MARKERS}' against ${KS_API_URL:-$KS_BASE_URL}"
REPORT_DIR="${KS_REPORT_DIR:-reports}"
mkdir -p "$REPORT_DIR"
JUNIT="${KS_JUNIT:-$REPORT_DIR/junit-fit.xml}"
echo "== JUnit XML: $JUNIT"
exec python3 -m pytest tests -m "${MARKERS}" --junitxml="$JUNIT" "$@"
