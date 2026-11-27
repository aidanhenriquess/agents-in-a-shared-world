#!/usr/bin/env bash
# Phase 5 (the real runs) in checklist order. Nothing is deleted.
#
#   caffeinate -i ./run_phase5.sh main             # A + B for Qwen, swap to Andy, A + B for Andy
#   caffeinate -i ./run_phase5.sh ab <qwen36|andy42>   # one model's A + B (loads it first if needed)
#   caffeinate -i ./run_phase5.sh c <qwen36|andy42>    # Stage C: K = stage_c.k at each stage_c.tick_rates
#   caffeinate -is ./run_phase5.sh overnight [HH:MM]   # unattended night plan (see overnight() below); default end = start + 10 h
#   ./run_phase5.sh load <qwen36|andy42>           # unload all, load that model + embeddings, run both checks
#   ./run_phase5.sh summary                        # analysis/summarize.py
#
# main/ab/c/load stop at the first failed step. overnight logs a failure and moves on, skips any step that
# would end after the deadline, and stops after the current step if a file named STOP exists in this folder.
# Log: results/raw/phase5_logs/<stamp>_<mode>.log, with "### START / DONE / FAILED / SKIPPED <step>" lines
# and a snapshot of the machine (uptime, swap, top CPU users) at the start and end.
set -uo pipefail
cd "$(dirname "$0")"
PY=.venv/bin/python
LMS="$HOME/.lmstudio/bin/lms"
COOLDOWN_S=60
SOFT=0           # 1 = log failed steps and keep going (overnight)
DEADLINE=0       # epoch seconds; 0 = none
FAILED_STEPS=()
mkdir -p results/raw/phase5_logs
STAMP=$(date +%Y%m%d-%H%M%S)
LOG="results/raw/phase5_logs/${STAMP}_${1:-none}${2:+_$2}.log"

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
  if [ "$rc" -ne 0 ]; then
    log "### FAILED $name rc=$rc $(date '+%F %T')"
    [ "$SOFT" = 1 ] || exit "$rc"
    FAILED_STEPS+=("$name"); return "$rc"
  fi
  log "### DONE $name $(date '+%F %T')"
}

# can_run <name> <estimated seconds>: false (and logged) if STOP exists or the step would end after DEADLINE
can_run() {
  if [ -f STOP ]; then log "### SKIPPED $1 (STOP file) $(date '+%F %T')"; return 1; fi
  if [ "$DEADLINE" -gt 0 ] && [ $(( $(date +%s) + $2 )) -gt "$DEADLINE" ]; then
    log "### SKIPPED $1 (would end after $(date -r "$DEADLINE" '+%H:%M')) $(date '+%F %T')"; return 1
  fi
}

snapshot() {
  log "--- machine $(date '+%F %T')"
  { uptime; sysctl vm.swapusage; pmset -g batt | head -1; df -h ~ | tail -1; "$LMS" ps; ps -Ao pcpu,rss,comm -r | head -8; } 2>&1 | tee -a "$LOG"
}

check_model() { [ "$1" = qwen36 ] || [ "$1" = andy42 ] || { log "unknown model '$1'"; exit 64; }; }

