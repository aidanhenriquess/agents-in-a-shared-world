"""Markdown tables + per-decision estimates from counts_abc.json, window_stats.json, retrieved_stats.json, calls_per_run.json."""
import json
C = json.load(open('counts_abc.json')); W = json.load(open('window_stats.json')); RS = json.load(open('retrieved_stats.json'))
CR = json.load(open('calls_per_run.json'))
def agg(runs):
    s = {}
    for r in runs:
        for k, v in CR[r].items(): s[k] = s.get(k, 0) + v
    return s
meas = {'qwen36': agg(['qwen36_K10', 'qwen36_K10_rep2']), 'andy42': agg(['andy42_K10', 'andy42_K10_rep2'])}
out = []
P = lambda *a: out.append(' '.join(str(x) for x in a))
# 1. sizes
P('### conversing prompt tokens'); P('| model | K | config | first call | median window | full window median | full window p90 + rich state | history p50 / p90 (tokens) |'); P('|---|---|---|---|---|---|---|---|')
for m in ('qwen36', 'andy42'):
    for K in (1, 10):
        for cfg in 'ABC':
            c = C[f'{cfg}_{m}_K{K}']['calls']; w = W[f'{m}:{cfg}:K{K}']
            P(f"| {m} | {K} | {cfg} | {c['empty']['tokens']:,} | {c['median']['tokens']:,} | {c['full_median']['tokens']:,} | {c['full_p90']['tokens']:,} | {w['hist_tok_p50']} / {w['hist_tok_p90']} |")
# 2. reuse (qwen)
P('\n### consecutive calls (qwen36, MLX 256-token blocks)'); P('| K | config | static prefix to $MEMORY | to $STATS | next call tokens | LCP | reused on a hit | share reused | uncached on a hit | after a summary: LCP / reused | query turn, nothing changed: LCP (first change) |'); P('|---|---|---|---|---|---|---|---|---|---|---|')
for K in (1, 10):
    for cfg in 'ABC':
        c = C[f'{cfg}_qwen36_K{K}']['calls']; a = c['pair_action']; n = a['next']; s = c['pair_summary']['next']; q = c['pair_query']['next']
        P(f"| {K} | {cfg} | {a['prefix_to_memory']:,} | {a['prefix_to_stats']:,} | {n['tokens']:,} | {n['lcp']:,} | {n['mlx_reuse']:,} | {n['share_reusable']:.0%} | {n['uncached']:,} | {s['lcp']:,} / {s['mlx_reuse']:,} | {q['lcp']:,} of {q['tokens']:,} ({q['first_change']}) |")
P('\n### andy42 consecutive calls (llama.cpp: no reuse measured)'); P('| K | config | prefix before $STATS | LCP action turn | tokens recomputed per call (median window) |'); P('|---|---|---|---|---|')
for K in (1, 10):
    for cfg in 'ABC':
        c = C[f'{cfg}_andy42_K{K}']['calls']; a = c['pair_action']
        P(f"| {K} | {cfg} | {a['prefix_to_stats']} | {a['next']['lcp']} | {c['median']['tokens']:,} |")
# 3. other prompts
P('\n### other prompt types (tokens)'); P('| model | K | config | memory summary, 5 turns | 10 turns | 20 turns | bot_responder | coding (never called) |'); P('|---|---|---|---|---|---|---|---|')
for m in ('qwen36', 'andy42'):
    for K in (1, 10):
        for cfg in 'ABC':
            x = C[f'{cfg}_{m}_K{K}']
            P(f"| {m} | {K} | {cfg} | {x['mem']['5']} | {x['mem']['10']} | {x['mem']['20']} | {x['bot_responder']} | {x['coding']} |")
# 4. headroom
P('\n### headroom (full window p90 + rich state)'); P('| model | K | config | prompt tokens | 16384 - prompt | bench max_tokens (16384 - chars/3) | chars/token |'); P('|---|---|---|---|---|---|---|')
for m in ('qwen36', 'andy42'):
    for K in (1, 10):
        for cfg in 'ABC':
            r = C[f'{cfg}_{m}_K{K}']['calls']['full_p90']
            P(f"| {m} | {K} | {cfg} | {r['tokens']:,} | {r['headroom']:,} | {r['reply_cap']:,} | {r['chars']/r['tokens']:.2f} |")
