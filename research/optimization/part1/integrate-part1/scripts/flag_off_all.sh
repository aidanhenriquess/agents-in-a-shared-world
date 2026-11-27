#!/usr/bin/env bash
# Flag-off identity, integrator Part 1: every render of the current REPO with extended_commands false (or absent) and no
# Part 1 key set must be byte-identical to the pre-Tier-1 tree (verify_base == research/optimization/baseline_pre_tier1/tree).
#   bash flag_off_all.sh <outDir>
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
OUT="${1:?outDir}"; mkdir -p "$OUT/cwd"
SP=<SCRATCH>
BASE=$SP/verify_base
BENCH="<BENCH>"
REPO="$BENCH/mindcraft-ce"
R="$BENCH/research/optimization"
PRECFG="$R/baseline_pre_part1/bench.config.pre_part1.json"
LOG="$OUT/summary.txt"; : > "$LOG"
cd "$OUT/cwd"
quiet() { "$@" > /dev/null 2>>"$OUT/stderr.txt"; }

# 0. the baseline tree is still the durable copy
if diff -rq "$BASE/src" "$R/baseline_pre_tier1/tree/src" >/dev/null && diff -rq "$BASE/profiles" "$R/baseline_pre_tier1/tree/profiles" >/dev/null \
   && cmp -s "$BASE/settings.js" "$R/baseline_pre_tier1/tree/settings.js"; then echo "verify_base == baseline_pre_tier1/tree: yes" >> "$LOG";
else echo "verify_base == baseline_pre_tier1/tree: NO" >> "$LOG"; fi

# 1. command docs, skill docs, sample parses
quiet node "$R/baseline_pre_tier1/dump_docs.mjs" "$REPO" "$OUT/docs_repo.json"
quiet node "$R/baseline_pre_tier1/dump_docs.mjs" "$BASE" "$OUT/docs_base_now.json"
cmp -s "$OUT/docs_repo.json" "$R/baseline_pre_tier1/docs_base.json" && echo "docs (dump_docs.mjs) REPO vs docs_base.json: identical" >> "$LOG" || echo "docs REPO vs docs_base.json: DIFFERENT" >> "$LOG"
cmp -s "$OUT/docs_base_now.json" "$R/baseline_pre_tier1/docs_base.json" && echo "docs verify_base vs docs_base.json: identical" >> "$LOG" || echo "docs verify_base vs docs_base.json: DIFFERENT" >> "$LOG"

for model in qwen36 andy42; do
  P="$BENCH/profiles/$model/agent_01.json"
  # 2. whole request bodies (24 requests: conversing at 12 history lengths incl. memory summaries, bot_responder)
  BENCH_CFG="$PRECFG" quiet node "$HERE/render_req.mjs" "$BASE" false "$P" "$OUT/req_base_${model}.json"
  for ext in false absent; do
    BENCH_CFG="$PRECFG" quiet node "$HERE/render_req.mjs" "$REPO" $ext "$P" "$OUT/req_repo_${model}_${ext}.json"
    echo "request bodies (pre-Part-1 bench config) $(python3 "$HERE/cmp_render.py" "$OUT/req_base_${model}.json" "$OUT/req_repo_${model}_${ext}.json")" >> "$LOG"
  done
  # current bench.config.json (craft_fix true, Q41) with extended_commands false
  quiet node "$HERE/render_req.mjs" "$REPO" false "$P" "$OUT/req_repo_${model}_benchcfg_now_false.json"
  echo "request bodies (current bench config, craft_fix true) $(python3 "$HERE/cmp_render.py" "$OUT/req_base_${model}.json" "$OUT/req_repo_${model}_benchcfg_now_false.json")" >> "$LOG"
  # 3. full prompts: token_tools scenarios + memory/bot_responder/coding, captured pair and word-overlap selection
  for ex in pair select; do
    quiet node "$HERE/render_full.mjs" "$BASE" off $model "$OUT/full_base_${model}_${ex}.json" $ex
    quiet node "$HERE/render_full.mjs" "$REPO" off $model "$OUT/full_repo_${model}_${ex}.json" $ex
    python3 - "$OUT/full_base_${model}_${ex}.json" "$OUT/full_repo_${model}_${ex}.json" "full prompts $model $ex" >> "$LOG" <<'EOF'
import json, sys
a, b = (json.load(open(f)) for f in sys.argv[1:3])
for o in (a, b): o.pop('root', None)
print(f"{sys.argv[3]}: {'identical' if json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True) else 'DIFFERENT'} ({len(json.dumps(a))} chars)")
EOF
  done
  # 4. bias-removal render (5 histories + docs)
  quiet node "$HERE/render_prompt.mjs" "$BASE" false "$P" "$OUT/rp_base_${model}.json"
  quiet node "$HERE/render_prompt.mjs" "$REPO" false "$P" "$OUT/rp_repo_${model}.json"
  cmp -s "$OUT/rp_base_${model}.json" "$OUT/rp_repo_${model}.json" && echo "render_prompt $model: identical ($(wc -c < "$OUT/rp_repo_${model}.json") bytes)" >> "$LOG" || echo "render_prompt $model: DIFFERENT" >> "$LOG"
  # 5. real Stage B histories (measure-tokens scenario A: K1 and K10 windows, consecutive-call pairs, summaries)
  for k in K1 K10; do
    SC="$SP/opt/measure-tokens/scen_${model}_A_${k}.json"
    quiet node "$HERE/render_abc.mjs" "$BASE" off $model "$SC" "$OUT/abc_base_${model}_${k}.json"
    quiet node "$HERE/render_abc.mjs" "$REPO" off $model "$SC" "$OUT/abc_repo_${model}_${k}.json"
    python3 - "$OUT/abc_base_${model}_${k}.json" "$OUT/abc_repo_${model}_${k}.json" "real histories $model $k" >> "$LOG" <<'EOF'
import json, sys
a, b = (json.load(open(f)) for f in sys.argv[1:3])
for o in (a, b): o.pop('root', None)
n = len(a['results']) + sum(1 for r in a['results'].values() if 'next' in r)
print(f"{sys.argv[3]}: {'identical' if json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True) else 'DIFFERENT'} ({n} conversing prompts + mem 5/10/20 + bot_responder + coding)")
EOF
  done
done
cat "$LOG"
