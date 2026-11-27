#!/usr/bin/env python3
"""Mode statistics from past Stage B/C runs (old command set, bench mode settings).

Reads <run>/mindcraft/agent_*.jsonl (bench_log events) and <run>/server_console.log (public chat).
Read-only on the results folder. Prints a JSON summary.

Usage: python3 -I mode_stats.py <stageB dir> [run names...]
"""
import json, sys, os, re, glob, collections

MODE_CHAT = [
    ('unstuck', re.compile(r"^I'm stuck!|^I'm free\.")),
    ('self_preservation', re.compile(r"^I'm on fire!|^I'm dying!|ahhhh that's better")),
    ('self_defense', re.compile(r"^Fighting \w+!")),
    ('item_collecting', re.compile(r"^Picking up item!")),
    ('hunting', re.compile(r"^Hunting \w+!")),
    ('cowardice', re.compile(r"^Aaa! A ")),
    ('restart_notice', re.compile(r"^(Exiting|Restarting)\.\s*$")),
    ('hello', re.compile(r"^Hello world! I am ")),
]
CHAT_RE = re.compile(r"^(\d+\.\d+) .*?<(agent_\d+)> (.*)$")


def load_events(path):
    ev = []
    with open(path) as f:
        for line in f:
            try:
                ev.append(json.loads(line))
            except Exception:
                pass
    ev.sort(key=lambda d: (d['t_wall'], d.get('seq', 0)))
    return ev


def analyse_agent(ev, win):
    """win = (t0, t1) measure window; events outside are ignored except for context."""
    t0, t1 = win
    out = collections.defaultdict(float)
    per_mode = collections.defaultdict(lambda: collections.defaultdict(float))
    inwin = lambda t: t0 <= t <= t1
    # mode activations / durations
    for d in ev:
        if not inwin(d['t_wall']):
            continue
        e = d['event']
        if e == 'mode_activation':
            m = d['mode']
            per_mode[m]['activations'] += 1
            ia = d.get('interrupted_action')
            if ia is None:
                per_mode[m]['while_idle'] += 1
            elif ia.startswith('mode:'):
                per_mode[m]['interrupted_mode'] += 1
                per_mode[m]['interrupted_' + ia] += 1
            else:
                per_mode[m]['interrupted_command_action'] += 1
        elif e == 'action_end' and str(d.get('label', '')).startswith('mode:'):
            m = d['label'][5:]
            per_mode[m]['mode_action_s'] += d.get('duration_s', 0) or 0
            if d.get('interrupted'):
                per_mode[m]['mode_action_interrupted'] += 1
        elif e == 'clean_kill':
            out['clean_kills'] += 1
            if 'Got stuck' in d.get('msg', ''):
                out['clean_kills_unstuck'] += 1
        elif e == 'agent_start':
            out['agent_starts'] += 1
    # LLM conversation calls -> decisions -> executed?
    convo = [i for i, d in enumerate(ev) if d['event'] == 'llm_call' and d.get('purpose') == 'conversation' and d.get('ok')]
    modes_t = [(d['t_wall'], d['mode'], d.get('interrupted_action')) for d in ev if d['event'] == 'mode_activation']
    kills_t = [d['t_wall'] for d in ev if d['event'] == 'clean_kill']
    for idx in convo:
        call = ev[idx]
        tend = call['t_wall']
        if not inwin(tend):
            continue
        tstart = tend - (call.get('latency_s') or 0)
        out['convo_calls'] += 1
        out['convo_llm_s'] += call.get('latency_s') or 0
        # find decision right after
        dec = None
        j = idx + 1
        while j < len(ev) and ev[j]['event'] not in ('llm_call',):
            if ev[j]['event'] == 'decision' and dec is None:
                dec = (j, ev[j])
            j += 1
        if dec is None:
            continue  # discarded by prompter (counted separately via response_discarded)
        dj, dd = dec
        if not dd.get('command') or not dd.get('command_exists'):
            continue
        out['decisions_valid_cmd'] += 1
        # executed? command_result or action_start (command) after decision before next llm_call
        executed = False
        k = dj + 1
        while k < j:
            if ev[k]['event'] in ('command_result',) or (ev[k]['event'] == 'action_start' and ev[k].get('source') == 'command'):
                executed = True
                break
            k += 1
        if executed:
            out['decisions_executed'] += 1
            continue
        # not executed: attribute cause
        ms = [(t, m, ia) for (t, m, ia) in modes_t if tstart - 0.5 <= t <= tend + 0.05]
        if ms:
            out['dropped_by_mode'] += 1
            out['dropped_by_mode_llm_s'] += call.get('latency_s') or 0
            m = ms[0][1]
            per_mode[m]['dropped_decisions'] += 1
            per_mode[m]['dropped_decision_llm_s'] += call.get('latency_s') or 0
        elif any(tstart - 1 <= t <= tend + 2 for t in kills_t):
            out['dropped_by_kill'] += 1
        else:
            out['dropped_other'] += 1
    for d in ev:
        if d['event'] == 'response_discarded' and inwin(d['t_wall']):
            out['response_discarded'] += 1
    # command actions interrupted by a mode
    for i, d in enumerate(ev):
        if d['event'] == 'action_end' and d.get('source') == 'command' and d.get('interrupted') and inwin(d['t_wall']):
            out['command_actions_interrupted'] += 1
    # downtime after unstuck kills: kill -> next llm conversation call start
    for i, d in enumerate(ev):
        if d['event'] == 'clean_kill' and inwin(d['t_wall']):
            nxt = next((e for e in ev[i + 1:] if e['event'] == 'llm_call' and e.get('purpose') == 'conversation'), None)
            if nxt:
                gap = (nxt['t_wall'] - (nxt.get('latency_s') or 0)) - d['t_wall']
                out['kill_to_next_prompt_s'] += max(0, gap)
                out['kills_with_next'] += 1
            # what did unstuck interrupt just before this kill?
            prev = next((e for e in reversed(ev[:i]) if e['event'] == 'mode_activation' and e['mode'] == 'unstuck'), None)
            if prev is not None and d['t_wall'] - prev['t_wall'] < 15:
                out['kill_after_unstuck_of_' + str(prev.get('interrupted_action'))] += 1
    return out, per_mode


