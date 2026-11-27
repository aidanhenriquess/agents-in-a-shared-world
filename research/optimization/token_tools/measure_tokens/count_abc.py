"""Token accounting of render_abc.mjs outputs with the real tokenizer + chat templates (token_tools/tok.py; equal to
LM Studio usage.prompt_tokens on 19 captured prompts). Writes counts_abc.json and prints a summary."""
import json, sys, os, math, glob
sys.path.insert(0, "<BENCH>/research/optimization/token_tools")
import tok
CTX = 16384
def ids(messages, model): return tok._tk.encode(tok.render_chat(messages, model), add_special_tokens=False).ids
def chars(messages): return sum(len(m['content']) for m in messages)
def prefix_tokens(messages, model, sys_idx):
    """tokens of the rendered prompt up to character sys_idx of the system message"""
    r = tok.render_chat(messages, model); s0 = r.index(messages[0]['content'])
    return tok.count(r[:s0 + sys_idx])
def lcp(a, b):
    i = 0
    while i < len(a) and i < len(b) and a[i] == b[i]: i += 1
    return i
def first_diff_section(r1, r2):
    a, b = r1['system'], r2['system']; i = lcp(a, b)
    if i == len(a) == len(b): return 'history'
    o = r1['off']
    marks = sorted([(o['docs'], 'COMMAND_DOCS'), (o['memory'], 'MEMORY'), (o['stats'], 'STATS'), (o['inventory'], 'INVENTORY'),
                    (o['examples'], 'EXAMPLES')], key=lambda x: x[0])
    sec = 'intro'
    for pos, name in marks:
        if pos >= 0 and i >= pos: sec = name
    return sec
res = {}
for f in sorted(glob.glob('renders/r_*.json')):
    d = json.load(open(f)); model = d['model']; key = os.path.basename(f)[2:-5]  # cfg_model_Kk
    out = {'n_command_lines': d['n_command_lines'], 'docs_tokens': tok.count(d['command_docs']), 'examples_tokens': tok.count(d['example_text']), 'calls': {}}
    for name, r in d['results'].items():
        t = ids(r['messages'], model); ch = chars(r['messages'])
        o = r['off']
        row = {'tokens': len(t), 'chars': ch, 'reply_cap': max(256, CTX - math.ceil(ch / 3)), 'headroom': CTX - len(t),
               'system_tokens': prefix_tokens(r['messages'], model, len(r['system'])),
               'prefix_to_memory': prefix_tokens(r['messages'], model, o['memory']),
               'prefix_to_stats': prefix_tokens(r['messages'], model, o['stats']),
               'retrieved': r.get('retrieved', []), 'retrieved_tokens': tok.count(r.get('retrieved_text', '') or '') if r.get('retrieved_text') else 0}
        row['history_tokens'] = len(t) - row['system_tokens']
        if 'next' in r:
            t2 = ids(r['next']['messages'], model); L = lcp(t, t2)
            row['next'] = {'tokens': len(t2), 'lcp': L, 'mlx_reuse': (L // 256) * 256, 'uncached': len(t2) - (L // 256) * 256,
                           'first_change': first_diff_section(r, r['next']), 'share_reusable': round(((L // 256) * 256) / len(t2), 3),
                           'share_lcp': round(L / len(t2), 3)}
        out['calls'][name] = row
    out['mem'] = {n: len(ids(m, model)) for n, m in d['mem'].items()}
    out['bot_responder'] = len(ids(d['br'], model))
    out['coding'] = len(ids(d['coding'], model)) if d.get('coding') else None
    res[key] = out
    c = out['calls']
    print(f"{key:16s} docs={out['docs_tokens']:5d} ex={out['examples_tokens']:4d} | empty={c['empty']['tokens']:5d} median={c['median']['tokens']:5d} "
          f"full_med={c['full_median']['tokens']:5d} full_p90={c['full_p90']['tokens']:5d} | to_mem={c['median']['prefix_to_memory']:5d} "
          f"to_stats={c['median']['prefix_to_stats']:5d} | act: lcp={c['pair_action']['next']['lcp']} reuse={c['pair_action']['next']['mlx_reuse']} of {c['pair_action']['next']['tokens']} ({c['pair_action']['next']['first_change']}) "
          f"qry: lcp={c['pair_query']['next']['lcp']} of {c['pair_query']['next']['tokens']} ({c['pair_query']['next']['first_change']}) "
          f"sum: lcp={c['pair_summary']['next']['lcp']} ({c['pair_summary']['next']['first_change']}) | mem5/10/20={out['mem']} br={out['bot_responder']} coding={out['coding']}")
json.dump(res, open('counts_abc.json', 'w'), indent=1)