# 5. per decision at K10
P('\n### per decision at K10')
est = {}
for m in ('qwen36', 'andy42'):
    s = meas[m]; n = s['nonempty']
    conv_A = s['call_conversation'] / n; mem_A = s['call_memory_summary'] / n
    other_ab = (s['conv_aborted'] - s['conv_aborted_after_restart']) / n
    ratio_B = W[f'{m}:B:K10']['entries_per_decision'] / W[f'{m}:A:K10']['entries_per_decision']
    ratio_C = W[f'{m}:C:K10']['entries_per_decision'] / W[f'{m}:A:K10']['entries_per_decision']
    trig_C_hi = W[f'{m}:C:K10']['entries_per_decision'] / 5
    conv = {'A': conv_A, 'B': conv_A, 'C': 1 + other_ab}
    mem = {'A': (mem_A, mem_A), 'B': (mem_A * ratio_B, mem_A * ratio_B), 'C': (mem_A * ratio_C, trig_C_hi)}
    for cfg in 'ABC':
        x = C[f'{cfg}_{m}_K10']; T = x['calls']['median']['tokens']; M5 = x['mem']['5']
        R = x['calls']['pair_action']['next']['mlx_reuse'] if m == 'qwen36' else 0
        U = T - 0.76 * R
        lo, hi = mem[cfg]
        est[(m, cfg)] = {'conv': conv[cfg], 'mem': (lo, hi), 'T': T, 'U': U, 'M5': M5,
                         'prefill': (conv[cfg] * U + lo * M5, conv[cfg] * U + hi * M5),
                         'total_prompt': (conv[cfg] * T + lo * M5, conv[cfg] * T + hi * M5)}
P('| model | config | conversation calls / decision | summary calls / decision | prompt tokens / call (median window) | uncached / call (qwen, 24% misses) | prefill tokens / decision | vs A |'); P('|---|---|---|---|---|---|---|---|')
for m in ('qwen36', 'andy42'):
    base = est[(m, 'A')]['prefill'][0]
    for cfg in 'ABC':
        e = est[(m, cfg)]; lo, hi = e['mem']; pl, ph = e['prefill']
        ms = f"{lo:.2f}" if abs(hi - lo) < 0.005 else f"{lo:.2f}-{hi:.2f}"
        ps = f"{pl:,.0f}" if abs(ph - pl) < 1 else f"{pl:,.0f}-{ph:,.0f}"
        rs = f"{pl/base:.2f}" if abs(ph - pl) < 1 else f"{pl/base:.2f}-{ph/base:.2f}"
        P(f"| {m} | {cfg} | {e['conv']:.2f} | {ms} | {e['T']:,} | {e['U']:,.0f} | {ps} | {rs}x |")
# 6. agents
P('\n### agents that fit if prompt processing is the binding constraint (A = 10 agents at K10)')
P('| model | config | per call only (prompt size) | per decision (prompt size x calls) | mixed: prefill share s of GPU time, decode unchanged |'); P('|---|---|---|---|---|')
share = {'andy42': 0.48, 'qwen36': 0.20}
for m in ('qwen36', 'andy42'):
    eA = est[(m, 'A')]
    for cfg in 'BC':
        e = est[(m, cfg)]
        per_call = 10 * eA['U'] / e['U']
        pd = [10 * eA['prefill'][0] / p for p in e['prefill']]
        mix = [10 / (share[m] * p / eA['prefill'][0] + 1 - share[m]) for p in e['prefill']]
        f = lambda xs: f"{min(xs):.1f}" if abs(xs[0]-xs[1]) < 0.05 else f"{min(xs):.1f}-{max(xs):.1f}"
        P(f"| {m} | {cfg} | {per_call:.1f} | {f(pd)} | {f(mix)} (s={share[m]}) |")
print('\n'.join(out))
json.dump({f'{k[0]}:{k[1]}': v for k, v in est.items()}, open('per_decision_est.json', 'w'), indent=1)
