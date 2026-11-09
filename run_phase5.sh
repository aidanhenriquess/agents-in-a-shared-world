#!/usr/bin/env bash
# Phase 5 (the real runs) in checklist order. Stops at the first step that fails. Nothing is deleted.
#
#   caffeinate -i ./run_phase5.sh main             # A + B for Qwen, swap to Andy, A + B for Andy
#   caffeinate -i ./run_phase5.sh ab <qwen36|andy42>   # one model's A + B (loads it first if needed)
#   caffeinate -i ./run_phase5.sh c <qwen36|andy42>    # Stage C: K = stage_c.k at each stage_c.tick_rates
#   ./run_phase5.sh load <qwen36|andy42>           # unload all, load that model + embeddings, run both checks
#   ./run_phase5.sh summary                        # analysis/summarize.py
#
# Log: results/raw/phase5_logs/<stamp>_<mode>.log, with "### START / DONE / FAILED <step>" lines
# and a snapshot of the machine (uptime, swap, top CPU users) at the start.
set -uo pipefail
cd "$(dirname "$0")"
PY=.venv/bin/python
LMS="$HOME/.lmstudio/bin/lms"
COOLDOWN_S=60
mkdir -p results/raw/phase5_logs
LOG="results/raw/phase5_logs/$(date +%Y%m%d-%H%M%S)_${1:-none}${2:+_$2}.log"

log() { echo "$*" | tee -a "$LOG"; }

cfg() {  # cfg a.b.c -> value from bench.config.json (lists space-separated)
  "$PY" -c 'import json, sys
v = json.load(open("bench.config.json"))
for k in sys.argv[1].split("."): v = v[k]
print(" ".join(map(str, v)) if isinstance(v, list) else v)' "$1"
}

step() {  # step <name> <command...>
  local name=$1; shift
  log "### START $name $(date '+%F %T')"
  "$@" 2>&1 | tee -a "$LOG"
  local rc=${PIPESTATUS[0]}
  if [ "$rc" -ne 0 ]; then log "### FAILED $name rc=$rc $(date '+%F %T')"; exit "$rc"; fi
  log "### DONE $name $(date '+%F %T')"
}

snapshot() {
  log "--- machine $(date '+%F %T')"
  { uptime; sysctl vm.swapusage; pmset -g batt | head -1; df -h ~ | tail -1; "$LMS" ps; ps -Ao pcpu,rss,comm -r | head -8; } 2>&1 | tee -a "$LOG"
}

check_model() { [ "$1" = qwen36 ] || [ "$1" = andy42 ] || { log "unknown model '$1'"; exit 64; }; }

load_model() {
  local m=$1 key ident ctx
  key=$(cfg "models.$m.lms_load_key"); ident=$(cfg "models.$m.identifier"); ctx=$(cfg "models.$m.load_context_length")
  step "unload-all" "$LMS" unload --all
  step "load-$m" "$LMS" load "$key" --identifier "$ident" --context-length "$ctx" --gpu max --parallel 10 -y
  step "load-embedding" "$LMS" load "$(cfg lmstudio.embedding_model)" -y
  step "lmstudio_check-$m" "$PY" common/lmstudio_check.py --model "$m"
  step "preflight-$m" "$PY" setup/preflight.py --model "$m"
}

ensure_loaded() {  # load only if this model's identifier isn't already loaded
  local ident; ident=$(cfg "models.$1.identifier")
  if "$LMS" ps | grep -q "^$ident "; then log "$ident already loaded"; else load_model "$1"; fi
}

ab() {
  ensure_loaded "$1"
  step "A-$1" "$PY" stage_a/bench_llm.py --model "$1"
  for k in $(cfg stage_b.k_values); do
    sleep "$COOLDOWN_S"
    step "B-$1-K$k" "$PY" stage_b/run_stage_b.py --model "$1" --k "$k"
  done
}

stage_c() {
  ensure_loaded "$1"
  for r in $(cfg stage_c.tick_rates); do
    sleep "$COOLDOWN_S"
    step "C-$1-tick$r" "$PY" stage_b/run_stage_b.py --model "$1" --k "$(cfg stage_c.k)" --tick-rate "$r"
  done
}

snapshot
case "${1:-}" in
  main)    ab qwen36; sleep "$COOLDOWN_S"; ab andy42 ;;
  ab)      check_model "${2:-}"; ab "$2" ;;
  c)       check_model "${2:-}"; stage_c "$2" ;;
  load)    check_model "${2:-}"; load_model "$2" ;;
  summary) step "summary" "$PY" analysis/summarize.py ;;
  *)       sed -n '2,12p' "$0"; exit 64 ;;
esac
snapshot
log "### ALL DONE ($*) $(date '+%F %T')"
