#!/usr/bin/env bash
# verify-part1: kit mock pass (no LM Studio): mock LLM on 18677, Paper on 25676, MindServer 8098.
#   bash kit_mock_verify.sh <outDir> <paperSrcDir>
set -uo pipefail
OUT="${1:?outDir}"; PAPER_SRC="${2:?paper src}"
KIT="<BENCH>/research/optimization/overnight"
PY="<BENCH>/.venv/bin/python"
MOCK_PORT=18677
mkdir -p "$OUT"
node "$KIT/mock/mock_lmstudio.mjs" --port $MOCK_PORT --log "$OUT/mock_requests.jsonl" --events "$OUT/mock_events.jsonl" > "$OUT/mock_console.log" 2>&1 &
MOCK_PID=$!
trap 'kill $MOCK_PID 2>/dev/null' EXIT
sleep 1
"$PY" "$KIT/overnight.py" --mock "http://127.0.0.1:$MOCK_PORT/v1" --out "$OUT" --mc-port 25676 --mindserver-port 8098 \
  --server-src "$PAPER_SRC" --allow-battery --plan core --models qwen36,andy42 --ks 2 --arms on,off,off_fixes \
  --warmup-min 0.3 --measure-min 1.2 --cooldown-s 5 --probe-rounds 1
RC=$?
echo "overnight.py exit code: $RC"
curl -s "http://127.0.0.1:$MOCK_PORT/stats"; echo
exit $RC