def chat_counts(server_log, win):
    t0, t1 = win
    c = collections.Counter()
    if not os.path.exists(server_log):
        return c
    with open(server_log, errors='replace') as f:
        for line in f:
            m = CHAT_RE.match(line.rstrip('\n'))
            if not m:
                continue
            t = float(m.group(1))
            if not (t0 <= t <= t1):
                continue
            msg = m.group(3).strip()
            c['agent_chat_lines'] += 1
            for name, rx in MODE_CHAT:
                if rx.search(msg):
                    c['chat_' + name] += 1
                    break
            else:
                c['chat_llm_or_other'] += 1
    return c


def main():
    base = sys.argv[1]
    runs = sys.argv[2:] or sorted(os.listdir(base))
    result = {}
    for run in runs:
        rd = os.path.join(base, run)
        meta_p = os.path.join(rd, 'run_meta.json')
        if not os.path.exists(meta_p):
            continue
        meta = json.load(open(meta_p))
        plan = meta.get('plan', {})
        started = meta.get('started')
        warm = plan.get('warmup_s', 300)
        meas = plan.get('measure_s', 1800)
        files = sorted(glob.glob(os.path.join(rd, 'mindcraft', 'agent_*.jsonl')))
        if not files:
            continue
        allev = [load_events(f) for f in files]
        # whole run window: from first event to last event across agents (warmup included, since modes act in warmup too)
        tmin = min(e[0]['t_wall'] for e in allev if e)
        tmax = max(e[-1]['t_wall'] for e in allev if e)
        win = (tmin, tmax)
        tot = collections.defaultdict(float)
        modes = collections.defaultdict(lambda: collections.defaultdict(float))
        for ev in allev:
            o, pm = analyse_agent(ev, win)
            for k, v in o.items():
                tot[k] += v
            for m, dd in pm.items():
                for k, v in dd.items():
                    modes[m][k] += v
        agent_h = len(files) * (tmax - tmin) / 3600
        chats = chat_counts(os.path.join(rd, 'server_console.log'), win)
        result[run] = {
            'model': plan.get('model'), 'k': plan.get('k'), 'tick': plan.get('tick_rate'),
            'agents': len(files), 'window_h': round((tmax - tmin) / 3600, 3), 'agent_h': round(agent_h, 3),
            'totals': {k: round(v, 2) for k, v in sorted(tot.items())},
            'modes': {m: {k: round(v, 2) for k, v in sorted(dd.items())} for m, dd in sorted(modes.items())},
            'chat': dict(chats),
        }
    json.dump(result, sys.stdout, indent=1)


if __name__ == '__main__':
    main()
