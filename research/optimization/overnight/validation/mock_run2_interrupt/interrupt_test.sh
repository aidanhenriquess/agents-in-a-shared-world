#!/usr/bin/env bash
# Ctrl-C during a live trial, then --resume, then a STOP file (mock + Paper 25622)
set -u
K="<BENCH>/research/optimization/overnight"; PY="<BENCH>/.venv/bin/python"; O="<SCRATCH>/opt/overnight-kit/validate_run3"; PAPER="<SCRATCH>/opt/overnight-kit/../../paper_test"
node "$K/mock/mock_lmstudio.mjs" --port 18622 --log "$O/mock_requests.jsonl" --events "$O/mock_events.jsonl" > "$O/mock_console.log" 2>&1 &
MOCK=$!; sleep 1
ARGS=(--mock http://127.0.0.1:18622/v1 --mc-port 25622 --mindserver-port 8622 --server-src "$PAPER" --allow-battery --plan core --models qwen36 --ks 3 --warmup-min 0.5 --measure-min 1.5 --cooldown-s 5)
echo "=== run A: Ctrl-C during the first live trial"
"$PY" "$K/overnight.py" "${ARGS[@]}" --out "$O" > "$O/runA.out" 2>&1 &
P=$!
until grep -q "mindcraft started" "$O/logs/B-qwen36-K3-on.log" 2>/dev/null || ! kill -0 $P 2>/dev/null; do sleep 1; done
echo "step log shows 'mindcraft started' while running: $(date +%T)"; sleep 20
kill -INT $P; echo "SIGINT sent at $(date +%T)"
wait $P; echo "run A exit code $?"
echo "--- leftovers after run A:"; ps -Ao pid,command | grep validate_run3 | grep -E "/tree|server_work|paper-1" | grep -v grep || echo none
echo "=== run B: --resume, STOP file during its first step"
"$PY" "$K/overnight.py" "${ARGS[@]}" --resume "$O" > "$O/runB.out" 2>&1 &
P=$!
until [ "$(grep -c '### START B-qwen36-K3-on' "$O/kit_log.txt")" -ge 2 ] || ! kill -0 $P 2>/dev/null; do sleep 1; done
touch "$O/STOP"; echo "STOP file created at $(date +%T)"
wait $P; echo "run B exit code $?"
grep -E "^\[.{8}\] (###|signal|  -> |cleanup|  set aside|  will retry)" "$O/kit_log.txt"
ls "$O" | grep -i stop
echo "--- leftovers after run B:"; ps -Ao pid,command | grep validate_run3 | grep -E "/tree|server_work|paper-1" | grep -v grep || echo none
curl -s http://127.0.0.1:18622/stats; echo
kill $MOCK
echo TEST FINISHED
