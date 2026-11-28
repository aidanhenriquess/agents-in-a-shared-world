#!/usr/bin/env bash
# Waits until BENCH/.paper_lock is free, takes it, runs the Flashback A/B live test (fb_live.py: recorder/test harness,
# McRec only vs McRec + the pinned Flashback jar, two plain mineflayer bots), always releases the lock.
#   recorder/third_party/flashback/live_test/run_ab.sh [out.json] [--seconds 420] [--segment 120] [--variants off,on]
# Summary: python3 live_test/analyze_ab.py <out.json>
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
BENCH="$(cd "$HERE/../../../.." && pwd)"
LOCK="$BENCH/.paper_lock"
OUT="${1:-$BENCH/recorder/test/_server/flashback_ab_$(date +%Y%m%d_%H%M%S).json}"
shift || true
until mkdir "$LOCK" 2>/dev/null; do
  echo "[run_ab] $(date +%T) $LOCK held by: $(cat "$LOCK/owner" 2>/dev/null || echo '?'); retry in 60 s"
  sleep 60
done
release() { rm -f "$LOCK/owner"; rmdir "$LOCK" 2>/dev/null || true; echo "[run_ab] lock released $(date +%T)"; }
trap release EXIT
trap 'exit 130' INT TERM HUP
echo "flashback-live-test $(date -u +%Y-%m-%dT%H:%M:%SZ) pid=$$" > "$LOCK/owner"
echo "[run_ab] lock taken $(date +%T)"
MCREC_LOCK_HELD=1 python3 "$HERE/fb_live.py" "$OUT" "$@"
