#!/usr/bin/env python3
"""Summarizes results/live.jsonl into a markdown table. usage: python3 -I summarize.py <live.jsonl>"""
import json, sys, statistics, collections
rows = [json.loads(l) for l in open(sys.argv[1]) if l.strip()]
by = collections.defaultdict(list)
for r in rows:
    by[(r['scenario'], r['cond'])].append(r)
order = ['base', 'mv', 'up', 'both']
scen = []
for r in rows:
    if r['scenario'] not in scen: scen.append(r['scenario'])
print('| scenario | condition | ok | median time (s) | blocks dug | median server corrections | path check result | other |')
print('|---|---|---|---|---|---|---|---|')
for s in scen:
    for c in order:
        rs = by.get((s, c))
        if not rs: continue
        ok = sum(1 for r in rs if r['ok'])
        t = statistics.median([(r.get('cmd_ms') or r['ms']) / 1000 for r in rs])
        dug = sum(r.get('dug', 0) or 0 for r in rs) if any('dug' in r for r in rs) else ''
        corr = statistics.median([r['corrections'] for r in rs])
        modes = collections.Counter(r['mode'] for r in rs if 'mode' in r)
        mode = ', '.join(f'{k} {v}' for k, v in modes.items())
        other = ''
        if s.startswith('unstuck'):
            kills = sum(r.get('kills', 0) for r in rs)
            fired = [r.get('fired_s') or r.get('msg_s') for r in rs]
            fired = [f for f in fired if f]
            moved = [r.get('moved') for r in rs if r.get('moved') is not None]
            other = f"kills {kills}" + (f"; mode fired at {statistics.median(fired):.1f} s" if fired else '; mode did not fire') + (f"; moved {statistics.median(moved):.1f}" if moved else '')
        print(f'| {s} | {c} | {ok}/{len(rs)} | {t:.1f} | {dug} | {corr:g} | {mode} | {other} |')
