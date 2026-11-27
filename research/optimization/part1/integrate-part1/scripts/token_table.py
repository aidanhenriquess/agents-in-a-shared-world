"""Table of the integrate-part1 token recount (reads counts_abc.json and renders/ written by count_abc.py / render_p1.mjs)."""
import json, sys, glob, os, statistics
sys.path.insert(0, "<BENCH>/research/optimization/token_tools")
import tok
C = json.load(open('counts_abc.json'))
CFGS = [('prePair', 'before Part 1 (captured example pair) = final-verify'), ('preSelect', 'before Part 1, word-overlap examples'),
        ('p1oldblock', 'Part 1, old queued block'), ('p1', 'Part 1 (final)')]
rows = [('first call', 'K1', 'empty'), ('K1 median window', 'K1', 'median'), ('K1 full window p90 + rich state', 'K1', 'full_p90'),
        ('K10 median window', 'K10', 'median'), ('K10 full window median', 'K10', 'full_median'), ('K10 full window p90 + rich state', 'K10', 'full_p90')]
out = []
for model in ('qwen36', 'andy42'):
    out.append(f"\n### {model}\n\n| call | " + ' | '.join(c[1] for c in CFGS) + ' | Part 1 vs before |')
    out.append('|---|' + '---|' * (len(CFGS) + 1))
    for label, K, key in rows:
        v = [C[f'{c}_{model}_{K}']['calls'][key]['tokens'] for c, _ in CFGS]
        out.append(f"| {label} | " + ' | '.join(f'{x:,}' for x in v) + f" | {v[-1] - v[0]:+,} |")
    # sections, K10 median window
    secs = []
    for c, _ in CFGS:
        d = json.load(open(f'renders/r_{c}_{model}_K10.json'))
        r = d['results']['median']
        ex = r.get('example_text')
        ex_t = tok.count(ex) if ex else C[f'{c}_{model}_K10']['examples_tokens']
        blk = [m['content'] for m in r['messages'] if 'since your last turn' in m['content']]
        blk_t = sum(tok.count(b[b.index('Messages'):].split('\n\nYou are self-prompting')[0]) for b in blk)
        exs = []
        for k, rr in d['results'].items():
            if rr.get('example_text'): exs.append(tok.count(rr['example_text']))
        secs.append((C[f'{c}_{model}_K10']['docs_tokens'], ex_t, statistics.mean(exs) if exs else ex_t, blk_t,
                     C[f'{c}_{model}_K10']['calls']['median']['history_tokens'], C[f'{c}_{model}_K10']['calls']['median']['retrieved_tokens']))
    out.append(f"\n{model}, K10 median window, parts (tokens):\n\n| part | " + ' | '.join(c[1] for c in CFGS) + ' |')
    out.append('|---|' + '---|' * len(CFGS))
    for i, name in enumerate(['command docs (compact)', 'examples block, this window', 'examples block, mean over the 7 rendered calls',
                              'queued-message blocks in the window', 'history (all turns)', 'retrieved command docs']):
        out.append(f"| {name} | " + ' | '.join(f'{round(s[i]):,}' for s in secs) + ' |')
print('\n'.join(out))
