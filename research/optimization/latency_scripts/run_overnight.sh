#!/usr/bin/env bash
# Overnight latency matrix for the model that is currently loaded in LM Studio (load it first, see PRE_RUN_CHECKLIST.md).
#   bash run_overnight.sh <qwen36|andy42> <outRoot> [minutes=25]
# Env overrides: LMS_URL (default http://127.0.0.1:1234/v1), K_VALUES (default "1 10"), WARMUP_MIN (default 5),
#   ROUNDS (probe rounds, default 3), A_ROOT / B_ROOT / C_ROOT (repo roots), CONFIGS (default "A B C").
#   A = pre-Tier-1 tree, flag off (falls back to the live repo with the flag off, which must be byte-identical)
#   B = Tier 1 snapshot, flag on (run prepare_trees.sh once first)
#   C = live (optimized) repo, flag on
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
BENCH="$(cd "$HERE/../../.." && pwd)"
MODEL="${1:?model key: qwen36 or andy42}"; OUT="${2:?output root}"; MIN="${3:-25}"
URL="${LMS_URL:-http://127.0.0.1:1234/v1}"; KS="${K_VALUES:-1 10}"; WARM="${WARMUP_MIN:-5}"; ROUNDS="${ROUNDS:-3}"
SCRATCH_BASE="<SCRATCH>/verify_base"
A_ROOT="${A_ROOT:-$SCRATCH_BASE}"; [ -d "$A_ROOT/src" ] || A_ROOT="$BENCH/mindcraft-ce"
B_ROOT="${B_ROOT:-$HERE/_trees/tier1_snap}"; C_ROOT="${C_ROOT:-$BENCH/mindcraft-ce}"
PROFILES="$BENCH/profiles/$MODEL"; IDENT="bench-$MODEL"
mkdir -p "$OUT"
root_of() { case "$1" in A) echo "$A_ROOT";; B) echo "$B_ROOT";; C) echo "$C_ROOT";; esac; }
flag_of() { case "$1" in A) echo false;; *) echo true;; esac; }
echo "model $MODEL ($IDENT) at $URL; A=$A_ROOT B=$B_ROOT C=$C_ROOT; k in [$KS]; ${MIN} min (+${WARM} warm-up counted inside)"
for c in ${CONFIGS:-A B C}; do
  [ -d "$(root_of $c)/src" ] || { echo "skip $c: no repo at $(root_of $c)"; continue; }
  node "$HERE/prefix_probe.mjs" --repo "$(root_of $c)" --extended "$(flag_of $c)" --profile "$PROFILES/agent_01.json" \
    --url "$URL" --model "$IDENT" --rounds "$ROUNDS" --concurrent 10 --out "$OUT/probe_${MODEL}_$c.json" 2>&1 \
    | grep -v -E '^(Example|selected examples|Copy profile|Examples initialized|keys.json)' | tee "$OUT/probe_${MODEL}_$c.txt"
done
for k in $KS; do
  for c in ${CONFIGS:-A B C}; do
    [ -d "$(root_of $c)/src" ] || continue
    d="$OUT/sim_${MODEL}_${c}_k$k"
    node "$HERE/sim_agents.mjs" --repo "$(root_of $c)" --extended "$(flag_of $c)" --profiles "$PROFILES" --agents "$k" \
      --minutes "$MIN" --warmup-min "$WARM" --url "$URL" --model "$IDENT" --out "$d" > "$d.out" 2>&1
    tail -2 "$d.out"
    python3 "$HERE/lms_log_cache.py" "$d" | tee "$d.lms_cache.txt"
    sleep 30
  done
done
python3 "$HERE/summarize_sim.py" "$OUT"/sim_"$MODEL"_*_k*/ --json "$OUT/summary_$MODEL.json" | tee "$OUT/summary_$MODEL.txt"
