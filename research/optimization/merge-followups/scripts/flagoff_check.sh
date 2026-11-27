#!/bin/bash
# usage: flagoff_check.sh <tag>   -- compares REPO flag-off output to verify_base
SP=<SCRATCH>
B="<BENCH>"
REPO="$B/mindcraft-ce"; BASE=$SP/verify_base; OUT=$SP/opt/merge-followups/flagoff/$1; mkdir -p "$OUT"; cd "$OUT"
rc=0
node $SP/dump_docs.mjs "$REPO" "$OUT/docs_now.json" > "$OUT/dump.log" 2>&1
cmp "$OUT/docs_now.json" $SP/docs_base.json && echo "docs: identical" || { echo "docs: DIFFER"; rc=1; }
for m in qwen36 andy42; do
  node $SP/opt/bias-removal/render_prompt.mjs "$REPO" false "$B/profiles/$m/agent_01.json" "$OUT/now_off_$m.json" > "$OUT/now_off_$m.log" 2>&1
  node $SP/opt/bias-removal/render_prompt.mjs "$BASE" false "$B/profiles/$m/agent_01.json" "$OUT/base_off_$m.json" > "$OUT/base_off_$m.log" 2>&1
  cmp "$OUT/now_off_$m.json" "$OUT/base_off_$m.json" && echo "render $m: identical ($(wc -c < "$OUT/now_off_$m.json") bytes)" || { echo "render $m: DIFFER"; rc=1; }
done
node "$B/research/optimization/token_tools/prompt_diet/state_cmp.mjs" "$REPO" false > "$OUT/state_now_off.json" 2>/dev/null
node "$B/research/optimization/token_tools/prompt_diet/state_cmp.mjs" "$BASE" false > "$OUT/state_base_off.json" 2>/dev/null
cmp "$OUT/state_now_off.json" "$OUT/state_base_off.json" && echo "stats/nearbyBlocks: identical" || { echo "stats/nearbyBlocks: DIFFER"; rc=1; }
node "$B/research/optimization/token_tools/prompt_diet/state_cmp.mjs" "$REPO" true > "$OUT/state_now_on.json" 2>/dev/null
# flag on: the full prompt render, compared by the caller with the render before this run
for m in qwen36 andy42; do
  node $SP/opt/bias-removal/render_prompt.mjs "$REPO" true "$B/profiles/$m/agent_01.json" "$OUT/now_on_$m.json" > "$OUT/now_on_$m.log" 2>&1
done
exit $rc
