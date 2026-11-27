#!/usr/bin/env bash
# usage: run_renders.sh <model>
m=$1
W="<SCRATCH>/review-bench-config/render"
REPO="<BENCH>/mindcraft-ce"
BASE="<SCRATCH>/verify_base"
PROF="<BENCH>/profiles/$m/agent_01.json"
for v in base off flagoff; do
  tree="$REPO"; [ $v = base ] && tree="$BASE"
  d="$W/cwd_${m}_$v"; mkdir -p "$d"; cd "$d"
  t0=$(date +%s)
  node "$W/render_req.mjs" "$tree" file "$PROF" "$W/req_${m}_$v.json" "$W/${v}_overrides.json" > "$W/log_${m}_$v.txt" 2>&1
  echo "$m $v rc=$? $(($(date +%s)-t0))s"
done
