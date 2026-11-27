#!/usr/bin/env bash
# End-to-end validation of the kit WITHOUT LM Studio: mock LLM server + a throwaway Paper server.
#   bash validate_mock.sh [paper_src_dir] [out_dir]
# - starts mock/mock_lmstudio.mjs on 127.0.0.1:18622 (fake_lms drives its load/unload/ps)
# - runs the full plan (both models, K 3 and 10, ON and OFF, latency scripts A/B/C at 1 and 10 agents) with short
#   windows on Minecraft port 25622 / MindServer 8622, plus one LM Studio variant (REST load path) and one sim variant
# - injects two failures: an exception in B-andy42-K3-on (attempt 1) and a mock "engine crash" during
#   B-qwen36-K3-off (attempt 1), which run_health.py must catch; both steps must be retried and the night must go on
# - stops everything it started
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
BENCH="$(cd "$HERE/../../.." && pwd)"
PAPER_SRC="${1:?paper source dir with jar, libraries/, cache/, eula.txt (not the bench server/live)}"
OUT="${2:-$HERE/runs/$(date +%Y%m%d-%H%M)_validate_MOCK}"
MOCK_PORT=18622
mkdir -p "$OUT"
node "$HERE/mock/mock_lmstudio.mjs" --port $MOCK_PORT --log "$OUT/mock_requests.jsonl" --events "$OUT/mock_events.jsonl" \
  > "$OUT/mock_console.log" 2>&1 &
MOCK_PID=$!
trap 'kill $MOCK_PID 2>/dev/null; [ -n "${CRASH_PID:-}" ] && kill $CRASH_PID 2>/dev/null' EXIT
sleep 1
# crash injector: once B-qwen36-K3-off attempt 1 is measuring, "crash" the engine
( while ! grep -q "### START B-qwen36-K3-off (attempt 1" "$OUT/kit_log.txt" 2>/dev/null; do sleep 2; done
  while ! grep -q "mindcraft started" "$OUT/logs/B-qwen36-K3-off.log" 2>/dev/null; do sleep 2; done
  sleep 45; curl -s -X POST "http://127.0.0.1:$MOCK_PORT/__mock/crash" > "$OUT/crash_injected.json"
  echo "crash injected at $(date +%T)" >> "$OUT/crash_injected.json" ) &
CRASH_PID=$!
"$BENCH/.venv/bin/python" "$HERE/overnight.py" --mock "http://127.0.0.1:$MOCK_PORT/v1" --out "$OUT" \
  --mc-port 25622 --mindserver-port 8622 --server-src "$PAPER_SRC" --allow-battery \
  --warmup-min 0.5 --measure-min 1.5 --cooldown-s 5 --sim-min 0.6 --sim-warmup-min 0.2 --probe-rounds 1 \
  --variants andy42_flash_attention,summary_cap_off --fail-step B-andy42-K3-on --run-tests "${@:3}"
RC=$?
echo "overnight.py exit code: $RC"
curl -s "http://127.0.0.1:$MOCK_PORT/stats"; echo
exit $RC
