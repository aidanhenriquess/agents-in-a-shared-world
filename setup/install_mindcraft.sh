#!/usr/bin/env bash
# Rebuild the experiment's Mindcraft-CE: clone upstream at the pinned commit, apply the patches, npm ci.
#   upstream mindcraft.commit (0cbe67b)
#   + mindcraft.patch          mindcraft_patch/bench_hooks.patch  (the original JSONL logging hooks)
#   + mindcraft.extra_patches  mindcraft_patch/experiment.patch   (every other change used in the study)
# The result is checked against mindcraft_patch/experiment.patch.json: its git tree hash must equal the tree of the
# experiment's Mindcraft commit (and the content hash that runs record as code.worktree.sha256_16 is printed).
# Network: git clone (~55 MB) + npm ci (several hundred MB of node_modules; builds native modules).
# Never deletes anything: aborts if mindcraft-ce/ already exists in an unexpected state.
#
# Overrides (environment), e.g. for an offline test:
#   MINDCRAFT_REPO=file:///path/to/a/mindcraft-ce   clone from there instead of the configured GitHub URL
#   MINDCRAFT_DIR=/some/new/folder                  install there instead of bench.config's mindcraft.dir
#   SKIP_NPM_CI=1                                   skip npm ci (the tree check and syntax check still run)
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$(pwd)"

read_cfg() { python3 -c "import json;c=json.load(open('bench.config.json'));print(c['mindcraft']['$1'])"; }
REPO="${MINDCRAFT_REPO:-$(read_cfg repo)}"; BRANCH="$(read_cfg branch)"; COMMIT="$(read_cfg commit)"
DIR="${MINDCRAFT_DIR:-$(read_cfg dir)}"; PATCH="$(read_cfg patch)"
NODE_MIN="$(read_cfg node_min)"
# patch + extra_patches, in order (one per line)
EXTRA_PATCHES=()
while IFS= read -r p; do [ -n "$p" ] && EXTRA_PATCHES+=("$p"); done < <(python3 -c \
  "import json;c=json.load(open('bench.config.json'));print('\n'.join(c['mindcraft'].get('extra_patches') or []))")
PATCHES=("$PATCH" ${EXTRA_PATCHES[@]+"${EXTRA_PATCHES[@]}"})
for p in "${PATCHES[@]}"; do [ -f "$ROOT/$p" ] || { echo "✗ missing $p"; exit 1; }; done

# Node version check (repo asks for Node 22, >= 22.13)
NODE_V="$(node -v 2>/dev/null | sed 's/^v//' || true)"
python3 - "$NODE_V" "$NODE_MIN" <<'PY' || { echo "✗ Node $NODE_V is too old/missing (need >= $NODE_MIN, Node 22 LTS). Try: nvm install 22 && nvm use 22"; exit 1; }
import sys, re
t = lambda v: tuple(int(x) for x in re.findall(r"\d+", v)[:3]) if v else (0,)
have, need = t(sys.argv[1]), t(sys.argv[2])
sys.exit(0 if have >= need and have[0] == 22 else 1)
PY
echo "✓ node v$NODE_V"

if [ -d "$DIR" ]; then
  HEAD="$(git -C "$DIR" rev-parse HEAD 2>/dev/null || echo none)"
  if [ "$HEAD" != "$COMMIT" ]; then
    echo "✗ $DIR exists but is at $HEAD (expected $COMMIT). Move it aside yourself; this script will not delete it."; exit 1
  fi
  echo "✓ $DIR already at pinned commit"
else
  git clone --branch "$BRANCH" "$REPO" "$DIR"
  git -C "$DIR" checkout --detach "$COMMIT"
fi

# The tree that COMMIT + all patches must give, computed from the patches alone with a separate index file in
# $DIR/.git (the checkout's own index and HEAD are not touched).
IDX="$(git -C "$DIR" rev-parse --absolute-git-dir)/bench_patches_check.index"
gi() { GIT_INDEX_FILE="$IDX" git -C "$DIR" -c core.autocrlf=false "$@"; }
gi read-tree "$COMMIT"
for p in "${PATCHES[@]}"; do gi apply --cached --whitespace=nowarn "$ROOT/$p"; done
WANT_TREE="$(gi write-tree)"

# Apply each patch once (idempotent: skip if the whole stack, or that patch, is already applied)
if gi diff --quiet 2>/dev/null; then
  echo "✓ all ${#PATCHES[@]} patches already applied"
else
  for p in "${PATCHES[@]}"; do
    if git -C "$DIR" apply --reverse --check "$ROOT/$p" 2>/dev/null; then
      echo "✓ $p already applied"
    else
      git -C "$DIR" apply --check --whitespace=nowarn "$ROOT/$p"
      git -C "$DIR" apply --whitespace=nowarn "$ROOT/$p"
      echo "✓ $p applied"
    fi
  done
fi

# Check: every file of COMMIT + patches is on disk as the patches say, and the tree is the experiment's tree
if ! gi diff --quiet; then
  echo "✗ $DIR differs from $COMMIT + patches in these files:"; gi diff --stat | tail -20; exit 1
fi
echo "✓ tree $WANT_TREE = $(git -C "$DIR" rev-parse --short "$COMMIT") + ${PATCHES[*]}"
for p in ${EXTRA_PATCHES[@]+"${EXTRA_PATCHES[@]}"}; do
  [ -f "$ROOT/$p.json" ] || { echo "  (no $p.json: tree not compared)"; continue; }
  python3 - "$ROOT/$p" "$ROOT/$p.json" "$WANT_TREE" "$DIR" "$ROOT" <<'PY' || exit 1
import hashlib, json, sys
from pathlib import Path
patch, meta_p, tree, d, root = sys.argv[1:]
m = json.loads(Path(meta_p).read_text())
name = Path(meta_p).name
if hashlib.sha256(Path(patch).read_bytes()).hexdigest() != m.get("patch_sha256"):
    sys.exit(f"✗ {Path(patch).name} does not match {name} (patch_sha256): regenerate both with "
             f"tools/make_mindcraft_patch.py")
if tree != m.get("mindcraft_head_tree"):
    sys.exit(f"✗ tree {tree} != {name} mindcraft_head_tree {m.get('mindcraft_head_tree')}")
print(f"✓ identical to the experiment's Mindcraft tree ({name}: {m.get('mindcraft_branch')} "
      f"{str(m.get('mindcraft_head_commit'))[:7]}, tree {tree[:12]})")
sys.path.insert(0, str(Path(root) / "common"))
import conditions
wt = conditions.tree_hash(Path(d), conditions.CODE_PATHS)
want = m.get("worktree_sha256_16")
print(f"  code.worktree.sha256_16 {wt['sha256_16']} ({wt['n_files']} files)"
      + ("" if wt["sha256_16"] == want else f"; expected {want}: extra untracked files under src/, profiles/ ...?"))
PY
done

# Install dependencies exactly as locked (postinstall runs patch-package for mineflayer etc.)
if [ "${SKIP_NPM_CI:-0}" = 1 ]; then
  echo "! npm ci skipped (SKIP_NPM_CI=1)"
else
  ( cd "$DIR" && npm ci )
fi

# Syntax-check patched files
for f in src/bench/bench_log.js src/models/lmstudio.js src/models/prompter.js src/agent/agent.js \
         src/agent/self_prompter.js src/agent/action_manager.js src/agent/modes.js src/process/agent_process.js; do
  node --check "$DIR/$f"
done
echo "✓ Mindcraft-CE ready at $DIR ($(git -C "$DIR" rev-parse --short HEAD) + ${#PATCHES[@]} patches)"
