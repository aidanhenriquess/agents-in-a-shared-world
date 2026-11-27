#!/usr/bin/env bash
# The one command for the night (see README.md). All options go to overnight.py, e.g.:
#   ./run_all.sh --dry-run            plan + time estimates, nothing started
#   ./run_all.sh --deadline 07:30     full night, skip steps that would end after 07:30
#   ./run_all.sh --plan core          live trials only
# Uses the bench venv (httpx, psutil).
# Keeps the Mac awake for the whole run: caffeinate holds "no idle sleep" (-i), "no disk sleep" (-m) and "no system
# sleep on AC power" (-s) until overnight.py exits, including setup and the final table. Without it the Mac went into
# sleep and maintenance sleep, and every wake restarted the agents (fix-reviews end-to-end runs). Closing the lid
# still sleeps a MacBook without an external display; see README.md ("Keep the Mac awake").
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
BENCH="$(cd "$HERE/../../.." && pwd)"
PY="$BENCH/.venv/bin/python"
[ -x "$PY" ] || { echo "missing $PY - create the bench venv first (PRE_RUN_CHECKLIST.md)"; exit 2; }
cd "$HERE"
if [ "$(uname)" = "Darwin" ] && command -v caffeinate >/dev/null 2>&1 && [ -z "${OVERNIGHT_NO_CAFFEINATE:-}" ]; then
  exec caffeinate -i -m -s "$PY" "$HERE/overnight.py" "$@"
fi
exec "$PY" "$HERE/overnight.py" "$@"
