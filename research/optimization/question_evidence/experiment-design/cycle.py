"""Per run: decisions, calls, LLM busy time, action time and the rest, inside the measure window.
Used to project calls/agent-hour for a hosted model with a different latency. Pure stdlib."""
import json, glob, os, sys, collections
R = "<BENCH>/results/raw/stageB"
rows = []
for run in sorted(os.listdir(R)):
    if any(x in run for x in ('capture', 'smoke')): continue
    meta = json.load(open(f"{R}/{run}/run_meta.json"))
    t0, t1 = meta.get('t_measure_start'), meta.get('t_measure_end')
    if not t0: continue
    win_h = (t1 - t0) / 3600
    k = meta['plan']['k']
    S = collections.Counter(); lat = []; outtok = []; intok = []; mem_lat = []
    for f in glob.glob(f"{R}/{run}/mindcraft/agent_*.jsonl"):
        busy = []
        for l in open(f):
            try: r = json.loads(l)
            except Exception: continue
            t = r['t_wall']
            if not (t0 <= t <= t1): continue
            e = r['event']
            if e == 'llm_call':
                p = r.get('purpose')
                S['calls_' + str(p)] += 1
                if r.get('ok') and p == 'conversation':
                    S['conv_lat_s'] += r['latency_s']; lat.append(r['latency_s'])
                    outtok.append(r.get('completion_tokens') or 0); intok.append(r.get('prompt_tokens') or 0)
                elif p == 'conversation':
                    S['conv_lat_s_aborted'] += r.get('latency_s') or 0
                if p == 'memory_summary' and r.get('ok'):
                    S['mem_lat_s'] += r['latency_s']; S['mem_out'] += r.get('completion_tokens') or 0; S['mem_in'] += r.get('prompt_tokens') or 0
            elif e == 'decision' and not r.get('empty'):
                S['dec'] += 1
            elif e == 'action_end' and str(r.get('label','')).startswith('action:'):
                S['action_s'] += r.get('duration_s') or 0
            elif e == 'clean_kill':
                S['kills'] += 1
            elif e == 'response_discarded':
                S['discarded'] += 1
    ah = k * win_h
    conv = S['calls_conversation']
    rows.append(dict(run=run, k=k, agent_h=round(ah, 2), dec_per_ah=round(S['dec']/ah, 1),
        conv_calls_per_ah=round(conv/ah, 1), mem_calls_per_ah=round(S['calls_memory_summary']/ah, 1),
        other_calls_per_ah=round(sum(v for kk, v in S.items() if kk.startswith('calls_') and kk not in ('calls_conversation', 'calls_memory_summary'))/ah, 1),
        llm_busy_frac=round((S['conv_lat_s'] + S['conv_lat_s_aborted'])/(ah*3600), 2),
        action_frac=round(S['action_s']/(ah*3600), 2),
        conv_in_mean=round(sum(intok)/max(len(intok),1)), conv_out_mean=round(sum(outtok)/max(len(outtok),1)),
        mem_in_mean=round(S['mem_in']/max(S['calls_memory_summary'],1)), mem_out_mean=round(S['mem_out']/max(S['calls_memory_summary'],1)),
        lat_p50=sorted(lat)[len(lat)//2] if lat else None))
keys = list(rows[0].keys())
print('|' + '|'.join(keys) + '|'); print('|' + '|'.join('---' for _ in keys) + '|')
for r in rows: print('|' + '|'.join(str(r[k]) for k in keys) + '|')
json.dump(rows, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'cycle_rows.json'), 'w'), indent=1)
