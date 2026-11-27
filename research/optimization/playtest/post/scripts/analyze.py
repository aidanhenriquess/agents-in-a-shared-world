#!/usr/bin/env python3
# Summarise the post-fix playtest: per-command outcomes, durations, restarts, silent drops, LLM-call mix, prompt sizes.
# Same pairing logic as the pre-fix analyze.py, plus restart downtime, lost replies, interrupted-result texts and prompt sizes.
import json, collections, statistics, re, glob, os
P = "<BENCH>/research/optimization/playtest/post"
STUB = "<SCRATCH>/opt/playtest-post/stub_io"
evs = [json.loads(l) for l in open(P + "/mindcraft_logs/agent_01.jsonl")]
main = [json.loads(l) for l in open(P + "/mindcraft_logs/mindcraft_main.jsonl")]
evs.sort(key=lambda e: (e['t_wall'], e.get('seq', 0)))
t0 = evs[0]['t_wall']
out = {}

llm = collections.Counter()
for e in evs:
    if e['event'] == 'llm_call':
        llm[(e.get('purpose'), 'aborted' if e.get('aborted') else 'ok')] += 1
out['llm_calls'] = {f"{k[0]}:{k[1]}": v for k, v in llm.items()}
out['response_discarded'] = dict(collections.Counter(e.get('when') for e in evs if e['event'] == 'response_discarded'))
out['event_counts'] = dict(collections.Counter(e['event'] for e in evs))

per = collections.defaultdict(collections.Counter)
dur = collections.defaultdict(list)
pending = None
silent = []
results = []
FAIL = re.compile(r"Could not|Failed|do not have|does not exist|threw exception|not enough|No blocks|noPath|partial|timeout after|out of reach|requires a crafting table|Nothing broken|is occupied|not a sign|not a bot|Path not found|Pathfinding stopped|Collected 0", re.I)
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
        if r is None or str(r).strip() == '':
            cat = 'no_output'
        elif 'was interrupted' in r:
            cat = 'interrupted_with_text'
        elif FAIL.search(r):
            cat = 'fail_or_partial'
        else:
            cat = 'ok'
        per[cmd][cat] += 1
        results.append({'t_s': round(e['t_wall'] - t0), 'cmd': cmd, 'cat': cat, 'result': (r or '')[:400]})
        pending = None
    elif e['event'] == 'action_end' and str(e.get('label', '')).startswith('action:'):
        dur[e['label'][7:]].append(e.get('duration_s') or 0)
if pending is not None:
    silent.append(pending)
out['commands_sent'] = sum(v['sent'] for v in per.values())
out['commands_executed'] = sum(v['executed'] for v in per.values())
out['result_categories'] = dict(collections.Counter(r['cat'] for r in results))
out['silent_drops'] = len(silent)
table = []
for cmd, c in sorted(per.items(), key=lambda kv: -kv[1]['sent']):
    d = dur.get(cmd[1:], [])
    table.append({'cmd': cmd, **c, 'dur_med_s': round(statistics.median(d), 1) if d else None, 'dur_max_s': round(max(d), 1) if d else None})
out['per_command'] = table

# restarts and downtime (clean_kill -> next self_prompt request served)
kills = []
for i, e in enumerate(evs):
    if e['event'] == 'clean_kill':
        nxt = next((x for x in evs[i + 1:] if x['event'] == 'decision'), None)
        last_cmd = next((x.get('command') for x in reversed(evs[:i]) if x['event'] == 'decision' and x.get('command')), None)
        kills.append({'t_min': round((e['t_wall'] - t0) / 60, 1), 'msg': e.get('msg'), 'last_cmd': last_cmd,
                      'to_next_decision_s': round(nxt['t_wall'] - e['t_wall'], 1) if nxt else None})
out['restarts'] = kills
out['restart_msgs'] = dict(collections.Counter(k['msg'] for k in kills))
out['mode_activations'] = dict(collections.Counter(e.get('mode') for e in evs if e['event'] == 'mode_activation'))
out['mode_interrupted_command_actions'] = dict(collections.Counter(f"{e.get('mode')}->{e.get('interrupted_action')}" for e in evs if e['event'] == 'mode_activation' and str(e.get('interrupted_action') or '').startswith('action:')))
out['decision_waited_for_mode'] = [{k: v for k, v in e.items() if k not in ('agent', 'pid', 'seq', 't_wall')} for e in evs if e['event'] == 'decision_waited_for_mode']
ms = [e for e in evs if e['event'] == 'memory_summary_done']
out['memory_summaries'] = {'count': len(ms), 'turns_total': sum(e.get('turns', 0) for e in ms),
                           'turns_median': statistics.median([e.get('turns', 0) for e in ms]) if ms else None}
out['span_min'] = round((evs[-1]['t_wall'] - t0) / 60, 1)

# replies sent by the experimenter vs decisions made (a reply to a request of a process that then died is lost)
pl = [json.loads(l) for l in open(P + "/playlog.jsonl") if l.strip()]
conv = [p for p in pl if p.get('purpose') == 'conversation']
decisions_nonempty = sum(1 for e in evs if e['event'] == 'decision' and not e.get('empty'))
out['my_replies'] = {'conversation': len(conv), 'memory_summary': sum(1 for p in pl if p.get('purpose') == 'memory_summary'),
                     'think_s_median': statistics.median([p['think_s'] for p in conv if 'think_s' in p]) if conv else None,
                     'decisions_nonempty': decisions_nonempty, 'replies_lost': len(conv) - decisions_nonempty}

# prompt sizes from the stub requests
sizes = []
for f in sorted(glob.glob(STUB + "/req_*.json"), key=lambda x: int(re.search(r'req_(\d+)', x).group(1))):
    r = json.load(open(f))
    if r.get('purpose') != 'conversation':
        continue
    sizes.append((len(r['systemMessage']), len(r['systemMessage']) + sum(len(str(t['content'])) for t in r['turns'])))
if sizes:
    out['prompt_chars'] = {'system_median': statistics.median(s[0] for s in sizes), 'system_max': max(s[0] for s in sizes),
                           'total_median': statistics.median(s[1] for s in sizes), 'total_max': max(s[1] for s in sizes), 'n': len(sizes)}
out['docs_retrieved_events'] = sum(1 for e in evs if e['event'] == 'docs_retrieved')
json.dump(out, open(P + "/analysis.json", "w"), indent=1)
json.dump(results, open(P + "/command_results.json", "w"), indent=1)
print(json.dumps({k: v for k, v in out.items() if k not in ('per_command',)}, indent=1))
for r in table:
    print(r)
