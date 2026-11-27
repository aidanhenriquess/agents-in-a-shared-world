#!/usr/bin/env python3
"""Builds the upstream-port patch series.

usage: python3 -I build_series.py <base_tree> <final_tree> <out_dir>

base_tree:  a copy of REPO as it is now (the patches are made against it)
final_tree: base_tree plus every change of the port (the hand-made, tested version)
out_dir:    where the numbered .patch files are written

Every changed hunk is assigned to one patch by file, and for skills.js by the function it is in. Each stage
is rebuilt from the base by applying only the hunks of patches 1..k, and the last stage must equal the final
tree byte for byte. The patches are `diff -u` between consecutive stages, with a/ b/ prefixes for git apply.
"""
import difflib, os, re, sys, time, shutil

BASE, FINAL, OUT = sys.argv[1:4]

SERIES = [
    ('0001-upstream-fixes-gate-module.patch',
     'Gate module src/utils/upstream_fixes.js and its imports (no behaviour change by itself)'),
    ('0002-pathfinder-no-diagonal-corner-cuts.patch',
     'mindcraft-ce a8f8254 (#131): no diagonal step past a solid corner (runtime, gated)'),
    ('0003-goToGoal-full-path-search.patch',
     'mindcraft-ce b3888b7 (#112): goToGoal path check uses its whole second (gated)'),
    ('0004-failure-text-and-crash-fixes.patch',
     'mindcraft-ce 0e07205, 1b92b5e, 61059c1, 5bc7b2b, 1854b04, 89cc2dd, df71a8a, 8c5481d, 1c401a3, dea5488, e883f76, c2932b6 (gated)'),
    ('0005-unstuck-progress-no-kill.patch',
     'mindcraft-ce agent-system 6a1ce8b: progress-based unstuck, no process kill (gated on unstuck_progress)'),
]

NEW_FILE_STAGE = {
    'src/utils/upstream_fixes.js': 1,
    'tests/upstream_corner_fix.test.js': 2,
    'tests/upstream_path_search.test.js': 3,
    'tests/upstream_text_and_crash_fixes.test.js': 4,
    'src/agent/progress.js': 5,
    'tests/upstream_unstuck_progress.test.js': 5,
}
IMPORT_RE = re.compile(r"^import .* from ['\"].*upstream_fixes\.js['\"];\s*$")


def read(path):
    with open(path, encoding='utf-8') as f:
        return f.read()


def changed_files():
    out = []
    for root, dirs, files in os.walk(FINAL):
        dirs[:] = [d for d in dirs if d not in ('node_modules', '.git', 'bots')]
        for name in files:
            if name == '.git':  # a worktree's pointer file
                continue
            rel = os.path.relpath(os.path.join(root, name), FINAL)
            b = os.path.join(BASE, rel)
            with open(os.path.join(FINAL, rel), 'rb') as f:
                fb = f.read()
            if not os.path.exists(b):
                out.append(rel)
                continue
            with open(b, 'rb') as f:
                if f.read() != fb:
                    out.append(rel)
    return sorted(out)


def enclosing_function(base_lines, i):
    for k in range(min(i, len(base_lines) - 1), -1, -1):
        m = re.match(r'^(?:export )?(?:async )?function (\w+)', base_lines[k])
        if m:
            return m.group(1)
    return None


def hunk_stage(rel, base_lines, i1, added):
    text = ''.join(added)
    if all(IMPORT_RE.match(l) for l in added if l.strip()) and any(l.strip() for l in added):
        return 1
    if rel == 'src/utils/mcdata.js':
        return 2
    if rel == 'src/agent/modes.js':
        return 5
    if rel == 'src/agent/library/skills.js':
        return 3 if enclosing_function(base_lines, i1) == 'goToGoal' else 4
    if rel in ('src/agent/library/world.js', 'src/agent/commands/queries.js', 'src/agent/action_manager.js',
               'src/agent/agent.js'):
        return 4
    raise SystemExit(f'no stage for a hunk in {rel}: {text[:200]!r}')


