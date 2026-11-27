#!/usr/bin/env python3
"""Metrics for chat-dynamics runs. usage: analyze.py RUN_DIR [RUN_DIR ...]  -> prints table + writes RUN_DIR/metrics.json"""
import json, sys, glob, statistics, collections, re
from pathlib import Path

def load(p):
    out = []
    try:
        for l in open(p):
            try: out.append(json.loads(l))
            except Exception: pass
    except FileNotFoundError: pass
    return out

def pct(xs, q):
    if not xs: return None
    xs = sorted(xs); k = (len(xs) - 1) * q
    f = int(k); c = min(f + 1, len(xs) - 1)
    return round(xs[f] + (xs[c] - xs[f]) * (k - f), 1)

def analyze(run):
    run = Path(run)
    meta = json.loads((run / 'meta.json').read_text())
    stub = [d for d in load(run / 'stub.jsonl') if d.get('ev') == 'req']
    human = load(run / 'human.jsonl')
    mc = []
    for f in glob.glob(str(run / 'mc' / 'agent_*.jsonl')): mc += load(f)
    sends = [d for d in human if d['ev'] == 'send']
    if not sends: return None
    w0 = sends[0]['t']                       # window: first human message .. end - 5 s
    w1 = meta.get('t_end', max(d['t'] for d in human)) - 5
    mins = (w1 - w0) / 60
    agents = sorted({d['agent'] for d in stub if d['agent'].startswith('agent_')})
    n_ag = meta['agents']
    inwin = lambda t: w0 <= t <= w1
    # ---- public messages actually sent (seen by Steve) ----
    msgs = {}  # id -> {sender, t, text, human}
    for d in human:
        if d['ev'] == 'send': msgs[d['id']] = {'sender': 'Steve', 't': d['t'], 'text': d['text'], 'human': True, 'target': d.get('target')}
        elif d['ev'] == 'chat':
            m = re.search(r'#([hm][-\w]+)', d['text'])
            if m and m.group(1) not in msgs:
                tgt = re.match(r'(agent_\d+),', d['text'])
                msgs[m.group(1)] = {'sender': d['from'], 't': d['t'], 'text': d['text'], 'human': False, 'target': tgt.group(1) if tgt else None}
    public_all = [d for d in human if d['ev'] == 'chat' and inwin(d['t'])]
    tagged_in = [m for m in msgs.values() if inwin(m['t'])]
    # ---- requests ----
    req_w = [d for d in stub if inwin(d['t_start']) and d['agent'].startswith('agent_')]
    conv = [d for d in req_w if d['purpose'] == 'conversation']
    by_trig = collections.Counter(d['trigger'] for d in conv)
    aborted = [d for d in req_w if d['aborted']]
    wasted = sum(d.get('wasted_work_s') or 0 for d in aborted)
    served = sum(d['work_s'] for d in req_w if not d['aborted']) + wasted
    chat_triggered = [d for d in req_w if d['trigger'] in ('wake', 'convo', 'stall', 'convo_end', 'bot_responder')]
    # agent-side decisions
    dec = [d for d in mc if d.get('event') == 'decision' and inwin(d['t_wall'])]
    dec_used = [d for d in dec if not d.get('empty')]
    src = collections.Counter(d['source'] for d in dec_used)
    play = [d for d in dec_used if d.get('command') in ('!work', '!inventory')]
    chatdec = [d for d in dec_used if d.get('command') in ('!sendMessage', '!startConversation', '!endConversation') or d.get('command') is None]
    discards = collections.Counter(d.get('when') for d in mc if d.get('event') == 'response_discarded' and inwin(d['t_wall']))
    sp_stop = sum(1 for d in mc if d.get('event') == 'self_prompt_stopped' and d.get('reason') == 'no_command_x3' and inwin(d['t_wall']))
    sp_restart = sum(1 for d in mc if d.get('event') == 'self_prompt_restart' and inwin(d['t_wall']))
    wakes = collections.Counter((d['from_agent'], d['route']) for d in mc if d.get('event') == 'chat_in' and inwin(d['t_wall']) and d.get('id'))
    flushes = [d for d in mc if d.get('event') == 'peer_flush' and inwin(d['t_wall'])]
    skipped = sum(len(d.get('ids_skipped', [])) for d in flushes)
    flush_chars = [d.get('chars', 0) for d in flushes]
    lat = [d['latency_s'] for d in conv if not d['aborted']]
    # ---- awareness: first completed request by recipient containing id ----
    first_seen = {}
    for d in sorted(stub, key=lambda x: x['t_start']):
        if d['aborted'] or d['purpose'] != 'conversation': continue
        tdone = d['t_start'] + d['latency_s']
        for i in d.get('ids_in_prompt', []):
            first_seen.setdefault((d['agent'], i), tdone)
    aware = {'human': [], 'agent': []}; never = {'human': 0, 'agent': 0}; total = {'human': 0, 'agent': 0}
    aware_t = {'human': [], 'agent': []}; never_t = {'human': 0, 'agent': 0}; total_t = {'human': 0, 'agent': 0}
    for mid, m in msgs.items():
        if not inwin(m['t']) or m['t'] > w1 - 60: continue    # need >= 60 s to observe
        kind = 'human' if m['human'] else 'agent'
        for r in agents:
            if r == m['sender']: continue
            total[kind] += 1
            ts = first_seen.get((r, mid))
            if ts is None or ts < m['t'] - 1: never[kind] += 1
            else: aware[kind].append(ts - m['t'])
            if r == m['target']:
                total_t[kind] += 1
                if ts is None or ts < m['t'] - 1: never_t[kind] += 1
                else: aware_t[kind].append(ts - m['t'])
    # ---- replies & chains ----
    emitted = {d['emitted']: d for d in stub if d.get('emitted') and not d['aborted']}
    sent_ids = set(msgs)
    replies = {}  # parent -> list of reply ids that were sent
    for eid, d in emitted.items():
        if eid in sent_ids and d.get('reply_to'):
            replies.setdefault(d['reply_to'], []).append(eid)
    def depth(i, seen=()):
        if i in seen: return 0
        kids = replies.get(i, [])
        return 1 + (max(depth(k, seen + (i,)) for k in kids) if kids else 0)
    roots = [i for i, m in msgs.items() if inwin(m['t']) and not (emitted.get(i, {}).get('reply_to'))]
    chain_len = [depth(r) - 1 for r in roots]   # number of replies along the longest path
    rep_rate = {'human': [0, 0], 'agent': [0, 0]}; rep_lat = {'human': [], 'agent': []}
    for mid, m in msgs.items():
        if not inwin(m['t']) or m['t'] > w1 - 60 or not m['target']: continue
        kind = 'human' if m['human'] else 'agent'
        rep_rate[kind][1] += 1
        rs = [r for r in replies.get(mid, []) if msgs[r]['sender'] == m['target']]
        if rs:
            rep_rate[kind][0] += 1
            rep_lat[kind].append(min(msgs[r]['t'] for r in rs) - m['t'])
    # conversation metrics (Q17)
    cv = [d for d in mc if str(d.get('event', '')).startswith('convo_') and inwin(d['t_wall'])]
    cvc = collections.Counter(d['event'] for d in cv)
    pauses = [d for d in cv if d['event'] == 'convo_pause_self_prompt']
    interrupted = sum(1 for d in pauses if d.get('busy'))
    res = {
        'label': meta['label'], 'routing': meta['routing'], 'wake_s': meta['wake_interval'], 'echo': meta['echo'], 'minutes': round(mins, 2), 'agents': n_ag,
        'public_lines_per_min': round(len(public_all) / mins + sum(1 for s in sends if inwin(s['t'])) / mins, 1),
        'tagged_msgs_per_min': round(len(tagged_in) / mins, 1),
        'agent_msgs_per_min': round(sum(1 for m in tagged_in if not m['human']) / mins, 1),
        'llm_requests_per_min': round(len(req_w) / mins, 1),
        'conv_requests_by_trigger': dict(by_trig),
        'chat_triggered_requests_per_min': round(len(chat_triggered) / mins, 1),
        'aborted_requests_per_min': round(len(aborted) / mins, 1),
        'aborted_share': round(len(aborted) / max(1, len(req_w)), 3),
        'wasted_work_share': round(wasted / max(1e-9, served), 3),
        'memory_summary_per_min': round(sum(1 for d in req_w if d['purpose'] == 'memory_summary') / mins, 1),
        'p50_latency_s': pct(lat, .5), 'p90_latency_s': pct(lat, .9),
        'decisions_per_agent_min': round(len(dec_used) / n_ag / mins, 2),
        'decision_sources': dict(src),
        'play_decisions_per_agent_min': round(len(play) / n_ag / mins, 2),
        'chat_decisions_share': round(len(chatdec) / max(1, len(dec_used)), 3),
        'discards': dict(discards),
        'self_prompt_stops_no_cmd': sp_stop, 'self_prompt_keepalive_restarts': sp_restart,
        'chat_in_routes': {f"{'agent' if k[0] else 'human'}->{k[1]}": v for k, v in wakes.items()},
        'queue_flushes': len(flushes), 'queue_skipped_msgs': skipped, 'queue_block_chars_p50': pct(flush_chars, .5), 'queue_block_chars_p90': pct(flush_chars, .9),
        'aware_all_p50_s': {k: pct(v, .5) for k, v in aware.items()}, 'aware_all_p90_s': {k: pct(v, .9) for k, v in aware.items()},
        'aware_all_never_share': {k: round(never[k] / max(1, total[k]), 3) for k in total},
        'aware_target_p50_s': {k: pct(v, .5) for k, v in aware_t.items()}, 'aware_target_p90_s': {k: pct(v, .9) for k, v in aware_t.items()},
        'aware_target_never_share': {k: round(never_t[k] / max(1, total_t[k]), 3) for k in total_t},
        'reply_rate_by_target': {k: f'{v[0]}/{v[1]}' for k, v in rep_rate.items()},
        'reply_latency_p50_s': {k: pct(v, .5) for k, v in rep_lat.items()},
        'chain_replies_max': max(chain_len) if chain_len else 0,
        'chains_ge3_per_min': round(sum(1 for c in chain_len if c >= 3) / mins, 2),
        'chain_reply_hist': dict(sorted(collections.Counter(chain_len).items())),
        'convo_events': dict(cvc), 'convo_actions_interrupted': interrupted,
    }
    (run / 'metrics.json').write_text(json.dumps(res, indent=1))
    return res

if __name__ == '__main__':
    for r in sys.argv[1:]:
        m = analyze(r)
        print(json.dumps(m, indent=1) if m else f'{r}: no data')