load_model() {
  local m=$1 key ident ctx
  key=$(cfg "models.$m.lms_load_key"); ident=$(cfg "models.$m.identifier"); ctx=$(cfg "models.$m.load_context_length")
  step "unload-all" "$LMS" unload --all || return 1
  step "load-$m" "$LMS" load "$key" --identifier "$ident" --context-length "$ctx" --gpu max --parallel 10 -y || return 1
  step "load-embedding" "$LMS" load "$(cfg lmstudio.embedding_model)" -y || return 1
  step "lmstudio_check-$m" "$PY" common/lmstudio_check.py --model "$m" || return 1
  step "preflight-$m" "$PY" setup/preflight.py --model "$m" || return 1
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

# ---------------- overnight ----------------
# Rough durations (s), used only to skip steps that can't finish before the deadline.
EST_B=$(( $(cfg stage_b.warmup_s) + $(cfg stage_b.measure_s) + 300 ))
EST_A_PER_N=$(( $(cfg stage_a.warmup_s) + $(cfg stage_a.measure_s) + $(cfg stage_a.drain_s) + 60 ))
EST_LOAD=300
LOADED=""   # model the overnight plan last loaded successfully ("" = load failed)

o_load() {  # o_load <model> <seconds the next step needs>: make <model> the loaded one; false if that failed or was skipped
  if [ "$LOADED" = "$1" ]; then return 0; fi
  can_run "load-$1" $(( EST_LOAD + $2 )) || return 1
  if ensure_loaded "$1"; then LOADED=$1; else LOADED=""; log "### $1 did not load; skipping this step"; return 1; fi
}

still_loaded() {  # after a failed step: if LM Studio dropped the model, forget it so the next step reloads
  "$LMS" ps | grep -q "^$(cfg "models.$1.identifier") " || { log "### $1 is no longer loaded in LM Studio"; LOADED=""; }
}

health() { "$PY" common/run_health.py "$@"; }  # 0 = finished with a model throughout, 1 = model died mid-run, 2 = unfinished/missing

set_aside() {  # set_aside <stageA|stageB> <run folder> <reason>: move a run the summary must not count
  local dst; dst="results/raw/_interrupted/$1/$2__$3_$(date +%Y%m%d-%H%M%S)"
  mkdir -p "results/raw/_interrupted/$1" && mv "results/raw/$1/$2" "$dst" && log "### set aside results/raw/$1/$2 -> $dst"
}

# o_b / o_a skip runs that already finished cleanly, so `overnight` can be restarted and picks up where it left off.
# After each run they check that LM Studio had the model the whole time (2026-11-10: the MLX engine crashed mid-run
# and the run still said "ok"); if not, the run is set aside and redone once.
o_b() {  # o_b <model> <k> [tick] [label] [retries left]
  local m=$1 k=$2 tick=${3:-20} label=${4:-} retry=${5:-1} name dir args hl hrc
  name="B-$m-K$k"; dir="${m}_K$k"; args=(--model "$m" --k "$k")
  if [ "$tick" != 20 ]; then name="C-$m-tick$tick"; dir="${dir}_tick$tick"; args+=(--tick-rate "$tick"); fi
  if [ -n "$label" ]; then name="$name-$label"; dir="${dir}_$label"; args+=(--label "$label"); fi
  if [ -d "results/raw/stageB/$dir" ]; then
    if health "results/raw/stageB/$dir" >/dev/null; then log "### SKIPPED $name (already done: results/raw/stageB/$dir)"; return 0; fi
    set_aside stageB "$dir" unfinished
  fi
  can_run "$name" $(( COOLDOWN_S + EST_B )) || return 1
  o_load "$m" $(( COOLDOWN_S + EST_B )) || { log "### SKIPPED $name ($m not loaded)"; return 1; }
  sleep "$COOLDOWN_S"
  if ! step "$name" "$PY" stage_b/run_stage_b.py "${args[@]}"; then
    still_loaded "$m"
    if [ -z "$LOADED" ] && [ "$retry" -gt 0 ]; then log "### retrying $name once (model was gone)"; o_b "$m" "$k" "$tick" "$label" 0; return; fi
    return 1
  fi
  hl=$(health "results/raw/stageB/$dir"); hrc=$?
  log "$hl"
  if [ "$hrc" -ne 0 ]; then
    set_aside stageB "$dir" model_died
    still_loaded "$m"
    if [ "$retry" -gt 0 ]; then log "### retrying $name once"; o_b "$m" "$k" "$tick" "$label" 0; return; fi
    FAILED_STEPS+=("$name(model died twice)"); return 1
  fi
}

o_a() {  # o_a <model> <label> [retries left]: runs only the N values that don't have a clean run yet
  local m=$1 label=$2 retry=${3:-1} ns="" n d hl hrc bad=0
  for n in $(cfg stage_a.n_values); do
    d="${m}_N${n}_$label"
    if [ -d "results/raw/stageA/$d" ]; then
      health "results/raw/stageA/$d" >/dev/null && continue
      set_aside stageA "$d" unfinished
    fi
    ns="$ns $n"
  done
  [ -n "$ns" ] || { log "### SKIPPED A-$m-$label (already done)"; return 0; }
  local est=$(( $(echo $ns | wc -w) * EST_A_PER_N + 120 ))
  can_run "A-$m-$label" $(( COOLDOWN_S + est )) || return 1
  o_load "$m" $(( COOLDOWN_S + est )) || { log "### SKIPPED A-$m-$label ($m not loaded)"; return 1; }
  sleep "$COOLDOWN_S"
  # shellcheck disable=SC2086  # $ns is a space-separated list of N values
  step "A-$m-$label" "$PY" stage_a/bench_llm.py --model "$m" --label "$label" --n $ns || still_loaded "$m"
  for n in $ns; do
    d="${m}_N${n}_$label"
    hl=$(health "results/raw/stageA/$d"); hrc=$?
    log "$hl"
    if [ "$hrc" -ne 0 ]; then bad=1; [ -d "results/raw/stageA/$d" ] && set_aside stageA "$d" model_died; fi
  done
  [ "$bad" = 0 ] && return 0
  still_loaded "$m"
  if [ "$retry" -gt 0 ]; then log "### retrying the A-$m-$label runs that failed, once"; o_a "$m" "$label" 0; return; fi
  FAILED_STEPS+=("A-$m-$label(model died twice)"); return 1
}

faster_at_k10() {  # model with more decisions/agent/h at K=10 (normal tick), from results/summary.csv; qwen36 if unknown
  "$PY" - <<'EOF'
import csv, statistics
d = {}
try:
    for r in csv.DictReader(open("results/summary.csv")):
        if r["stage"] == "B" and r["agents"] == "10" and r["decisions_per_agent_hour"]:
            d.setdefault(r["model"], []).append(float(r["decisions_per_agent_hour"]))
except FileNotFoundError:
    pass
m = {k: statistics.mean(v) for k, v in d.items()}
print(max(m, key=m.get) if len(m) == 2 else "qwen36", " ".join(f"{k}={v:.1f}" for k, v in sorted(m.items())))
EOF
}

overnight() {
  SOFT=1
  local start; start=$(date +%s)
  if [ -n "${1:-}" ]; then
    DEADLINE=$(date -j -f "%Y-%m-%d %H:%M" "$(date +%F) $1" +%s) || { log "bad time '$1' (use HH:MM)"; exit 64; }
    [ "$DEADLINE" -le "$start" ] && DEADLINE=$(( DEADLINE + 86400 ))
  else
    DEADLINE=$(( start + 36000 ))
  fi
  log "### overnight plan, last step must end by $(date -r "$DEADLINE" '+%a %H:%M'); touch ./STOP to stop after the current step"
  LOADED=$("$LMS" ps | awk '$1=="bench-andy42"{print "andy42"} $1=="bench-qwen36"{print "qwen36"}' | head -1)

  # Each o_b / o_a loads its model first if needed, so the order below sets the number of model swaps (3).
  # 1. finish the spec: Andy K10 (redo of the paused run), plus K=1 while Andy is loaded
  o_b andy42 10
  o_b andy42 1
  step "summary-checkpoint-1" "$PY" analysis/summarize.py
  local fast vals; read -r fast vals <<<"$(faster_at_k10)"
  log "### Stage C model: $fast (decisions/agent/h at K=10: ${vals:-n/a})"
  # 2. Stage C on the faster model, and Qwen K=1
  if [ "$fast" = andy42 ]; then for r in $(cfg stage_c.tick_rates); do o_b andy42 "$(cfg stage_c.k)" "$r"; done; fi
  if [ "$fast" = qwen36 ]; then for r in $(cfg stage_c.tick_rates); do o_b qwen36 "$(cfg stage_c.k)" "$r"; done; fi
  o_b qwen36 1
  step "summary-checkpoint-2" "$PY" analysis/summarize.py
  # 3. a second run of every Stage B setup (run-to-run spread), Qwen first since it is loaded
  for k in $(cfg stage_b.k_values); do o_b qwen36 "$k" 20 rep2; done
  for k in $(cfg stage_b.k_values); do o_b andy42 "$k" 20 rep2; done
  step "summary-checkpoint-3" "$PY" analysis/summarize.py
  # 4. a second Stage A pass per model, if time is left
  o_a andy42 rep2
  o_a qwen36 rep2

  if [ -f STOP ]; then mv STOP "results/raw/phase5_logs/${STAMP}_STOP.used"; log "(STOP file moved to results/raw/phase5_logs/)"; fi
  log "### overnight failed steps: ${FAILED_STEPS[*]:-none}"
}

snapshot
case "${1:-}" in
  main)      ab qwen36; sleep "$COOLDOWN_S"; ab andy42 ;;
  ab)        check_model "${2:-}"; ab "$2" ;;
  c)         check_model "${2:-}"; stage_c "$2" ;;
  load)      check_model "${2:-}"; load_model "$2" ;;
  overnight) overnight "${2:-}" ;;
  summary)   step "summary" "$PY" analysis/summarize.py ;;
  *)         sed -n '2,14p' "$0"; exit 64 ;;
esac
[ "${1:-}" = overnight ] && { SOFT=1; step "summary" "$PY" analysis/summarize.py; }
snapshot
log "### ALL DONE ($*) $(date '+%F %T')"
