#!/usr/bin/env bash
# Extracts the Tier 1 snapshot (configuration B) next to these scripts and links node_modules from the live repo.
#   bash prepare_trees.sh            -> latency_scripts/_trees/tier1_snap
# Nothing is deleted; if the folder already exists it is left as it is.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
BENCH="$(cd "$HERE/../../.." && pwd)"
REPO="$BENCH/mindcraft-ce"
SNAP="$BENCH/research/optimization/baseline_post_tier1/src_post_tier1.tgz"
DEST="$HERE/_trees/tier1_snap"
if [ -d "$DEST/src" ]; then echo "already there: $DEST"; else
  mkdir -p "$DEST" && tar xzf "$SNAP" -C "$DEST" && echo "extracted $SNAP -> $DEST"; fi
[ -e "$DEST/node_modules" ] || ln -s "$REPO/node_modules" "$DEST/node_modules"
grep -q '"extended_commands"' "$DEST/settings.js" && echo "ok: $DEST has the extended_commands setting"
