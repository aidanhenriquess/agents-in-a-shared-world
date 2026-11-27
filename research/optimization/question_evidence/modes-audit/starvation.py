#!/usr/bin/env python3
"""Decision starvation: gaps between conversation LLM calls (minus command-action time) that contain
repeated mode activations. Usage: python3 -I starvation.py <stageB dir> runs..."""
import json, sys, os, glob, collections
base = sys.argv[1]
res = {}
for run in sys.argv[2:]:
    tot = collections.Counter(); n_ag = 0
    for f in sorted(glob.glob(os.path.join(base, run, 'mindcraft', 'agent_*.jsonl'))):
        ev = []
        for l in open(f):
            try: ev.append(json.loads(l))
            except Exception: pass
        ev.sort(key=lambda d: (d['t_wall'], d.get('seq', 0)))
        n_ag += 1
        calls = [(d['t_wall'] - (d.get('latency_s') or 0), d['t_wall']) for d in ev if d['event'] == 'llm_call' and d.get('purpose') == 'conversation']
        modes = [(d['t_wall'], d['mode']) for d in ev if d['event'] == 'mode_activation']
        cmd_actions = [(d['t_wall'] - (d.get('duration_s') or 0), d['t_wall']) for d in ev if d['event'] == 'action_end' and d.get('source') == 'command']
        kills = [d['t_wall'] for d in ev if d['event'] == 'clean_kill']
        for (s1, e1), (s2, e2) in zip(calls, calls[1:]):
            gap = s2 - e1
            if gap < 30: continue
            busy = sum(max(0, min(b, s2) - max(a, e1)) for a, b in cmd_actions)
            idle_gap = gap - busy
            if idle_gap < 30: continue
            ms = [m for t, m in modes if e1 <= t <= s2]
            if any(e1 <= t <= s2 for t in kills):
                tot['gap_with_kill_s'] += idle_gap
                continue
            if len(ms) >= 3:
                dom = collections.Counter(ms).most_common(1)[0][0]
                tot['starved_s_' + dom] += idle_gap
                tot['starved_gaps_' + dom] += 1
    res[run] = dict(tot)
for k, v in res.items(): print(k, {a: round(b) for a, b in v.items()})
