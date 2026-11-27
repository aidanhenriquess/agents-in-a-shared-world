"""Per Stage B run (read-only): LLM calls per non-empty decision, by purpose and outcome, and restart effects.
restart_race = conversation call aborted/discarded within 60 s after an agent_start of the same agent
(errors-code #5: init_message starts a second handleMessage that races the resumed self-prompt loop)."""
import json, glob, os, re, collections, sys
R = "<BENCH>/results/raw/stageB"
rows = {}
for run in sorted(glob.glob(R + '/*_K*')):
    name = os.path.basename(run)
    if any(x in name for x in ('capture', 'smoke')): continue
    c = collections.Counter()
    for f in glob.glob(run + '/mindcraft/agent_*.jsonl'):
        ev = []
        for l in open(f):
            try: ev.append(json.loads(l))
            except Exception: pass
        ev.sort(key=lambda e: (e['t_wall'], e['seq']))
        starts = [e['t_wall'] for e in ev if e['event'] == 'agent_start']
        def after_start(t):
            return any(0 <= t - s <= 60 for s in starts[1:])  # not the first start of the run
        for e in ev:
            ev_ = e['event']
            if ev_ == 'decision':
                c['decisions'] += 1; c['nonempty'] += 0 if e.get('empty') else 1
            elif ev_ == 'agent_start': c['starts'] += 1
            elif ev_ == 'response_discarded':
                c['disc_' + e.get('when', '?')] += 1
                if after_start(e['t_wall']): c['disc_after_restart'] += 1
            elif ev_ == 'llm_call':
                p = e.get('purpose')
                c['call_' + p] += 1
                if p == 'conversation':
                    if e.get('aborted'): c['conv_aborted'] += 1
                    elif not e.get('ok'): c['conv_error'] += 1
                    elif e.get('finish_reason') == 'length': c['conv_length'] += 1
                    c['conv_prompt_tok'] += e.get('prompt_tokens') or 0
                    c['conv_out_tok'] += e.get('completion_tokens') or 0
                    if e.get('aborted') and after_start(e['t_wall'] - (e.get('latency_s') or 0)): c['conv_aborted_after_restart'] += 1
                if p == 'memory_summary' and e.get('ok'):
                    c['mem_prompt_tok'] += e.get('prompt_tokens') or 0; c['mem_out_tok'] += e.get('completion_tokens') or 0
    n = max(c['nonempty'], 1)
    rows[name] = dict(c)
    print(f"{name:20s} nonempty={c['nonempty']:4d} conv/dec={c['call_conversation']/n:.2f} aborted={c['conv_aborted']:3d} "
          f"(after restart {c['conv_aborted_after_restart']:3d}) err={c['conv_error']} len={c['conv_length']} mem/dec={c['call_memory_summary']/n:.2f} "
          f"starts={c['starts']} disc_before={c.get('disc_before_request',0)} disc_after_gen={c.get('disc_after_generation',0)}")
json.dump(rows, open('calls_per_run.json', 'w'), indent=1)
