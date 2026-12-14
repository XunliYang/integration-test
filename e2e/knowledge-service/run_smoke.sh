#!/usr/bin/env bash
# Smoke gate: is the deployment alive and does it offer the option lists the canvas needs?
# Runs in under a minute and never creates data, so it is safe on any instance.
set -euo pipefail
cd "$(dirname "$0")"
REPORT_DIR="${KS_REPORT_DIR:-reports}"
mkdir -p "$REPORT_DIR"
exec python3 -m pytest tests/test_smoke.py -m "p0 or p1" \
  --junitxml="${KS_JUNIT:-$REPORT_DIR/junit-smoke.xml}" "$@"
