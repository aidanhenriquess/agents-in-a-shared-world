#!/usr/bin/env bash
# Local-model kit pass on the final code (no API model): qwen36 and andy42, K2, ON and OFF, mock LLM on 18626,
# Paper 25626, MindServer 8626 (same shape as part1/verify-part1/scripts/kit_mock_verify.sh).
OUT=<SCRATCH>/opt/haiku-kit/local_core_final
node "<BENCH>/research/optimization/overnight/mock/mock_lmstudio.mjs" --port 18626 --events $OUT/mock_events.jsonl > $OUT/mock_console.log 2>&1 &
M=$!; trap 'kill $M 2>/dev/null' EXIT; sleep 1
"<BENCH>/research/optimization/overnight/../../../.venv/bin/python" "<BENCH>/research/optimization/overnight/overnight.py" --mock http://127.0.0.1:18626/v1 --out $OUT --mc-port 25626   --mindserver-port 8626 --server-src <SCRATCH>/review-bench-config/paper_src --allow-battery --plan core   --models qwen36,andy42 --ks 2 --warmup-min 0.3 --measure-min 1.2 --cooldown-s 5
echo "overnight.py exit code: $?"
curl -s http://127.0.0.1:18626/stats; echo
