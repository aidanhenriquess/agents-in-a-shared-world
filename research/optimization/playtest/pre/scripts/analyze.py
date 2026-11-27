#!/usr/bin/env python3
# Summarise the playtest: per-command outcomes, durations, restarts, silent drops, LLM-call mix.
import json, sys, collections, statistics, re
P = "<BENCH>/research/optimization/playtest/pre"
evs = [json.loads(l) for l in open(P + "/mindcraft_logs/agent_01.jsonl")]
evs.sort(key=lambda e: (e['t_wall'], e.get('seq', 0)))
t0 = evs[0]['t_wall']
out = {}

# LLM call mix
llm = collections.Counter()
for e in evs:
    if e['event'] == 'llm_call':
        llm[(e.get('purpose'), 'aborted' if e.get('aborted') else 'ok')] += 1
out['llm_calls'] = {f"{k[0]}:{k[1]}": v for k, v in llm.items()}
out['response_discarded'] = dict(collections.Counter(e.get('when') for e in evs if e['event'] == 'response_discarded'))

# decisions -> command_result pairing (single agent; ordered)
per = collections.defaultdict(lambda: collections.Counter())
dur = collections.defaultdict(list)
pending = None
silent = []
results = []
for e in evs:
    if e['event'] == 'decision' and e.get('command'):
        if pending is not None:
            silent.append(pending)
        pending = e
        per[e['command']]['sent'] += 1
    elif e['event'] == 'command_result':
        cmd = e['command']
        per[cmd]['executed'] += 1
        r = e.get('result')
        if r is None:
            per[cmd]['no_output'] += 1
            cat = 'no_output'
        elif re.search(r"Could not|Failed|do not have|does not exist|threw exception|not enough|No blocks|noPath|timeout after|partial|out of reach|requires a crafting table|Nothing broken|is occupied|not a sign", r, re.I):
            per[cmd]['fail_or_partial'] += 1
            cat = 'fail_or_partial'
        else:
            per[cmd]['ok'] += 1
            cat = 'ok'
        results.append({'t': round(e['t_wall'] - t0), 'cmd': cmd, 'cat': cat, 'result': (r or '')[:300]})
        pending = None
    elif e['event'] == 'action_end' and str(e.get('label', '')).startswith('action:'):
        dur[e['label'][7:]].append(e.get('duration_s') or 0)
if pending is not None:
    silent.append(pending)
out['commands_sent'] = sum(v['sent'] for v in per.values())
out['commands_executed'] = sum(v['executed'] for v in per.values())
out['silent_drops'] = len(silent)
out['silent_drop_cmds'] = dict(collections.Counter(s['command'] for s in silent))
table = []
for cmd, c in sorted(per.items(), key=lambda kv: -kv[1]['sent']):
    d = dur.get(cmd[1:], [])
    table.append({'cmd': cmd, **c, 'dur_med_s': round(statistics.median(d), 1) if d else None, 'dur_max_s': round(max(d), 1) if d else None})
out['per_command'] = table

# restarts: last decision command and last action label before each clean_kill
kills = []
last_cmd = None; last_action = None; last_mode = None
for e in evs:
    if e['event'] == 'decision' and e.get('command'): last_cmd = e['command']
    if e['event'] == 'action_start': last_action = e.get('label')
    if e['event'] == 'mode_activation': last_mode = (e.get('mode'), e.get('interrupted_action'))
    if e['event'] == 'clean_kill':
        kills.append({'t_min': round((e['t_wall'] - t0) / 60, 1), 'last_cmd_in_history': last_cmd, 'action_running': last_action, 'last_mode': last_mode})
out['restarts'] = kills
out['restart_running_action'] = dict(collections.Counter(k['action_running'] for k in kills))
out['mode_activations'] = dict(collections.Counter(e.get('mode') for e in evs if e['event'] == 'mode_activation'))
out['mode_interrupted_command_actions'] = dict(collections.Counter(e.get('interrupted_action') for e in evs if e['event'] == 'mode_activation' and str(e.get('interrupted_action') or '').startswith('action:')))
out['span_min'] = round((evs[-1]['t_wall'] - t0) / 60, 1)

# my think time from the playlog
pl = [json.loads(l) for l in open(P + "/playlog.jsonl") if l.strip()]
conv = [p for p in pl if p.get('purpose') == 'conversation']
out['my_replies'] = {'conversation': len(conv), 'memory_summary': sum(1 for p in pl if p.get('purpose') == 'memory_summary'),
                     'think_s_median': statistics.median([p['think_s'] for p in conv if 'think_s' in p]) if conv else None}
json.dump(out, open(P + "/analysis.json", "w"), indent=1)
json.dump(results, open(P + "/command_results.json", "w"), indent=1)
print(json.dumps({k: v for k, v in out.items() if k not in ('per_command', 'restarts')}, indent=1))
for r in table: print(r)
for k in kills: print(k)
