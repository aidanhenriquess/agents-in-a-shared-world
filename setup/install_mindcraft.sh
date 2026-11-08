#!/usr/bin/env bash
# Clone Mindcraft-CE at the pinned commit, apply the benchmark logging patch, npm install.
# Network: git clone (~55 MB) + npm install (several hundred MB of node_modules; builds native modules).
# Never deletes anything: aborts if mindcraft-ce/ already exists in an unexpected state.
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$(pwd)"

read_cfg() { python3 -c "import json;c=json.load(open('bench.config.json'));print(c['mindcraft']['$1'])"; }
REPO="$(read_cfg repo)"; BRANCH="$(read_cfg branch)"; COMMIT="$(read_cfg commit)"; DIR="$(read_cfg dir)"; PATCH="$(read_cfg patch)"
NODE_MIN="$(read_cfg node_min)"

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

# Apply the patch once (idempotent: skip if already applied)
if git -C "$DIR" apply --reverse --check "$ROOT/$PATCH" 2>/dev/null; then
  echo "✓ bench patch already applied"
else
  git -C "$DIR" apply --check "$ROOT/$PATCH"
  git -C "$DIR" apply "$ROOT/$PATCH"
  echo "✓ bench patch applied"
fi

# Install dependencies exactly as locked (postinstall runs patch-package for mineflayer etc.)
( cd "$DIR" && npm ci )

# Syntax-check patched files
for f in src/bench/bench_log.js src/models/lmstudio.js src/models/prompter.js src/agent/agent.js \
         src/agent/self_prompter.js src/agent/action_manager.js src/agent/modes.js src/process/agent_process.js; do
  node --check "$DIR/$f"
done
echo "✓ Mindcraft-CE ready at $DIR ($(git -C "$DIR" rev-parse --short HEAD) + bench patch)"
