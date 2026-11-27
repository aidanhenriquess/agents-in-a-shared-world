"""Checks that every line bench_hooks.patch adds is still present, verbatim, in a tree.
usage: python3 bench_hook_check.py <bench_hooks.patch> <treeRoot> [<treeRoot2> ...]"""
import sys, re, os
patch = open(sys.argv[1]).read()
files = {}
cur = None
for line in patch.split('\n'):
    if line.startswith('+++ '):
        cur = line[4:].split('\t')[0]
        cur = cur[2:] if cur.startswith('b/') else cur
        files[cur] = []
    elif cur and line.startswith('+') and not line.startswith('+++'):
        files[cur].append(line[1:])
for root in sys.argv[2:]:
    total = missing = 0
    print('==', root)
    for f, added in files.items():
        p = os.path.join(root, f)
        text = open(p).read().split('\n') if os.path.exists(p) else []
        have = {}
        for l in text: have[l] = have.get(l, 0) + 1
        miss = []
        need = {}
        for l in added:
            if not l.strip(): continue
            need[l] = need.get(l, 0) + 1
        for l, n in need.items():
            total += n
            if have.get(l, 0) < n:
                miss.append((l, n - have.get(l, 0)))
                missing += n - have.get(l, 0)
        print(f'  {f}: {sum(need.values())} added lines, {sum(m[1] for m in miss)} missing')
        for l, n in miss: print('     MISSING x%d: %s' % (n, l.strip()[:160]))
    print(f'  total {total}, missing {missing}')
