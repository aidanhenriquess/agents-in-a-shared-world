"""usage: python callstats.py [results/raw dir]
LLM calls per decision and their sizes, from the bench event logs (results/raw/**/mindcraft/agent_*.jsonl).
Main runs only (skips _superseded*, _interrupted, *capture*, *smoke*). Pure stdlib."""
import json, glob, os, sys, collections
R = sys.argv[1] if len(sys.argv) > 1 else "<BENCH>/results/raw"
def pct(a, p):
    if not a: return None
    a = sorted(a); k = (len(a) - 1) * p / 100; f = int(k); c = min(f + 1, len(a) - 1); return round(a[f] + (a[c] - a[f]) * (k - f))
agg = collections.defaultdict(lambda: collections.defaultdict(list))
for f in glob.glob(R + "/**/mindcraft/agent_*.jsonl", recursive=True):
    run = f.split('/raw/')[1]
    if any(x in run for x in ('_superseded', '_interrupted', 'capture', 'smoke')): continue
    model = 'qwen36' if 'qwen36' in run else 'andy42' if 'andy42' in run else None
    if not model: continue
    A = agg[model]
    for l in open(f):
        try: r = json.loads(l)
        except Exception: continue
        e = r['event']
        if e == 'decision':
            A['decisions'].append(0 if r.get('empty') else 1)
        elif e == 'llm_call':
            p = r.get('purpose'); A['calls_' + p].append(r)
for model, A in agg.items():
    nd = sum(A['decisions']); conv = A['calls_conversation']; mem = A['calls_memory_summary']
    ok = [r for r in conv if r.get('ok') and r.get('prompt_tokens')]; ab = [r for r in conv if r.get('aborted')]
    pt = [r['prompt_tokens'] for r in ok]; ct = [r.get('completion_tokens') or 0 for r in ok]
    tot = [a + b for a, b in zip(pt, ct)]
    ab_tok = sum(r.get('prompt_chars', 0) for r in ab) / 3.6
    mok = [r for r in mem if r.get('ok')]
    print(f"== {model}: non-empty decisions {nd} (all decision events {len(A['decisions'])})")
    print(f"  conversation calls {len(conv)} (ok {len(ok)}, aborted {len(ab)} = {len(ab)/max(len(conv),1):.0%}); per non-empty decision {len(conv)/max(nd,1):.2f}")
    print(f"  memory_summary calls {len(mem)}; per non-empty decision {len(mem)/max(nd,1):.2f}; prompt p50 {pct([r['prompt_tokens'] for r in mok],50)} completion p50/p90/max {pct([r['completion_tokens'] for r in mok],50)}/{pct([r['completion_tokens'] for r in mok],90)}/{max([r['completion_tokens'] for r in mok] or [0])} latency p50 {pct([r['latency_s'] for r in mok],50)} s")
    print(f"  conversation prompt p50/p90/max {pct(pt,50)}/{pct(pt,90)}/{max(pt)}; completion p50/p90/p99/max {pct(ct,50)}/{pct(ct,90)}/{pct(ct,99)}/{max(ct)}; prompt+completion p99/max {pct(tot,99)}/{max(tot)}; finish=length {sum(1 for r in ok if r.get('finish_reason')=='length')}")
    for lim in (4000, 6000, 7000, 8000, 12000):
        print(f"    completions > {lim}: {sum(1 for c in ct if c > lim)} ({sum(1 for c in ct if c > lim)/len(ct):.2%})")
    pre = sum(pt) + ab_tok + sum(r['prompt_tokens'] for r in mok)
    out = sum(ct) + sum(r['completion_tokens'] for r in mok)
    print(f"  prefill tokens per non-empty decision ~{pre/max(nd,1):.0f} (aborted calls estimated at chars/3.6: {ab_tok/max(nd,1):.0f}); output tokens per decision {out/max(nd,1):.0f} of which memory_summary {sum(r['completion_tokens'] for r in mok)/max(nd,1):.0f}")
    print(f"  max_tokens sent p50 {pct([r.get('max_tokens') or 0 for r in ok],50)}")
