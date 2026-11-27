#!/usr/bin/env bash
W="<SCRATCH>/review-bench-config/render"; REPO="<BENCH>/mindcraft-ce"
for m in qwen36 andy42; do d="$W/cwd_${m}_off2"; mkdir -p "$d"; cd "$d"; node "$W/render_req.mjs" "$REPO" file "<BENCH>/profiles/$m/agent_01.json" "$W/req_${m}_off2.json" "$W/off2_overrides.json" > "$W/log_${m}_off2.txt" 2>&1; echo "$m off2 rc=$?"; done
