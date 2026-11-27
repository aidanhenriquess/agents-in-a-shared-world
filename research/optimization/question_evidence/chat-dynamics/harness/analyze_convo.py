#!/usr/bin/env python3
"""Q17 metrics: what !startConversation episodes cost. usage: analyze_convo.py RUN_DIR"""
import json, sys, glob, collections
from pathlib import Path

run = Path(sys.argv[1])
meta = json.loads((run / 'meta.json').read_text())
mc = []
for f in glob.glob(str(run / 'mc' / 'agent_*.jsonl')):
    for l in open(f):
        try: mc.append(json.loads(l))
        except Exception: pass
mc.sort(key=lambda d: d['t_wall'])
stub = [json.loads(l) for l in open(run / 'stub.jsonl')]
req = [d for d in stub if d.get('ev') == 'req']
human = [json.loads(l) for l in open(run / 'human.jsonl')]
w0 = [d for d in human if d['ev'] == 'send'][0]['t']
w1 = meta['t_end'] - 5
mins = (w1 - w0) / 60
agents = sorted({d['agent'] for d in mc})
ev = collections.Counter(d['event'] for d in mc if str(d.get('event', '')).startswith('convo_') and w0 <= d['t_wall'] <= w1)
# paused intervals per agent
paused = {}
for a in agents:
    t_p = None; tot = 0.0
    for d in mc:
        if d['agent'] != a: continue
        if d['event'] == 'convo_pause_self_prompt' and t_p is None: t_p = d['t_wall']
        elif d['event'] in ('convo_resume_self_prompt', 'self_prompt_start', 'self_prompt_restart') and t_p is not None:
            s, e = max(t_p, w0), min(d['t_wall'], w1)
            if e > s: tot += e - s
            t_p = None
    if t_p is not None:
        s, e = max(t_p, w0), w1
        if e > s: tot += e - s
    paused[a] = round(tot, 1)
# episodes: initiator start sends
starts = [d for d in mc if d['event'] == 'convo_send' and d.get('start') and w0 <= d['t_wall'] <= w1]
sends = [d for d in mc if d['event'] == 'convo_send' and w0 <= d['t_wall'] <= w1]
recv = [d for d in mc if d['event'] == 'convo_recv' and w0 <= d['t_wall'] <= w1]
busy_on_recv = sum(1 for d in recv if d.get('busy'))
dec = [d for d in mc if d['event'] == 'decision' and w0 <= d['t_wall'] <= w1 and not d.get('empty')]
src = collections.Counter(d['source'] for d in dec)
conv_req = [d for d in req if w0 <= d['t_start'] <= w1]
trig = collections.Counter((d['trigger'], d['aborted']) for d in conv_req)
pp = [d for d in mc if d['event'] == 'convo_pause_self_prompt' and w0 <= d['t_wall'] <= w1]
out = {
    'label': meta['label'], 'minutes': round(mins, 2),
    'convo_events': dict(ev),
    'conversations_started_per_min': round(len(starts) / mins, 2),
    'convo_messages_sent_per_min': round(len(sends) / mins, 2),
    'convo_msgs_per_start': round(len(sends) / max(1, len(starts)), 1),
    'recv_while_busy_share': round(busy_on_recv / max(1, len(recv)), 2),
    'self_prompt_pauses': len(pp), 'pauses_that_stopped_an_action': sum(1 for d in pp if d.get('busy')),
    'paused_share_of_agent_time': round(sum(paused.values()) / (len(agents) * (w1 - w0)), 3),
    'paused_s_per_agent': paused,
    'decision_sources': dict(src),
    'requests_by_trigger_aborted': {f'{k[0]}|{"aborted" if k[1] else "done"}': v for k, v in sorted(trig.items())},
    'bot_responder_calls': sum(1 for d in conv_req if d['purpose'] == 'bot_responder'),
    'stall_prompts': ev.get('convo_stall_prompt', 0),
}
print(json.dumps(out, indent=1))
(run / 'metrics_convo.json').write_text(json.dumps(out, indent=1))
