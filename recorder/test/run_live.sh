#!/usr/bin/env bash
# Takes the shared BENCH/.paper_lock (ports 25565/8080), runs test/harness.py, always releases the lock.
#   recorder/test/run_live.sh scripted|observer|tickcost|tools|fireguard|all
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
BENCH="$(cd "$HERE/../.." && pwd)"
LOCK="$BENCH/.paper_lock"
OWNER="mcrec-recorder-tests"

until mkdir "$LOCK" 2>/dev/null; do
  echo "[run_live] $LOCK is held by: $(cat "$LOCK/owner" 2>/dev/null || echo '?'); retrying in 60 s"
  sleep 60
done
release() {
  rm -f "$LOCK/owner"
  rmdir "$LOCK" 2>/dev/null || true
}
trap release EXIT
trap 'exit 130' INT TERM HUP
echo "$OWNER $(date -u +%Y-%m-%dT%H:%M:%SZ) pid=$$" > "$LOCK/owner"

MCREC_LOCK_HELD=1 python3 "$HERE/harness.py" "$@"
