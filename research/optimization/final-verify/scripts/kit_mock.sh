#!/usr/bin/env bash
# final-verify: overnight kit end to end against its mock (no LM Studio), via run_all.sh, core plan at K3, both models, both arms
set -u
node "<BENCH>/research/optimization/overnight/mock/mock_lmstudio.mjs" --port 18622 --log "<SCRATCH>/opt/final-verify/kit_logs/mock_requests.jsonl" --events "<SCRATCH>/opt/final-verify/kit_logs/mock_events.jsonl" > "<SCRATCH>/opt/final-verify/kit_logs/mock_console.log" 2>&1 &
MOCK=$!
trap 'kill $MOCK 2>/dev/null' EXIT
sleep 1
cd "<BENCH>/research/optimization/overnight"
./run_all.sh --mock http://127.0.0.1:18622/v1 --out "<SCRATCH>/opt/final-verify/kit_mock" --plan core --ks 3 --models qwen36,andy42 --arms on,off   --mc-port 25643 --mindserver-port 8643 --server-src "<SCRATCH>/paper_test" --warmup-min 0.5 --measure-min 1.5 --cooldown-s 5 --run-tests
RC=$?
echo "run_all.sh exit code: $RC"
curl -s http://127.0.0.1:18622/stats; echo
exit $RC
