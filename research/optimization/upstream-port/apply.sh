#!/bin/bash
# Applies the upstream-port patch series to the mindcraft-ce working tree (REPO).
# Run it only after the main optimization run has finished editing REPO.
#
# usage: apply.sh [--check] [--only 1,2,3,4,5] [REPO]
#   --check   only report whether each patch would apply; change nothing
#   --only    apply a subset (patch 1 is needed by 2, 3 and 4; 5 stands alone)
#   REPO      defaults to the bench's mindcraft-ce folder
#
# It uses `git apply` without --index: files change, git's index and history do not. Nothing is deleted.
# After applying it runs the full test suite (node --test tests/*.test.js).
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
CHECK_ONLY=0
ONLY="1,2,3,4,5"
REPO="<BENCH>/mindcraft-ce"
while [ $# -gt 0 ]; do
  case "$1" in
    --check) CHECK_ONLY=1; shift ;;
    --only) ONLY="$2"; shift 2 ;;
    *) REPO="$1"; shift ;;
  esac
done
cd "$REPO"

echo "== Files the patches were made against (sha256 at build time)"
if shasum -a 256 -c "$HERE/base_manifest.sha256" --quiet 2>/dev/null; then
  echo "all unchanged"
else
  echo "Some files changed since the patches were made (listed above). git apply --check below decides whether they still apply."
fi
for f in src/utils/upstream_fixes.js src/agent/progress.js tests/upstream_corner_fix.test.js \
         tests/upstream_path_search.test.js tests/upstream_text_and_crash_fixes.test.js tests/upstream_unstuck_progress.test.js; do
  if [ -e "$f" ]; then echo "already exists: $f (was this series applied before?)"; fi
done

PATCHES=()
IFS=',' read -ra NUMS <<< "$ONLY"
for n in "${NUMS[@]}"; do
  PATCHES+=("$(ls "$HERE"/000"$n"-*.patch)")
done

echo "== git apply --check, in order"
# Each later patch is checked on top of the earlier ones, so check them in a scratch copy of the touched files
# (the files listed in base_manifest.sha256; the other files the patches add are new).
TMP="$(mktemp -d "${TMPDIR:-/tmp}/upstream-port-check.XXXXXX")"
awk '{ $1=""; sub(/^ +/, ""); print }' "$HERE/base_manifest.sha256" | while IFS= read -r f; do
  mkdir -p "$TMP/$(dirname "$f")"; cp "$f" "$TMP/$f"
done
for p in "${PATCHES[@]}"; do
  if (cd "$TMP" && git apply --check "$p" && git apply "$p"); then echo "ok   $(basename "$p")"; else echo "FAIL $(basename "$p")"; echo "Nothing was changed in REPO."; exit 1; fi
done
echo "(scratch copy used for the check: $TMP)"

if [ "$CHECK_ONLY" = 1 ]; then echo "--check: REPO not changed."; exit 0; fi

echo "== Applying to $REPO"
for p in "${PATCHES[@]}"; do
  git apply "$p"
  echo "applied $(basename "$p")"
done

echo "== Tests"
node --test tests/*.test.js 2>&1 | grep -E "^# (tests|pass|fail)|^not ok" || true
