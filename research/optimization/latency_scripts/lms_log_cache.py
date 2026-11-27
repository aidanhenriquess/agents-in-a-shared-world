#!/usr/bin/env python3
"""What did LM Studio actually reuse? Reads LM Studio's own server logs (read-only) for the time window of a run.

  python3 lms_log_cache.py <run_dir> [<run_dir> ...]            # sim_agents.mjs out dir or a Stage B raw run dir
  python3 lms_log_cache.py --from 1794235634 --to 1794237736     # epoch seconds
  [--logs '~/.lmstudio/server-logs/*/*.log']

MLX engine:     "Prompt cache restore: cached_tokens=C uncached_tokens=U" per request (C comes in 256-token steps).
llama.cpp:      "prompt eval time = X ms / N tokens" per request (N = tokens actually processed; = whole prompt if no
                reuse), "selected slot by LCP similarity|LRU", "making room for prompt cache entry".
Also counts /v1/embeddings and /v1/chat/completions requests in the window.
"""
import datetime
import glob
import json
import os
import re
import sys

TS = re.compile(r'^\[(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)\]')


def pct(a, p):
    if not a:
        return None
    a = sorted(a)
    k = (len(a) - 1) * p / 100
    f = int(k)
    c = min(f + 1, len(a) - 1)
    return round(a[f] + (a[c] - a[f]) * (k - f), 1)


def scan(logs, t0, t1):
    r = {'restore': [], 'peval': [], 'evict': 0, 'emb': 0, 'chat': 0, 'lcp': 0, 'lru': 0}
    for f in logs:
        cur = None
        with open(f, errors='replace') as fh:
            for line in fh:
                m = TS.match(line)
                if m:
                    cur = datetime.datetime.strptime(m.group(1), '%Y-%m-%d %H:%M:%S').timestamp()
                if cur is None or cur < t0 or cur > t1:
                    continue
                if 'Prompt cache restore' in line:
                    mm = re.search(r'cached_tokens=(\d+) uncached_tokens=(\d+)', line)
                    if mm:
                        r['restore'].append((int(mm.group(1)), int(mm.group(2))))
                elif 'prompt eval time' in line:
                    mm = re.search(r'=\s*([\d.]+) ms /\s*(\d+) tokens', line)
                    if mm:
                        r['peval'].append((float(mm.group(1)) / 1000, int(mm.group(2))))
                elif 'making room for prompt cache entry' in line:
                    r['evict'] += 1
                elif 'selected slot by LCP' in line:
                    r['lcp'] += 1
                elif 'selected slot by LRU' in line:
                    r['lru'] += 1
                elif 'POST to /v1/embeddings' in line:
                    r['emb'] += 1
                elif 'POST to /v1/chat/completions' in line:
                    r['chat'] += 1
    return r


def window(run):
    m = json.load(open(os.path.join(run, 'run_meta.json')))
    t0 = m.get('t_mindcraft_start') or m.get('t_start') or m.get('started')
    t1 = m.get('t_end') or m.get('t_measure_end') or (t0 + 3600 * 12)
    return t0, t1


def report(name, r):
    print(f"== {name}: chat requests {r['chat']}, embedding requests {r['emb']}")
    big = [(c, u) for c, u in r['restore'] if c + u > 1000]
    if big:
        cached = sum(c for c, u in big)
        tot = sum(c + u for c, u in big)
        zero = sum(1 for c, u in big if c == 0)
        print(f"   MLX (prompts > 1k tok): n={len(big)} cached share {cached / max(tot, 1):.2f}, zero-hit {zero} ({zero / len(big):.0%}),"
              f" cached p50 {pct([c for c, u in big], 50)}, uncached p50 {pct([u for c, u in big], 50)} p90 {pct([u for c, u in big], 90)}")
    if r['peval']:
        tps = [n / s for s, n in r['peval'] if s > 0 and n > 500]
        print(f"   llama.cpp prompt evals: n={len(r['peval'])} tokens p50 {pct([n for s, n in r['peval']], 50)},"
              f" seconds p50 {pct([s for s, n in r['peval']], 50)} p90 {pct([s for s, n in r['peval']], 90)}, tok/s p50 {pct(tps, 50)};"
              f" slot by LCP {r['lcp']} / LRU {r['lru']}; prompt-cache evictions {r['evict']}")
    if not big and not r['peval']:
        print('   no engine timing lines in this window (is LM Studio logging at debug level?)')


def main():
    args = sys.argv[1:]
    pattern = os.path.expanduser('~/.lmstudio/server-logs/*/*.log')
    if '--logs' in args:
        i = args.index('--logs'); pattern = os.path.expanduser(args[i + 1]); del args[i:i + 2]
    logs = sorted(glob.glob(pattern))
    if '--from' in args:
        t0 = float(args[args.index('--from') + 1]); t1 = float(args[args.index('--to') + 1])
        report(f'{t0}..{t1}', scan(logs, t0, t1))
        return
    for run in args:
        t0, t1 = window(run)
        report(os.path.basename(os.path.normpath(run)), scan(logs, t0, t1))


if __name__ == '__main__':
    main()