def stage_files():
    """{rel: [(stage, i1, i2, new_lines)]} for changed files that exist in base; new files by stage."""
    plan, new_files = {}, {}
    for rel in changed_files():
        fpath = os.path.join(FINAL, rel)
        bpath = os.path.join(BASE, rel)
        if not os.path.exists(bpath):
            if rel not in NEW_FILE_STAGE:
                raise SystemExit(f'new file without a stage: {rel}')
            new_files[rel] = NEW_FILE_STAGE[rel]
            continue
        a = read(bpath).splitlines(keepends=True)
        b = read(fpath).splitlines(keepends=True)
        hunks = []
        for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
            if tag == 'equal':
                continue
            hunks.append((hunk_stage(rel, a, i1, b[j1:j2]), i1, i2, b[j1:j2]))
        plan[rel] = (a, hunks)
    return plan, new_files


def build_stage(plan, new_files, k, dest):
    for rel, (a, hunks) in plan.items():
        lines = list(a)
        for stage, i1, i2, new in sorted(hunks, key=lambda h: h[1], reverse=True):
            if stage <= k:
                lines[i1:i2] = new
        os.makedirs(os.path.dirname(os.path.join(dest, rel)), exist_ok=True)
        with open(os.path.join(dest, rel), 'w', encoding='utf-8') as f:
            f.write(''.join(lines))
    for rel, stage in new_files.items():
        if stage <= k:
            os.makedirs(os.path.dirname(os.path.join(dest, rel)), exist_ok=True)
            shutil.copyfile(os.path.join(FINAL, rel), os.path.join(dest, rel))


def main():
    plan, new_files = stage_files()
    os.makedirs(OUT, exist_ok=True)
    # stages are kept (not deleted) next to out_dir for inspection
    tmp = os.path.join(os.path.dirname(os.path.abspath(OUT)), 'series_stages', time.strftime('%Y%m%d-%H%M%S'))
    os.makedirs(tmp)
    stages = []
    for k in range(0, len(SERIES) + 1):
        d = os.path.join(tmp, f'stage{k}')
        os.makedirs(d)
        build_stage(plan, new_files, k, d)
        stages.append(d)
    # the last stage must be the final tree
    for rel in list(plan) + list(new_files):
        if read(os.path.join(stages[-1], rel)) != read(os.path.join(FINAL, rel)):
            raise SystemExit(f'stage {len(SERIES)} differs from the final tree in {rel}')
    files = sorted(set(plan) | set(new_files))
    for k, (name, subject) in enumerate(SERIES, start=1):
        body = [f'Subject: {subject}\n', f'Patch {k} of {len(SERIES)} (upstream-port). Apply in order from the REPO root with git apply.\n', '\n']
        for rel in files:
            prev = os.path.join(stages[k - 1], rel)
            cur = os.path.join(stages[k], rel)
            a = read(prev).splitlines(keepends=True) if os.path.exists(prev) else []
            b = read(cur).splitlines(keepends=True) if os.path.exists(cur) else []
            if a == b:
                continue
            fromfile = f'a/{rel}' if os.path.exists(prev) else '/dev/null'
            if not os.path.exists(prev):
                body.append(f'diff --git a/{rel} b/{rel}\nnew file mode 100644\n')
            else:
                body.append(f'diff --git a/{rel} b/{rel}\n')
            for line in difflib.unified_diff(a, b, fromfile=fromfile, tofile=f'b/{rel}', n=3):
                body.append(line if line.endswith('\n') else line + '\n\\ No newline at end of file\n')
        with open(os.path.join(OUT, name), 'w', encoding='utf-8') as f:
            f.write(''.join(body))
        print(name, sum(1 for l in body if l.startswith(('+', '-')) and not l.startswith(('+++', '---'))), 'changed lines')
    print('stages kept in', tmp)


main()
