#!/usr/bin/env python3
"""Before/after table from repro2 JSON outputs. Usage: summarize.py label=path [label=path ...]"""
import json, re, sys
from collections import OrderedDict

KIND = OrderedDict([
    ('planks', lambda l: l.startswith('planks')),
    ('sticks', lambda l: l.startswith('sticks')),
    ('crafting_table', lambda l: l.startswith('crafting_table')),
    ('wooden_pickaxe', lambda l: l.startswith('wooden_pickaxe')),
    ('stone_pickaxe', lambda l: l.startswith('stone_pickaxe')),
    ('furnace', lambda l: l.startswith('furnace')),
    ('chest', lambda l: l.startswith('chest')),
])

def text_ok(r):
    out = r.get('out') or ''
    m = re.findall(r'you now have (\S+) ' + re.escape(r['item']), out, re.I)
    got = r.get('server5s', 0)
    if m:
        return m[-1] == str(got)
    if out.startswith('Could not craft') or 'Could not craft' in out:
        return got == 0
    return False

def row(rs):
    n = len(rs)
    srv = sum(1 for r in rs if r.get('server5s') == r['expected'])
    imm = sum(1 for r in rs if r.get('immediate') == r['expected'])
    txt = sum(1 for r in rs if text_ok(r))
    und = sum(1 for r in rs if 'undefined' in (r.get('out') or ''))
    lost = sum(1 for r in rs if r.get('server5s', 0) < r['expected'])
    ms = sorted(r.get('ms', 0) for r in rs)
    med = ms[len(ms) // 2] if ms else 0
    return n, srv, imm, txt, und, lost, med

def main():
    runs = [a.split('=', 1) for a in sys.argv[1:]]
    data = {lab: json.load(open(p))['results'] for lab, p in runs}
    print('| kind | ' + ' | '.join(f'{lab}: item made / told right / "undefined" / median ms' for lab, _ in runs) + ' |')
    print('|---|' + '---|' * len(runs))
    totals = {lab: [0] * 7 for lab, _ in runs}
    for kind, pred in KIND.items():
        cells = []
        for lab, _ in runs:
            rs = [r for r in data[lab] if pred(r['label'])]
            n, srv, imm, txt, und, lost, med = row(rs)
            t = totals[lab]
            for i, v in enumerate((n, srv, imm, txt, und, lost)):
                t[i] += v
            cells.append(f'{srv}/{n} / {txt}/{n} / {und} / {med}')
        print(f'| {kind} | ' + ' | '.join(cells) + ' |')
    print('| **all** | ' + ' | '.join(f'**{t[1]}/{t[0]}** / **{t[3]}/{t[0]}** / {t[4]} / ' for lab, t in totals.items()) + ' |')
    print()
    print('Per variant:')
    labels = []
    for lab, _ in runs:
        for r in data[lab]:
            if r['label'] not in labels:
                labels.append(r['label'])
    print('| variant | ' + ' | '.join(f'{lab}: made / told right' for lab, _ in runs) + ' |')
    print('|---|' + '---|' * len(runs))
    for l in labels:
        cells = []
        for lab, _ in runs:
            rs = [r for r in data[lab] if r['label'] == l]
            n, srv, imm, txt, und, lost, med = row(rs)
            cells.append(f'{srv}/{n} / {txt}/{n}')
        print(f'| {l} | ' + ' | '.join(cells) + ' |')
    print()
    print('Client inventory != server 5 s after the craft:')
    for lab, _ in runs:
        mm = sum(1 for r in data[lab] if r.get('clientServerMismatch5s'))
        errs = [r.get('err') for r in data[lab] if r.get('err')]
        print(f'- {lab}: {mm} of {len(data[lab])}; harness errors: {len(errs)} {sorted(set(errs))[:3]}')
    print()
    print('Distinct result texts (first 160 chars):')
    for lab, _ in runs:
        texts = {}
        for r in data[lab]:
            t = re.sub(r'\d+', 'N', (r.get('out') or '').split('\n')[-1] if 'Collected' not in (r.get('out') or '') else (r.get('out') or '').split('\n')[-2])[:160]
            texts[t] = texts.get(t, 0) + 1
        print(f'- {lab}:')
        for t, c in sorted(texts.items(), key=lambda x: -x[1])[:8]:
            print(f'  - {c}x `{t}`')

main()
