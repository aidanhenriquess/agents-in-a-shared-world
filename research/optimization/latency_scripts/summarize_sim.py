#!/usr/bin/env python3
"""Summarize one or more sim_agents.mjs output dirs (stdlib only).

  python3 summarize_sim.py <out_dir> [<out_dir> ...] [--json summary.json]

Only events after warm-up (run_meta.json warmup_s) count. Columns:
  dec/agent/h     decisions (non-empty promptConvo results) per agent per hour
  dec p50/p95     wall time of promptConvo (includes cooldown wait, embedding, queueing, retries)
  conv p50/p95    llm_call latency for purpose=conversation (repo's bench hook log)
  summ p50        llm_call latency for purpose=memory_summary
  out tok share   share of output tokens spent in memory summaries
  aborted         conversation calls aborted in flight (a newer promptConvo replaced them)
  embed p50/p95   per-call embedding latency (example selection, on the critical path)
  blocked         awaited history.add that waited >1 s (summary blocking the agent), count and total s
  inflight        mean LLM requests in flight across agents (sampled every 2 s)
"""
import glob
import json
import os
import sys


def pct(a, p):
    if not a:
        return None
    a = sorted(a)
    k = (len(a) - 1) * p / 100
    f = int(k)
    c = min(f + 1, len(a) - 1)
    return round(a[f] + (a[c] - a[f]) * (k - f), 2)


def load_jsonl(pattern):
    out = []
    for f in sorted(glob.glob(pattern)):
        with open(f) as fh:
            for line in fh:
                try:
                    out.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
    return out


def summarize(d):
    meta = json.load(open(os.path.join(d, 'run_meta.json')))
    t0 = meta['t_start'] + meta.get('warmup_s', 0)
    t1 = meta.get('t_end') or max([meta['t_start']] + [r['t'] for r in load_jsonl(os.path.join(d, 'decisions', '*.jsonl'))])
    hours = max(t1 - t0, 1) / 3600
    n_agents = len(meta['agents'])
    dec = [r for r in load_jsonl(os.path.join(d, 'decisions', '*.jsonl')) if r['t'] >= t0]
    decisions = [r for r in dec if r.get('event') == 'decision']
    nonempty = [r for r in decisions if not r.get('empty')]
    embeds = [r['latency_s'] for r in dec if r.get('event') == 'embed' and r.get('phase') == 'call']
    blocked = [r['wait_s'] for r in dec if r.get('event') == 'blocked_on_history_add']
    calls = [r for r in load_jsonl(os.path.join(d, 'bench', '*.jsonl')) if r.get('event') == 'llm_call' and r['t_wall'] >= t0]
    ok = [r for r in calls if r.get('ok')]
    conv = [r for r in ok if r.get('purpose') == 'conversation']
    summ = [r for r in ok if r.get('purpose') == 'memory_summary']
    out_tot = sum(r.get('completion_tokens') or 0 for r in ok)
    out_summ = sum(r.get('completion_tokens') or 0 for r in summ)
    aborted = sum(1 for r in calls if r.get('aborted'))
    errors = sum(1 for r in calls if not r.get('ok') and not r.get('aborted'))
    lengths = sum(1 for r in ok if r.get('finish_reason') == 'length')
    iv = [(r['t_wall'] - r['latency_s'], r['t_wall']) for r in calls]
    samples = []
    t = t0
    while t < t1:
        samples.append(sum(1 for s, e in iv if s <= t < e))
        t += 2
    res = {
        'run': os.path.basename(os.path.normpath(d)), 'repo': meta.get('repo'), 'extended': meta['args'].get('extended', 'false'),
        'agents': n_agents, 'hours': round(hours, 3),
        'dec_per_agent_h': round(len(nonempty) / n_agents / hours, 1),
        'dec_p50': pct([r['latency_s'] for r in nonempty], 50), 'dec_p95': pct([r['latency_s'] for r in nonempty], 95),
        'conv_calls': len(conv), 'conv_p50': pct([r['latency_s'] for r in conv], 50), 'conv_p95': pct([r['latency_s'] for r in conv], 95),
        'conv_in_tok_p50': pct([r['prompt_tokens'] for r in conv if r.get('prompt_tokens')], 50),
        'conv_out_tok_p50': pct([r['completion_tokens'] for r in conv if r.get('completion_tokens')], 50),
        'summ_calls': len(summ), 'summ_p50': pct([r['latency_s'] for r in summ], 50),
        'summ_out_share': round(out_summ / out_tot, 2) if out_tot else None,
        'aborted': aborted, 'errors': errors, 'length_finish': lengths,
        'embed_p50': pct(embeds, 50), 'embed_p95': pct(embeds, 95),
        'blocked_n': len(blocked), 'blocked_s': round(sum(blocked), 1),
        'inflight_mean': round(sum(samples) / len(samples), 2) if samples else None,
    }
    return res


def main():
    args = [x for x in sys.argv[1:] if not x.startswith('--')]
    jpath = sys.argv[sys.argv.index('--json') + 1] if '--json' in sys.argv else None
    if jpath in args:
        args.remove(jpath)
    rows = [summarize(d) for d in args if os.path.isfile(os.path.join(d, 'run_meta.json'))]
    cols = ['run', 'extended', 'agents', 'dec_per_agent_h', 'dec_p50', 'dec_p95', 'conv_p50', 'conv_p95', 'conv_in_tok_p50',
            'conv_out_tok_p50', 'summ_calls', 'summ_p50', 'summ_out_share', 'aborted', 'errors', 'length_finish',
            'embed_p50', 'embed_p95', 'blocked_n', 'blocked_s', 'inflight_mean']
    print(' | '.join(cols))
    for r in rows:
        print(' | '.join(str(r.get(c)) for c in cols))
    if jpath:
        json.dump(rows, open(jpath, 'w'), indent=2)


if __name__ == '__main__':
    main()
