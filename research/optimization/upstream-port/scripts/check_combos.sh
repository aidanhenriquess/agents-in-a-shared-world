#!/bin/bash
# usage: check_combos.sh <base_tree> <patch_dir> <work_dir> [run_tests]
BASE=$1; P=$2; WORK=$3; RUN=$4
mkdir -p "$WORK"
for combo in "1 2 3 4 5" "1 2" "1 3" "1 4" "1 2 3 4" "5" "1 4 5" "1 2 3 5"; do
  d="$WORK/c_${combo// /}_$(date +%s%N)"
  rsync -a --exclude .git --exclude node_modules "$BASE/" "$d/"
  ln -s "$BASE/node_modules" "$d/node_modules"
  ok=1
  for n in $combo; do
    f=$(ls "$P"/000$n-*.patch)
    (cd "$d" && git apply --check "$f" && git apply "$f") || { ok=0; echo "combo [$combo] FAILED at $n"; break; }
  done
  if [ $ok = 1 ]; then
    if [ -n "$RUN" ]; then
      res=$(cd "$d" && node --test tests/*.test.js 2>&1 | grep -E "^# (pass|fail)" | tr '\n' ' ')
      echo "combo [$combo] applies; tests: $res"
    else
      echo "combo [$combo] applies"
    fi
  fi
done
